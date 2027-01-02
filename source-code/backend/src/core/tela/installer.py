"""
tela 检查更新、下载、SHA256 校验与覆盖安装。

安装流程：GitHub Release API 查最新版 → 下载 zip → 校验 SHA256SUMS.txt →
安全解压（拒绝路径穿越/符号链接/超限）→ 停用检查后原子替换安装目录。

传输层走 `core/download` 领域：这里只表达「tela 要什么」（单源、官方域白名单、
要 SHA256），分片/续传/多源重试都由领域层负责。
"""

import os
import shutil
import tempfile
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

import requests

from backend.src.core.download import (
    DownloadRequest,
    RetryPolicy,
    Source,
    download as download_file,
)
from backend.src.utils.logger import app_logger as logger
from . import tela_locator

RELEASE_API_URL = "https://api.github.com/repos/sfumato-ai/tela/releases/latest"
RELEASE_PAGE = "https://github.com/sfumato-ai/tela/releases"
MAX_ARCHIVE_MEMBERS = 5000
MAX_TOTAL_EXTRACT_BYTES = 4 * 1024 * 1024 * 1024
CHUNK_SIZE = 256 * 1024
ALLOWED_HOSTS = {
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "raw.githubusercontent.com",
}


class InstallCancelled(RuntimeError):
    """用户取消安装。"""


def _parse_version(value: str) -> Optional[tuple]:
    text = (value or "").strip().lstrip("vV")
    if not text:
        return None
    parts = []
    for piece in text.split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def is_newer_version(latest: str, current: str) -> bool:
    """比较版本号：latest 大于 current 返回 True。"""
    latest_tuple, current_tuple = _parse_version(latest), _parse_version(current)
    if not latest_tuple:
        return False
    if not current_tuple:
        return True
    length = max(len(latest_tuple), len(current_tuple))
    return latest_tuple + (0,) * (length - len(latest_tuple)) > current_tuple + (0,) * (length - len(current_tuple))


def parse_sha256sums(text: str, filename: str) -> str:
    """从 SHA256SUMS.txt 中找出指定文件名的哈希。"""
    for line in (text or "").splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == filename:
            digest = parts[0].lower()
            if len(digest) == 64 and all(ch in "0123456789abcdef" for ch in digest):
                return digest
    return ""


def select_release_asset(assets: List[Dict], variant: str) -> Optional[Dict]:
    """按 CUDA 变体挑选 Windows 发行包。"""
    target = f"tela-windows-x86_64-{variant}.zip"
    for asset in assets or []:
        if asset.get("name") == target:
            return asset
    return None


