"""
下载管理器
用于下载更新包，支持分片并发、断点续传和本地文件检查
"""

import os
import json
import time
import hashlib
import requests
from typing import Dict, List, Optional, Callable, TYPE_CHECKING
from pathlib import Path
from datetime import datetime

from backend.src.utils.logger import app_logger as logger
from . import segmented_download

if TYPE_CHECKING:
    from _hashlib import Hash as HashType
else:
    HashType = object


class _PrecomputedDigest:
    """把已经算好的 SHA256 伪装成 hashlib 对象，喂给 _finalize_download 复用校验逻辑。"""

    def __init__(self, hexdigest: str):
        self._hexdigest = hexdigest

    def hexdigest(self) -> str:
        return self._hexdigest


class UpdateDownloader:
    """更新包下载管理器，支持分片并发与断点续传"""
    
    # 256KB：之前 8KB 一块，129MB 要读 16000 次并回调 16000 次，纯开销
    CHUNK_SIZE = 256 * 1024
    REQUEST_TIMEOUT = 30
    # 单文件分片并发数。GitHub release 单连接常被限到两三百 KB/s，
    # 多连接才能吃满带宽；源不支持 Range 时会自动退回单连接
    SEGMENT_CONNECTIONS = 4
    SEGMENT_MIN_SIZE = 4 * 1024 * 1024
    # 网络抖动时的自动续传次数（不清空已下载部分）
    AUTO_RETRY = 2
    PROGRESS_INTERVAL = 0.25
    
    def __init__(self, temp_dir: Optional[str] = None, settings_manager=None):
        """
        初始化下载管理器
        
        Args:
            temp_dir: 临时目录路径，为 None 时使用更新缓存目录
            settings_manager: 设置管理器实例（用于获取代理配置）
        """
        self._temp_dir = temp_dir or self._get_default_temp_dir()
        self._settings_manager = settings_manager
        self._downloaded_path: Optional[str] = None
        self._is_downloading = False
        self._cancel_flag = False
        self._current_metadata: Optional[Dict] = None
    
    def _get_proxy_config(self) -> Optional[Dict]:
        """
        获取代理配置
        
        Returns:
            dict: 代理配置 {"http": "...", "https": "..."}
            None: 如果代理未启用或配置无效
        """
        try:
            if not self._settings_manager:
                from backend.src.core.settings_manager import SettingsManager
                self._settings_manager = SettingsManager()
            
            result = self._settings_manager.get_settings()
            
            if not result.get("success"):
                return None
            
            settings = result.get("settings", {})
            proxy = settings.get("proxy", {})
            
            if not proxy.get("enabled"):
                return None
            
            host = proxy.get("host", "").strip()
            port = proxy.get("port", "").strip()
            
            if not host or not port:
                return None
            
            proxy_url = f"http://{host}:{port}"
            
            logger.debug(f"[UpdateDownloader] 使用代理: {proxy_url}")
            
            return {
                "http": proxy_url,
                "https": proxy_url
            }
        except Exception as e:
            logger.error(f"[UpdateDownloader] 获取代理配置失败: {e}")
            return None
    
    def _get_default_temp_dir(self) -> str:
        from backend.src.utils.paths import get_update_cache_dir
        return str(get_update_cache_dir())
    
    def calculate_file_hash(self, file_path: str) -> str:
        """
        计算文件的 SHA256 hash
        
        Args:
            file_path: 文件路径
            
        Returns:
            SHA256 hash 字符串
        """
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(self.CHUNK_SIZE), b""):
                sha256_hash.update(chunk)
        return sha256_hash.hexdigest()
    
    def check_local_file(self, expected_hash: str, filename: str) -> Dict:
        """
        检查本地是否已有匹配的更新包
        
        Args:
            expected_hash: 预期的 SHA256 hash
            filename: 文件名
            
        Returns:
            {
                "exists": bool,
                "file_path": str,
                "hash_match": bool,
                "file_size": int
            }
        """
        file_path = os.path.join(self._temp_dir, filename)
        
        result = {
            "exists": False,
            "file_path": "",
            "hash_match": False,
            "file_size": 0
        }
        
        if not os.path.exists(file_path):
            logger.debug(f"[UpdateDownloader] 本地文件不存在: {file_path}")
            return result
        
        result["exists"] = True
        result["file_path"] = file_path
        result["file_size"] = os.path.getsize(file_path)
        
        if expected_hash:
            logger.info(f"[UpdateDownloader] 正在验证本地文件 hash: {file_path}")
            actual_hash = self.calculate_file_hash(file_path)
            result["hash_match"] = actual_hash.lower() == expected_hash.lower()
            
            if result["hash_match"]:
                logger.info(f"[UpdateDownloader] 本地文件 hash 匹配: {actual_hash[:16]}...")
            else:
                logger.warning(f"[UpdateDownloader] 本地文件 hash 不匹配: {actual_hash[:16]}... != {expected_hash[:16]}...")
        else:
            result["hash_match"] = True
            logger.info(f"[UpdateDownloader] 无预期 hash，跳过验证")
        
        return result
    
    def _get_metadata_path(self, filename: str) -> str:
        """获取元数据文件路径"""
        return os.path.join(self._temp_dir, f"{filename}.meta")
    
    def _get_partial_file_path(self, filename: str) -> str:
        """获取部分下载文件路径"""
        return os.path.join(self._temp_dir, f"{filename}.downloading")
    
    def _save_download_metadata(self, metadata: Dict) -> bool:
        """
        保存下载元数据
        
        Args:
            metadata: 元数据字典
            
        Returns:
            是否保存成功
        """
        try:
            meta_path = self._get_metadata_path(metadata["filename"])
            metadata["last_updated_at"] = datetime.now().isoformat()
            
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(metadata, f, indent=2, ensure_ascii=False)
            
            self._current_metadata = metadata
            logger.debug(f"[UpdateDownloader] 已保存元数据: {meta_path}")
            return True
        except Exception as e:
            logger.error(f"[UpdateDownloader] 保存元数据失败: {e}")
            return False
    
    def _load_download_metadata(self, filename: str) -> Optional[Dict]:
        """
        加载下载元数据
        
        Args:
            filename: 文件名
            
        Returns:
            元数据字典，失败返回 None
        """
        try:
            meta_path = self._get_metadata_path(filename)
            
            if not os.path.exists(meta_path):
                return None
            
            with open(meta_path, "r", encoding="utf-8") as f:
                metadata = json.load(f)
            
            logger.debug(f"[UpdateDownloader] 已加载元数据: {meta_path}")
            return metadata
        except Exception as e:
            logger.error(f"[UpdateDownloader] 加载元数据失败: {e}")
            return None
    
    def _cleanup_partial_download(self, filename: str) -> bool:
        """
        清理部分下载文件和元数据
        
        Args:
            filename: 文件名
            
        Returns:
            是否清理成功
        """
        try:
            partial_file = self._get_partial_file_path(filename)
            meta_file = self._get_metadata_path(filename)
            seg_state = segmented_download.state_path(partial_file)
            
            for path, label in ((partial_file, "部分下载文件"), (seg_state, "分片状态文件"), (meta_file, "元数据文件")):
                if os.path.exists(path):
                    os.remove(path)
                    logger.info(f"[UpdateDownloader] 已清理{label}: {path}")
            
            return True
        except Exception as e:
            logger.error(f"[UpdateDownloader] 清理部分下载失败: {e}")
            return False
    
    def get_partial_download_info(self, filename: str, expected_version: str, expected_hash: str) -> Dict:
        """
        获取部分下载信息（用于断点续传）
        
        Args:
            filename: 文件名
            expected_version: 预期版本号
            expected_hash: 预期 hash
            
        Returns:
            {
                "has_partial": bool,
                "partial_file": str,
                "downloaded_size": int,
                "total_size": int,
                "percentage": int,
                "version_match": bool,
                "hash_match": bool
            }
        """
        result = {
            "has_partial": False,
            "partial_file": "",
            "downloaded_size": 0,
            "total_size": 0,
            "percentage": 0,
            "version_match": False,
            "hash_match": False
        }
        
        partial_file = self._get_partial_file_path(filename)
        
        if not os.path.exists(partial_file):
            return result
        
        metadata = self._load_download_metadata(filename)
        
        if not metadata:
            logger.warning(f"[UpdateDownloader] 发现部分下载文件但无元数据: {partial_file}")
            return result
        
        result["has_partial"] = True
        result["partial_file"] = partial_file
        # 分片下载会预分配整文件，此时文件大小 == 总大小，但实际只下了一部分。
        # 进度必须取元数据里记录的真实已下字节数，否则续传界面会显示 100%。
        file_size = os.path.getsize(partial_file)
        recorded = metadata.get("downloaded_size")
        if isinstance(recorded, int) and 0 <= recorded < file_size:
            result["downloaded_size"] = recorded
        else:
            result["downloaded_size"] = file_size
        result["total_size"] = metadata.get("expected_size", 0)
        result["version_match"] = metadata.get("version") == expected_version
        result["hash_match"] = metadata.get("expected_hash") == expected_hash
        
        if result["total_size"] > 0:
            result["percentage"] = int(result["downloaded_size"] / result["total_size"] * 100)
        
        logger.info(f"[UpdateDownloader] 发现部分下载: {result['downloaded_size']}/{result['total_size']} ({result['percentage']}%)")
        
        return result
    
    def download(
        self, 
        url: str, 
        file_size: int = 0,
        file_hash: Optional[str] = None,
        progress_callback: Optional[Callable[[int, int], None]] = None,
        dev_token: Optional[str] = None,
        asset_id: Optional[int] = None,
        repo_owner: Optional[str] = None,
        repo_name: Optional[str] = None,
        version: Optional[str] = None
    ) -> Dict:
        """
        下载更新包，支持分片并发与断点续传
        
        Args:
            url: 下载链接
            file_size: 预期文件大小（字节），用于验证
            file_hash: 预期 SHA256 hash，用于验证文件完整性
            progress_callback: 进度回调函数 (downloaded, total)
            dev_token: 开发模式 Token（优先于 settings.json Token）
            asset_id: GitHub 资产 ID（私有仓库下载需要）
            repo_owner: 仓库所有者（私有仓库下载需要）
            repo_name: 仓库名称（私有仓库下载需要）
            version: 版本号（用于元数据）
            
        Returns:
            {
                "success": bool,
                "zip_path": str,
                "error": str,
                "from_local": bool,
                "resumed": bool
            }
        """
        if self._is_downloading:
            return {
                "success": False,
                "error": "已有下载任务在进行中"
            }
        
        self._is_downloading = True
        self._cancel_flag = False
        
        filename = url.split("/")[-1]
        if not filename.endswith(".zip"):
            filename = f"Comfyui-Box-update-{int(datetime.now().timestamp())}.zip"
        
        partial_file = self._get_partial_file_path(filename)
        final_file = os.path.join(self._temp_dir, filename)
        
        try:
            local_check = self.check_local_file(file_hash, filename)
            if local_check["exists"] and local_check["hash_match"]:
                logger.info(f"[UpdateDownloader] 使用本地已存在的文件: {local_check['file_path']}")
                self._downloaded_path = local_check["file_path"]
                return {
                    "success": True,
                    "zip_path": local_check["file_path"],
                    "from_local": True,
                    "resumed": False
                }
            
            partial_info = self.get_partial_download_info(filename, version or "", file_hash or "")
            existing_size = 0
            if partial_info["has_partial"] and partial_info["version_match"] and partial_info["hash_match"]:
                existing_size = partial_info["downloaded_size"]
                logger.info(f"[UpdateDownloader] 发现有效的部分下载，尝试续传: {existing_size} 字节")
            elif partial_info["has_partial"]:
                logger.info("[UpdateDownloader] 部分下载已过期，清理后重新下载")
                self._cleanup_partial_download(filename)
            
            metadata = {
                "url": url,
                "filename": filename,
                "expected_hash": file_hash,
                "expected_size": file_size,
                "downloaded_size": existing_size,
                "started_at": datetime.now().isoformat(),
                "version": version
            }
            self._save_download_metadata(metadata)
            
            candidates = self._build_candidates(url, dev_token, asset_id, repo_owner, repo_name)
            fetched = self._fetch_to_partial(
                candidates, partial_file, file_size, progress_callback, metadata
            )
            if not fetched["success"]:
                return {"success": False, "error": fetched.get("error", "下载失败")}
            
            downloaded = fetched["downloaded"]
            total_size = fetched["total_size"]
            
            sha256_hash = None
            if file_hash:
                # 分片是乱序写入的，拼不出增量哈希，收尾时整读一遍（129MB 约 0.3 秒）
                sha256_hash = _PrecomputedDigest(self.calculate_file_hash(partial_file))
            
            return self._finalize_download(
                partial_file=partial_file,
                final_file=final_file,
                downloaded=downloaded,
                total_size=total_size,
                file_hash=file_hash,
                sha256_hash=sha256_hash,
                metadata=metadata,
                resumed=fetched.get("resumed", False) or existing_size > 0
            )
            
        except Exception as e:
            logger.error(f"[UpdateDownloader] 下载失败: {e}")
            return {
                "success": False,
                "error": f"下载失败: {str(e)}"
            }
        finally:
            self._is_downloading = False

    def _build_candidates(
        self,
        url: str,
        dev_token: Optional[str],
        asset_id: Optional[int],
        repo_owner: Optional[str],
        repo_name: Optional[str]
    ) -> List[tuple]:
        """构造候选下载源列表 [(url, headers, label), ...]，按优先级排列

        顺序：镜像主节点 → 镜像备用节点 → GitHub 直连。
        参考 models_manager 的做法：源是一个列表而不是单个地址，前一个挂了
        自动换下一个，而不是让用户自己去猜哪个镜像能用。
        """
        headers = {"User-Agent": "Comfyui-Box-UpdateDownloader"}
        
        token = dev_token
        if not token and self._settings_manager:
            token = self._settings_manager.get_github_api_token()
        
        if token and asset_id and repo_owner and repo_name:
            api_url = f"https://api.github.com/repos/{repo_owner}/{repo_name}/releases/assets/{asset_id}"
            logger.info(f"[UpdateDownloader] 使用 GitHub API 下载私有仓库资产 (asset_id={asset_id})")
            return [(
                api_url,
                {**headers, "Authorization": f"token {token}", "Accept": "application/octet-stream"},
                "GitHub API"
            )]
        
        candidates: List[tuple] = []
        try:
            from backend.src.utils.github_mirror import github_mirror_manager
            if github_mirror_manager.is_enabled():
                preset = github_mirror_manager.get_current_preset() or {}
                mirrors = [preset.get("release")]
                mirrors.extend(preset.get("fallback", {}).get("release", []) or [])
                for mirror in dict.fromkeys(m for m in mirrors if m):
                    transformed = github_mirror_manager._do_transform(url, mirror, "release")
                    if transformed == url:
                        continue
                    mirror_headers = github_mirror_manager._get_recommended_headers(mirror, "release")
                    candidates.append((transformed, {**headers, **mirror_headers}, f"镜像 {mirror}"))
        except Exception as e:
            logger.dev(f"[UpdateDownloader] 获取镜像设置失败: {e}")
        
        candidates.append((url, headers, "GitHub 直连"))
        return candidates

    def _fetch_to_partial(
        self,
        candidates: List[tuple],
        partial_file: str,
        total_hint: int,
        progress_callback: Optional[Callable[[int, int], None]],
        metadata: Dict
    ) -> Dict:
        """按候选源依次尝试下载到 .downloading，失败自动换源并续传

        models_manager 的 AUTO_RETRY：一次网络抖动不该让 129MB 白下，
        中断后从已落盘的字节继续，而不是从头再来。
        """
        proxies = self._get_proxy_config()
        last_error = "未知错误"
        attempts = 0
        source_index = 0
        
        while attempts <= self.AUTO_RETRY:
            if self._cancel_flag:
                return {"success": False, "error": "下载已取消"}
            
            cand_url, cand_headers, label = candidates[source_index % len(candidates)]
            logger.info(f"[UpdateDownloader] 下载源: {label}")
            
            result = self._download_from_source(
                cand_url, cand_headers, partial_file, total_hint,
                progress_callback, metadata, proxies
            )
            if result["success"]:
                return result
            if result.get("cancelled"):
                return {"success": False, "error": "下载已取消"}
            
            last_error = result.get("error", last_error)
            attempts += 1
            source_index += 1
            if attempts <= self.AUTO_RETRY:
                logger.warning(
                    f"[UpdateDownloader] 源 {label} 失败（{last_error}），"
                    f"自动续传重试 {attempts}/{self.AUTO_RETRY}"
                )
                time.sleep(min(attempts, 3))
        
        return {"success": False, "error": last_error}

    def _download_from_source(
        self,
        url: str,
        headers: Dict,
        partial_file: str,
        total_hint: int,
        progress_callback: Optional[Callable[[int, int], None]],
        metadata: Dict,
        proxies: Optional[Dict]
    ) -> Dict:
        """从单个源下载：能分片就分片并发，否则退回单连接流式"""
        probe = segmented_download.probe(
            url, headers, proxies, timeout=(10, self.REQUEST_TIMEOUT)
        )
        total = probe.total_size or total_hint
        existing = os.path.getsize(partial_file) if os.path.exists(partial_file) else 0
        
        if probe.supports_range and total >= self.SEGMENT_MIN_SIZE and self.SEGMENT_CONNECTIONS > 1:
            logger.info(
                f"[UpdateDownloader] 启用分片下载: {total} 字节，{self.SEGMENT_CONNECTIONS} 连接"
            )
            try:
                downloaded = segmented_download.download_segmented(
                    url,
                    partial_file,
                    total,
                    headers=headers,
                    proxies=proxies,
                    connections=self.SEGMENT_CONNECTIONS,
                    chunk_size=self.CHUNK_SIZE,
                    timeout=(10, self.REQUEST_TIMEOUT),
                    progress_cb=progress_callback,
                    should_cancel=lambda: self._cancel_flag,
                    initial_done=existing
                )
                metadata["expected_size"] = total
                metadata["downloaded_size"] = downloaded
                self._save_download_metadata(metadata)
                return {
                    "success": True,
                    "downloaded": downloaded,
                    "total_size": total,
                    "resumed": existing > 0
                }
            except segmented_download.RangeNotSupported:
                logger.info("[UpdateDownloader] 源不支持分片，退回单连接下载")
                # 分片会预分配整文件，留下的是带空洞的文件，单连接不能接着写
                self._remove_partial(partial_file)
            except segmented_download.SegmentedDownloadError as e:
                metadata["downloaded_size"] = e.done
                metadata["expected_size"] = total or metadata.get("expected_size", 0)
                self._save_download_metadata(metadata)
                if self._cancel_flag:
                    return {"success": False, "error": "下载已取消", "cancelled": True}
                return {"success": False, "error": str(e)}
        
        return self._stream_download(
            url, headers, partial_file, total, progress_callback, metadata, proxies
        )

    def _stream_download(
        self,
        url: str,
        headers: Dict,
        partial_file: str,
        total_hint: int,
        progress_callback: Optional[Callable[[int, int], None]],
        metadata: Dict,
        proxies: Optional[Dict]
    ) -> Dict:
        """单连接流式下载（Range 断点续传）"""
        # 分片下载会把文件预分配成总大小并乱序写入，文件里有空洞，
        # 它的"大小"不能当连续前缀用来续传，否则会拿 416 直接当成下完。
        if os.path.exists(segmented_download.state_path(partial_file)):
            logger.info("[UpdateDownloader] 发现分片状态文件，单连接需从头下载")
            self._remove_partial(partial_file)

        existing = os.path.getsize(partial_file) if os.path.exists(partial_file) else 0
        req_headers = dict(headers)
        if existing > 0:
            req_headers["Range"] = f"bytes={existing}-"
        
        try:
            response = requests.get(
                url,
                headers=req_headers,
                stream=True,
                timeout=self.REQUEST_TIMEOUT,
                proxies=proxies
            )
        except requests.RequestException as e:
            logger.error(f"[UpdateDownloader] 请求失败: {e}")
            return {"success": False, "error": f"网络连接失败: {e}"}
        
        with response:
            if response.status_code == 416 and existing > 0:
                return {
                    "success": True,
                    "downloaded": existing,
                    "total_size": max(existing, total_hint),
                    "resumed": True
                }
            
            if response.status_code not in (200, 206):
                return {
                    "success": False,
                    "error": f"下载失败，HTTP 状态码: {response.status_code}"
                }
            
            if existing > 0 and response.status_code == 206:
                mode, downloaded = "ab", existing
                total = total_hint or (existing + int(response.headers.get("Content-Length") or 0))
            else:
                if existing > 0:
                    logger.warning("[UpdateDownloader] 服务器不支持 Range，重新下载")
                mode, downloaded = "wb", 0
                total = int(response.headers.get("Content-Length") or 0) or total_hint
            
            metadata["expected_size"] = total
            last_report = 0.0
            last_meta_save = time.monotonic()
            
            try:
                with open(partial_file, mode) as f:
                    for chunk in response.iter_content(chunk_size=self.CHUNK_SIZE):
                        if self._cancel_flag:
                            logger.info("[UpdateDownloader] 下载已取消")
                            metadata["downloaded_size"] = downloaded
                            self._save_download_metadata(metadata)
                            return {"success": False, "error": "下载已取消", "cancelled": True}
                        
                        if not chunk:
                            continue
                        
                        f.write(chunk)
                        downloaded += len(chunk)
                        
                        now = time.monotonic()
                        if progress_callback and now - last_report >= self.PROGRESS_INTERVAL:
                            last_report = now
                            try:
                                progress_callback(downloaded, total)
                            except Exception as e:
                                logger.warning(f"[UpdateDownloader] 进度回调失败: {e}")
                        
                        if now - last_meta_save >= 1.0:
                            last_meta_save = now
                            metadata["downloaded_size"] = downloaded
                            self._save_download_metadata(metadata)
            except requests.RequestException as e:
                metadata["downloaded_size"] = downloaded
                self._save_download_metadata(metadata)
                logger.warning(f"[UpdateDownloader] 下载中断: {e}")
                return {"success": False, "error": f"下载中断: {e}"}
            
            metadata["downloaded_size"] = downloaded
            self._save_download_metadata(metadata)
            
            if total > 0 and downloaded < total:
                return {
                    "success": False,
                    "error": f"下载不完整 {downloaded}/{total} 字节"
                }
            
            return {
                "success": True,
                "downloaded": downloaded,
                "total_size": total or downloaded,
                "resumed": existing > 0 and mode == "ab"
            }

    def _remove_partial(self, partial_file: str) -> None:
        """删除 .downloading 及其分片状态文件"""
        for path in (partial_file, segmented_download.state_path(partial_file)):
            try:
                if os.path.exists(path):
                    os.remove(path)
            except OSError as e:
                logger.warning(f"[UpdateDownloader] 删除临时文件失败: {path} - {e}")

    def _finalize_download(
        self,
        partial_file: str,
        final_file: str,
        downloaded: int,
        total_size: int,
        file_hash: Optional[str],
        sha256_hash: Optional[HashType],
        metadata: Dict,
        resumed: bool
    ) -> Dict:
        """完成下载，验证并移动文件"""
        if total_size > 0 and downloaded != total_size:
            logger.warning(f"[UpdateDownloader] 文件大小不匹配: {downloaded} != {total_size}")
            metadata["downloaded_size"] = downloaded
            self._save_download_metadata(metadata)
            return {
                "success": False,
                "error": "文件大小不匹配，下载可能不完整"
            }
        
        if file_hash and sha256_hash:
            actual_hash = sha256_hash.hexdigest()
            if actual_hash.lower() != file_hash.lower():
                logger.error(f"[UpdateDownloader] SHA256 校验失败: {actual_hash[:16]}... != {file_hash[:16]}...")
                if os.path.exists(partial_file):
                    os.remove(partial_file)
                self._cleanup_partial_download(metadata["filename"])
                return {
                    "success": False,
                    "error": "文件校验失败，文件可能已损坏或被篡改"
                }
            logger.info(f"[UpdateDownloader] SHA256 校验通过: {actual_hash[:16]}...")
        
        if os.path.exists(final_file):
            os.remove(final_file)
        
        os.rename(partial_file, final_file)
        
        meta_path = self._get_metadata_path(metadata["filename"])
        if os.path.exists(meta_path):
            os.remove(meta_path)
        
        self._downloaded_path = final_file
        logger.info(f"[UpdateDownloader] 下载完成: {final_file}")
        
        return {
            "success": True,
            "zip_path": final_file,
            "from_local": False,
            "resumed": resumed
        }
    
    def cancel_download(self):
        """取消当前下载"""
        self._cancel_flag = True
    
    def verify_download(self, file_path: str, expected_size: int) -> bool:
        """
        验证下载文件
        
        Args:
            file_path: 文件路径
            expected_size: 预期文件大小（字节）
            
        Returns:
            验证是否通过
        """
        try:
            if not os.path.exists(file_path):
                logger.warning(f"[UpdateDownloader] 文件不存在: {file_path}")
                return False
            
            actual_size = os.path.getsize(file_path)
            
            if expected_size > 0 and actual_size != expected_size:
                logger.warning(f"[UpdateDownloader] 文件大小不匹配: {actual_size} != {expected_size}")
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"[UpdateDownloader] 验证文件失败: {e}")
            return False
    
    def cleanup(self):
        """清理临时文件"""
        try:
            if self._downloaded_path and os.path.exists(self._downloaded_path):
                os.remove(self._downloaded_path)
                logger.info(f"[UpdateDownloader] 已清理临时文件: {self._downloaded_path}")
                self._downloaded_path = None
        except Exception as e:
            logger.warning(f"[UpdateDownloader] 清理临时文件失败: {e}")
    
    def cleanup_old_cache(self, current_version: str):
        """
        清理旧版本的缓存文件
        
        Args:
            current_version: 当前版本号
        """
        try:
            for file in os.listdir(self._temp_dir):
                if file.endswith(".zip") and current_version not in file:
                    file_path = os.path.join(self._temp_dir, file)
                    os.remove(file_path)
                    logger.info(f"[UpdateDownloader] 已清理旧版本缓存: {file}")
                    
                    meta_path = self._get_metadata_path(file)
                    if os.path.exists(meta_path):
                        os.remove(meta_path)
                    
                    partial_path = self._get_partial_file_path(file)
                    if os.path.exists(partial_path):
                        os.remove(partial_path)
                    
                    seg_state = segmented_download.state_path(partial_path)
                    if os.path.exists(seg_state):
                        os.remove(seg_state)
        except Exception as e:
            logger.warning(f"[UpdateDownloader] 清理旧缓存失败: {e}")
    
    @property
    def downloaded_path(self) -> Optional[str]:
        """获取已下载文件路径"""
        return self._downloaded_path
    
    @property
    def is_downloading(self) -> bool:
        """是否正在下载"""
        return self._is_downloading
    
    @property
    def temp_dir(self) -> str:
        """获取临时目录"""
        return self._temp_dir
