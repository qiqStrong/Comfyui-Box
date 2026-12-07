"""
更新控制器
用于暴露给前端的更新 API
"""

import os
import re
import sys
import subprocess
import threading
import time
from collections import deque
from typing import Dict, Optional, Callable
from pathlib import Path

from .update_checker import UpdateChecker
from .update_downloader import UpdateDownloader
from backend.src.utils.logger import app_logger as logger

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")

# 下载状态机。前端按这个状态决定展示「下载中 / 已就绪 / 失败」，
# 所以取值必须稳定，不要随意增删。
DOWNLOAD_STATE_IDLE = "idle"
DOWNLOAD_STATE_DOWNLOADING = "downloading"
DOWNLOAD_STATE_READY = "ready"
DOWNLOAD_STATE_ERROR = "error"
DOWNLOAD_STATE_CANCELLED = "cancelled"

# 速度采样窗口（秒）。太短会剧烈抖动，太长会让「刚提速」显示不出来
_SPEED_WINDOW_SECONDS = 3.0


def _is_valid_sha256(value) -> bool:
    """判断是否为 64 位十六进制 SHA256 字符串"""
    return isinstance(value, str) and bool(_SHA256_RE.match(value))


class UpdateController:
    """更新控制器"""
    
    def __init__(self, settings_manager=None):
        """初始化更新控制器"""
        self._checker = UpdateChecker(settings_manager)
        self._downloader = UpdateDownloader(settings_manager=settings_manager)
        self._settings_manager = settings_manager
        self._update_info: Optional[Dict] = None
        self._download_progress: Dict = {
            "downloaded": 0,
            "total": 0,
            "percentage": 0,
            "speed_bps": 0,
            "eta_seconds": None,
        }
        # 后台下载状态：下载线程会写、桥接层会读，必须加锁
        self._progress_lock = threading.Lock()
        self._download_state: str = DOWNLOAD_STATE_IDLE
        self._download_error: Optional[str] = None
        self._download_result: Optional[Dict] = None
        self._download_thread: Optional[threading.Thread] = None
        self._speed_samples: deque = deque()
        self._window = None
    
    def set_window(self, window):
        """设置窗口引用"""
        self._window = window
    
    def check_for_update(self) -> Dict:
        """
        检查是否有新版本
        
        Returns:
            {
                "success": bool,
                "has_update": bool,
                "current_version": str,
                "latest_version": str,
                "download_url": str,
                "release_notes": str,
                "published_at": str,
                "file_size": int,
                "file_hash": str,
                "error": str  # 可选
            }
        """
        logger.info("[UpdateController] 检查更新...")
        
        result = self._checker.check_update()
        
        if result.get("success") and result.get("has_update"):
            self._update_info = result
        
        return result
    
    def check_local_update(self) -> Dict:
        """
        检查本地是否已有可用的更新包
        
        Returns:
            {
                "success": bool,
                "has_local_file": bool,
                "hash_match": bool,
                "file_path": str,
                "file_size": int,
                "partial_download": {
                    "has_partial": bool,
                    "downloaded_size": int,
                    "total_size": int,
                    "percentage": int
                },
                "error": str  # 可选
            }
        """
        try:
            if not self._update_info:
                return {
                    "success": False,
                    "has_local_file": False,
                    "hash_match": False,
                    "file_path": "",
                    "file_size": 0,
                    "partial_download": None,
                    "error": "没有可用的更新信息，请先检查更新"
                }
            
            download_url = self._update_info.get("download_url", "")
            file_hash = self._update_info.get("file_hash")
            file_size = self._update_info.get("file_size", 0)
            latest_version = self._update_info.get("latest_version", "")
            
            filename = download_url.split("/")[-1]
            if not filename.endswith(".zip"):
                filename = f"Comfyui-Box-{latest_version}-win64.zip"
            
            local_check = self._downloader.check_local_file(file_hash, filename)
            
            partial_info = self._downloader.get_partial_download_info(
                filename, latest_version, file_hash or ""
            )
            
            result = {
                "success": True,
                "has_local_file": local_check["exists"],
                "hash_match": local_check["hash_match"],
                "file_path": local_check["file_path"],
                "file_size": local_check["file_size"],
                "partial_download": None
            }
            
            if partial_info["has_partial"]:
                result["partial_download"] = {
                    "has_partial": True,
                    "downloaded_size": partial_info["downloaded_size"],
                    "total_size": partial_info["total_size"],
                    "percentage": partial_info["percentage"],
                    "version_match": partial_info["version_match"],
                    "hash_match": partial_info["hash_match"]
                }
            
            logger.info(f"[UpdateController] 本地检查完成: has_local={result['has_local_file']}, hash_match={result['hash_match']}, has_partial={partial_info['has_partial']}")
            
            return result
            
        except Exception as e:
            logger.error(f"[UpdateController] 检查本地更新失败: {e}")
            return {
                "success": False,
                "has_local_file": False,
                "hash_match": False,
                "file_path": "",
                "file_size": 0,
                "partial_download": None,
                "error": f"检查本地更新失败: {str(e)}"
            }
    
    def _run_download(self) -> Dict:
        """
        执行下载（同步）。由 download_update / start_background_download 决定跑在哪个线程。

        Returns:
            {
                "success": bool,
                "zip_path": str,
                "error": str,
                "from_local": bool,
                "resumed": bool
            }
        """
        if not self._update_info:
            return {
                "success": False,
                "error": "没有可用的更新信息，请先检查更新"
            }
        
        download_url = self._update_info.get("download_url")
        file_size = self._update_info.get("file_size", 0)
        file_hash = self._update_info.get("file_hash")
        latest_version = self._update_info.get("latest_version", "")
        
        if not download_url:
            return {
                "success": False,
                "error": "下载链接不可用"
            }

        # 安装包会以更新器进程身份落盘并解压，完整性校验不能是可选项。
        # 官方通道（没配置 dev 更新源）必须带 64 位 SHA256；缺少或格式不对直接拒绝下载。
        # 开发通道允许缺省（自建仓库的 version.json 可能还没算 hash），但一旦提供同样会校验。
        is_dev_channel = bool(self._checker.dev_token)
        if not _is_valid_sha256(file_hash):
            if not is_dev_channel:
                logger.error(
                    f"[UpdateController] 官方通道更新信息缺少有效 file_hash，拒绝下载: {file_hash!r}"
                )
                return {
                    "success": False,
                    "zip_path": "",
                    "error": "更新信息缺少有效的 SHA256 校验值，已拒绝下载。请稍后重试或联系发布者",
                    "from_local": False,
                    "resumed": False,
                }
            logger.warning(
                "[UpdateController] 开发通道未提供有效 file_hash，本次跳过完整性校验"
            )
        
        logger.info(f"[UpdateController] 开始下载更新: {download_url}")
        if file_hash:
            logger.info(f"[UpdateController] 将进行 SHA256 校验: {file_hash[:16]}...")
        
        dev_token = self._checker.dev_token
        asset_id = self._update_info.get("asset_id")
        repo_owner = self._checker.dev_repo_owner
        repo_name = self._checker.dev_repo_name
        
        if dev_token:
            logger.info(f"[UpdateController] 检测到 dev Token: {dev_token[:8]}...")
        else:
            logger.info("[UpdateController] 未检测到 dev Token")
        
        # 进度只写内存状态，由前端轮询 get_download_status 读取。
        # 不再用 evaluate_js 从下载线程推 JS：跨线程操作 WebView2 既可能阻塞也可能崩，
        # 而轮询天然没有这个问题。
        result = self._downloader.download(
            download_url, 
            file_size=file_size,
            file_hash=file_hash,
            progress_callback=self._record_progress,
            dev_token=dev_token,
            asset_id=asset_id,
            repo_owner=repo_owner,
            repo_name=repo_name,
            version=latest_version
        )
        
        return result
    
    def _reset_progress(self) -> None:
        """重置下载进度与速度采样"""
        with self._progress_lock:
            self._download_progress = {
                "downloaded": 0,
                "total": 0,
                "percentage": 0,
                "speed_bps": 0,
                "eta_seconds": None,
            }
            self._speed_samples.clear()
    
    def _record_progress(self, downloaded: int, total: int) -> None:
        """
        记录下载进度并估算速度。
        
        速度取最近 _SPEED_WINDOW_SECONDS 秒的采样，而不是整个下载过程的平均值——
        平均值会让「中途提速」在界面上完全看不出来。
        """
        now = time.monotonic()
        with self._progress_lock:
            self._speed_samples.append((now, downloaded))
            while (
                len(self._speed_samples) > 2
                and now - self._speed_samples[0][0] > _SPEED_WINDOW_SECONDS
            ):
                self._speed_samples.popleft()
            
            speed_bps = 0.0
            first_ts, first_bytes = self._speed_samples[0]
            last_ts, last_bytes = self._speed_samples[-1]
            elapsed = last_ts - first_ts
            if elapsed > 0.2:
                speed_bps = max(0.0, (last_bytes - first_bytes) / elapsed)
            
            eta_seconds = None
            if speed_bps > 0 and total > downloaded:
                eta_seconds = int((total - downloaded) / speed_bps)
            
            self._download_progress = {
                "downloaded": downloaded,
                "total": total,
                "percentage": int(downloaded / total * 100) if total > 0 else 0,
                "speed_bps": int(speed_bps),
                "eta_seconds": eta_seconds,
            }
    
    def _mark_progress_complete(self) -> None:
        """
        把进度补满。
        
        命中本地已存在的完整包时不会走下载循环，进度会一直是 0，
        前端看到的就是「已就绪但 0%」。
        """
        with self._progress_lock:
            total = self._download_progress.get("total") or 0
        if total <= 0 and self._update_info:
            total = int(self._update_info.get("file_size") or 0)
        if total > 0:
            self._record_progress(total, total)
    
    def _set_state(self, state: str, error: Optional[str] = None) -> None:
        """更新下载状态"""
        with self._progress_lock:
            self._download_state = state
            self._download_error = error
    
    def _finish_download(self, result: Dict) -> Dict:
        """根据下载结果收敛状态机"""
        self._download_result = result
        if result.get("success"):
            self._mark_progress_complete()
            self._set_state(DOWNLOAD_STATE_READY)
        elif result.get("error") == "下载已取消":
            self._set_state(DOWNLOAD_STATE_CANCELLED, result.get("error"))
        else:
            self._set_state(DOWNLOAD_STATE_ERROR, result.get("error") or "下载失败")
        return result
    
    def download_update(self) -> Dict:
        """
        同步下载更新包（阻塞）。
        
        保留给需要等结果的调用方。界面走 start_background_download，
        否则 148MB 的包会把桥接调用占住好几分钟。
        """
        self._reset_progress()
        self._set_state(DOWNLOAD_STATE_DOWNLOADING)
        return self._finish_download(self._run_download())
    
    def start_background_download(self) -> Dict:
        """
        启动后台下载并立即返回。
        
        Returns:
            {
                "success": bool,     # 是否成功「启动」
                "state": str,        # 启动后的状态
                "error": str         # 可选
            }
        """
        if self._download_thread and self._download_thread.is_alive():
            return {
                "success": False,
                "state": self._download_state,
                "error": "已有下载任务在进行中"
            }
        
        if not self._update_info:
            return {
                "success": False,
                "state": DOWNLOAD_STATE_IDLE,
                "error": "没有可用的更新信息，请先检查更新"
            }
        
        self._reset_progress()
        self._download_result = None
        self._set_state(DOWNLOAD_STATE_DOWNLOADING)
        
        def worker():
            try:
                self._finish_download(self._run_download())
            except Exception as e:
                # 后台线程里的异常没人接，必须自己兜住，否则状态会永远停在 downloading
                logger.error(f"[UpdateController] 后台下载异常: {e}")
                self._finish_download({"success": False, "error": f"下载失败: {e}"})
        
        self._download_thread = threading.Thread(
            target=worker, daemon=True, name="update-background-download"
        )
        self._download_thread.start()
        logger.info("[UpdateController] 后台下载已启动")
        
        return {"success": True, "state": DOWNLOAD_STATE_DOWNLOADING}
    
    def get_download_status(self) -> Dict:
        """
        获取后台下载状态（供前端轮询）
        
        Returns:
            {
                "success": bool,
                "state": "idle" | "downloading" | "ready" | "error" | "cancelled",
                "downloaded": int,
                "total": int,
                "percentage": int,
                "speed_bps": int,
                "eta_seconds": int | None,
                "error": str | None,
                "zip_path": str,
                "from_local": bool,
                "resumed": bool
            }
        """
        with self._progress_lock:
            status = dict(self._download_progress)
            status["state"] = self._download_state
            status["error"] = self._download_error
            result = self._download_result or {}
        
        status.update({
            "success": True,
            "zip_path": result.get("zip_path", ""),
            "from_local": bool(result.get("from_local")),
            "resumed": bool(result.get("resumed")),
        })
        return status
    
    def get_download_progress(self) -> Dict:
        """
        获取下载进度
        
        Returns:
            {
                "downloaded": int,
                "total": int,
                "percentage": int,
                "speed_bps": int,
                "eta_seconds": int | None
            }
        """
        with self._progress_lock:
            return dict(self._download_progress)
    
    def apply_update(self) -> Dict:
        """
        应用更新（启动更新器并退出主程序）
        
        Returns:
            {
                "success": bool,
                "message": str
            }
        """
        zip_path = self._downloader.downloaded_path
        
        if self._download_thread and self._download_thread.is_alive():
            logger.warning("[UpdateController] 下载线程仍在运行，拒绝应用更新")
            return {
                "success": False,
                "message": "更新包还在下载中，请等待下载完成"
            }
        
        if not zip_path or not os.path.exists(zip_path):
            logger.error("[UpdateController] 更新包不存在")
            return {
                "success": False,
                "message": "更新包不存在，请先下载更新"
            }
        
        try:
            from backend.src.utils.paths import get_project_root
            base_path = get_project_root()
            
            target_dir = base_path
            main_exe = base_path / "Comfyui-Box.exe"
            updater_exe = base_path / "Comfyui-BoxUpdater_v1.0.exe"
            old_updater_exe = base_path / "Updater.exe"
            
            if not updater_exe.exists() and old_updater_exe.exists():
                updater_exe = old_updater_exe
            
            logger.info(f"[UpdateController] 基础路径: {base_path}")
            logger.info(f"[UpdateController] 更新包: {zip_path}")
            logger.info(f"[UpdateController] 目标目录: {target_dir}")
            logger.info(f"[UpdateController] 主程序: {main_exe}")
            logger.info(f"[UpdateController] 更新器: {updater_exe}")
            
            if not updater_exe.exists():
                logger.error(f"[UpdateController] 更新器不存在: {updater_exe}")
                return {
                    "success": False,
                    "message": "更新器程序不存在，请重新安装应用"
                }
            
            if not main_exe.exists():
                logger.warning(f"[UpdateController] 主程序不存在: {main_exe}")
            
            cmd = [str(updater_exe), str(zip_path), str(target_dir), str(main_exe)]
            logger.info(f"[UpdateController] 启动命令: {' '.join(cmd)}")
            
            subprocess.Popen(
                cmd,
                creationflags=subprocess.CREATE_NEW_CONSOLE
            )
            
            logger.info("[UpdateController] 更新器已启动，准备退出主程序")
            
            def delayed_exit():
                import time
                import os
                time.sleep(2)
                logger.info("[UpdateController] 正在退出主程序...")
                
                # 先销毁悬浮窗
                try:
                    from backend.src.ui.floating_window import floating_window_manager
                    if floating_window_manager:
                        floating_window_manager.destroy()
                        logger.info("[UpdateController] 悬浮窗已销毁")
                except Exception as e:
                    logger.warning(f"[UpdateController] 销毁悬浮窗失败: {e}")
                
                # 再销毁主窗口
                if self._window:
                    try:
                        self._window.destroy()
                    except Exception as e:
                        logger.warning(f"[UpdateController] 关闭窗口失败: {e}")
                
                # 强制退出进程（pywebview 事件循环可能还在跑）
                time.sleep(1)
                logger.info("[UpdateController] 强制退出进程")
                os._exit(0)
            
            threading.Thread(target=delayed_exit, daemon=True).start()
            
            return {
                "success": True,
                "message": "正在启动更新器..."
            }
            
        except Exception as e:
            logger.error(f"[UpdateController] 应用更新失败: {e}")
            import traceback
            traceback.print_exc()
            return {
                "success": False,
                "message": f"应用更新失败: {str(e)}"
            }
    
    def cancel_download(self) -> Dict:
        """
        取消下载
        
        Returns:
            {
                "success": bool,
                "message": str
            }
        """
        if self._downloader.is_downloading:
            self._downloader.cancel_download()
            return {
                "success": True,
                "message": "已取消下载"
            }
        
        return {
            "success": False,
            "message": "没有正在进行的下载"
        }
    
    def clear_download_cache(self) -> Dict:
        """
        清理下载缓存
        
        Returns:
            {
                "success": bool,
                "message": str
            }
        """
        try:
            current_version = self._checker.current_version
            self._downloader.cleanup_old_cache(current_version)
            return {
                "success": True,
                "message": "已清理旧版本缓存"
            }
        except Exception as e:
            logger.error(f"[UpdateController] 清理缓存失败: {e}")
            return {
                "success": False,
                "message": f"清理缓存失败: {str(e)}"
            }
    
    def cleanup(self):
        """清理临时文件"""
        self._downloader.cleanup()
    
    @property
    def current_version(self) -> str:
        """获取当前版本号"""
        return self._checker.current_version
    
    @property
    def update_info(self) -> Optional[Dict]:
        """获取更新信息"""
        return self._update_info