class TelaInstaller:
    """后台安装/更新管理器（单任务）。"""

    def __init__(self, settings_manager=None):
        self._settings_manager = settings_manager
        self._lock = threading.Lock()
        self._cancel_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._state = self._idle_state()

    @staticmethod
    def _idle_state() -> Dict:
        return {
            "state": "idle",
            "phase": "",
            "version": "",
            "asset_name": "",
            "install_dir": "",
            "downloaded": 0,
            "total": 0,
            "percentage": 0,
            "speed_bps": 0,
            "eta_seconds": None,
            "message": "",
            "error": "",
            "started_at": "",
            "finished_at": "",
        }

    def _get_proxies(self) -> Optional[Dict]:
        try:
            if not self._settings_manager:
                return None
            result = self._settings_manager.get_settings()
            if not result.get("success"):
                return None
            proxy = result.get("settings", {}).get("proxy", {})
            if not proxy.get("enabled"):
                return None
            host, port = str(proxy.get("host", "")).strip(), str(proxy.get("port", "")).strip()
            if not host or not port:
                return None
            url = f"http://{host}:{port}"
            return {"http": url, "https": url}
        except Exception as error:
            logger.debug(f"[TelaInstaller] 读取代理配置失败: {error}")
            return None

    def _request(self, url: str, timeout: int = 15, stream: bool = False):
        return requests.get(
            url,
            timeout=timeout,
            stream=stream,
            proxies=self._get_proxies(),
            headers={"User-Agent": "Comfyui-Box", "Accept": "application/json"},
        )

    def check_release(self, current_version: str = "", variant: str = "auto") -> Dict:
        """查询 GitHub 最新 Release，返回版本、资产与校验信息。"""
        resolved_variant = variant
        gpu = None
        if resolved_variant == "auto":
            gpu = tela_locator.get_gpu_info()
            resolved_variant = gpu.get("recommended_variant", "cu128")
        try:
            response = self._request(RELEASE_API_URL, timeout=15)
            if response.status_code != 200:
                return {"success": False, "error": f"GitHub API 返回 {response.status_code}",
                        "variant": resolved_variant}
            payload = response.json()
        except requests.RequestException as error:
            logger.warning(f"[TelaInstaller] 检查更新失败: {error}")
            return {"success": False, "error": f"无法连接 GitHub：{error}", "variant": resolved_variant}
        assets = payload.get("assets", [])
        asset = select_release_asset(assets, resolved_variant)
        if not asset:
            return {"success": False, "error": f"未找到 {resolved_variant} 对应的 Windows 发行包",
                    "variant": resolved_variant}
        latest_version = str(payload.get("tag_name", "")).lstrip("vV")
        sha256 = self._fetch_sha256(asset.get("browser_download_url", ""), asset.get("name", ""))
        checked_at = time.strftime("%Y-%m-%d %H:%M:%S")
        return {
            "success": True,
            "latest_version": latest_version,
            "current_version": current_version,
            "has_update": is_newer_version(latest_version, current_version),
            "published_at": payload.get("published_at", ""),
            "release_notes": str(payload.get("body", ""))[:4000],
            "html_url": payload.get("html_url", RELEASE_PAGE),
            "variant": resolved_variant,
            "asset_name": asset.get("name", ""),
            "asset_size": asset.get("size", 0),
            "download_url": asset.get("browser_download_url", ""),
            "sha256": sha256,
            "checked_at": checked_at,
            "error": "",
        }

    def _fetch_sha256(self, download_url: str, asset_name: str) -> str:
        if not download_url or not asset_name:
            return ""
        sums_url = download_url.rsplit("/", 1)[0] + "/SHA256SUMS.txt"
        try:
            response = self._request(sums_url, timeout=15)
            if response.status_code == 200:
                return parse_sha256sums(response.text, asset_name)
        except requests.RequestException as error:
            logger.warning(f"[TelaInstaller] 获取 SHA256SUMS.txt 失败: {error}")
        return ""

    def start_install(self, version: str, download_url: str, asset_name: str,
                      sha256: str = "", install_dir: str = "") -> Dict:
        """启动后台安装/更新，立即返回。"""
        with self._lock:
            if self._state.get("state") in ("downloading", "verifying", "extracting", "installing"):
                return {"success": False, "error": "已有安装任务正在进行"}
            if not self._is_allowed_url(download_url):
                return {"success": False, "error": "下载地址不合法"}
            target_dir = Path(install_dir).expanduser() if install_dir else tela_locator.get_default_install_dir()
            if not target_dir.is_absolute():
                target_dir = target_dir.resolve()
            self._cancel_event.clear()
            self._state = self._idle_state()
            self._state.update({
                "state": "downloading", "phase": "准备下载", "version": version,
                "asset_name": asset_name, "install_dir": str(target_dir),
                "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            })
            self._thread = threading.Thread(
                target=self._worker,
                args=(download_url, asset_name, sha256, target_dir),
                daemon=True,
            )
            self._thread.start()
        return {"success": True, "message": "已开始下载"}

    @staticmethod
    def _is_allowed_url(url: str) -> bool:
        if not isinstance(url, str) or not url.startswith("https://"):
            return False
        host = url.split("://", 1)[1].split("/", 1)[0].split(":", 1)[0].lower()
        return host in ALLOWED_HOSTS

    def get_status(self) -> Dict:
        """返回安装进度快照。"""
        with self._lock:
            return dict(self._state)

    def cancel_install(self) -> Dict:
        """请求取消当前安装任务。"""
        with self._lock:
            active = self._state.get("state") in ("downloading", "verifying", "extracting", "installing")
            if not active:
                return {"success": False, "message": "当前没有进行中的安装任务"}
            self._cancel_event.set()
        return {"success": True, "message": "已请求取消"}

    def _update(self, **fields) -> None:
        with self._lock:
            self._state.update(fields)

    def _worker(self, download_url: str, asset_name: str, sha256: str, install_dir: Path) -> None:
        temp_root = Path(tempfile.mkdtemp(prefix="tela-install-"))
        try:
            archive_path = temp_root / asset_name
            self._download(download_url, archive_path, sha256)
            if self._cancel_event.is_set():
                raise InstallCancelled()
            self._update(state="extracting", phase="解压安装包")
            extract_dir = temp_root / "extract"
            self._safe_extract(archive_path, extract_dir)
            root = self._find_extract_root(extract_dir)
            self._update(state="installing", phase="替换安装文件")
            self._swap_install_dir(root, install_dir)
            self._update(state="done", phase="安装完成", percentage=100,
                         finished_at=time.strftime("%Y-%m-%d %H:%M:%S"), message="安装完成")
        except InstallCancelled:
            self._update(state="cancelled", phase="已取消", message="安装已取消",
                         finished_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        except Exception as error:
            logger.error(f"[TelaInstaller] 安装失败: {error}")
            self._update(state="error", phase="安装失败", error=str(error),
                         finished_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        finally:
            shutil.rmtree(temp_root, ignore_errors=True)

    def _download(self, url: str, target: Path, sha256: str = "") -> None:
        """下载安装包到 target，SHA256 校验由领域层完成。

        tela 的差异全部表达为 `DownloadRequest` 字段：单源、只信任官方域、
        要摘要校验。分片、续传、重试都不在这里实现。
        """
        started = time.time()

        def on_progress(downloaded: int, total: int) -> None:
            self._record_download(downloaded, total, started)

        request = DownloadRequest(
            sources=[Source(url=url, label="GitHub 官方")],
            destination=str(target),
            expected_digest=sha256,
            digest_algorithm="sha256",
            connections=4,
            chunk_size=CHUNK_SIZE,
            allowed_hosts=tuple(ALLOWED_HOSTS),
            proxies=self._get_proxies(),
            retry=RetryPolicy(max_attempts=3, max_source_switches=0),
            on_progress=on_progress,
            should_cancel=self._cancel_event.is_set,
            reuse_existing=False,
            label=f"tela {target.name}",
        )
        self._update(state="downloading", phase="下载安装包")
        download_file(request)

    def _record_download(self, downloaded: int, total: int, started: float) -> None:
        elapsed = max(time.time() - started, 0.001)
        speed = int(downloaded / elapsed)
        percentage = min(99, int(downloaded * 100 / total)) if total else 0
        eta = int((total - downloaded) / speed) if total and speed > 0 else None
        self._update(downloaded=downloaded, total=total, percentage=percentage,
                     speed_bps=speed, eta_seconds=eta, phase="下载安装包")

    @staticmethod
    def _safe_extract(archive_path: Path, destination: Path) -> None:
        """安全解压：拒绝绝对路径、目录穿越、符号链接与超限压缩包。"""
        destination.mkdir(parents=True, exist_ok=True)
        root = destination.resolve()
        with zipfile.ZipFile(archive_path) as archive:
            members = archive.infolist()
            if len(members) > MAX_ARCHIVE_MEMBERS:
                raise RuntimeError("压缩包成员数量超出安全上限")
            if sum(member.file_size for member in members) > MAX_TOTAL_EXTRACT_BYTES:
                raise RuntimeError("压缩包解压体积超出安全上限")
            for member in members:
                mode = member.external_attr >> 16
                if (mode & 0o170000) == 0o120000:
                    raise RuntimeError("压缩包包含符号链接，已拒绝解压")
                target = (destination / member.filename).resolve()
                if root not in target.parents and target != root:
                    raise RuntimeError("压缩包包含非法路径，已拒绝解压")
                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as source, open(target, "wb") as sink:
                    shutil.copyfileobj(source, sink, length=1024 * 1024)

    @staticmethod
    def _find_extract_root(extract_dir: Path) -> Path:
        if (extract_dir / "bin" / "tela.exe").is_file():
            return extract_dir
        for child in extract_dir.iterdir():
            if child.is_dir() and (child / "bin" / "tela.exe").is_file():
                return child
        raise RuntimeError("安装包内未找到 bin/tela.exe")

    def _swap_install_dir(self, new_root: Path, install_dir: Path) -> None:
        running = self._find_running_tela(install_dir)
        if running:
            raise RuntimeError(f"检测到 tela 进程正在运行（PID {running}），请先关闭后再安装/更新")
        install_dir.parent.mkdir(parents=True, exist_ok=True)
        backup = install_dir.with_name(f"{install_dir.name}.bak-{uuid.uuid4().hex[:8]}")
        had_old = install_dir.exists()
        if had_old:
            install_dir.rename(backup)
        try:
            shutil.move(str(new_root), str(install_dir))
        except Exception:
            if had_old and backup.exists() and not install_dir.exists():
                backup.rename(install_dir)
            raise
        if had_old:
            shutil.rmtree(backup, ignore_errors=True)

    @staticmethod
    def _find_running_tela(install_dir: Path) -> List[int]:
        try:
            import psutil
        except ImportError:
            return []
        target = str(install_dir.resolve()).lower()
        pids: List[int] = []
        for proc in psutil.process_iter(["pid", "name", "exe"]):
            try:
                exe = (proc.info.get("exe") or "").lower()
                if proc.info.get("name", "").lower() == "tela.exe" and exe.startswith(target):
                    pids.append(proc.info["pid"])
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return pids
