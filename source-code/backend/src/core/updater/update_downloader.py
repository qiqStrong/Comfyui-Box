"""
更新包下载适配器。

**这里只放「更新包」的业务差异，传输一律委托给 `core/download` 领域。**

为什么是适配器而不是让 controller 直接调领域：更新包有一堆只属于它的规则
（GitHub 镜像候选、私有库资产 API、按版本判断半成品是否还有效、旧版本缓存
清理），这些不该污染通用下载领域；而分片、续传、校验、多源重试这些技术核心
也不该在这里再实现一遍。

对外契约（`UpdateController` 依赖，勿改）：
`check_local_file` / `get_partial_download_info` / `download` /
`cancel_download` / `cleanup` / `cleanup_old_cache` / `verify_download` /
`downloaded_path` / `is_downloading` / `temp_dir`
"""

import os
from datetime import datetime
from typing import Dict, List, Optional

from backend.src.core.download import (
    DownloadCancelled,
    DownloadError,
    DownloadRequest,
    RetryPolicy,
    Source,
    calculate_sha256,
    describe_for_user,
    discard_partial,
    download as download_file,
    inspect_partial,
    load_metadata,
)
from backend.src.utils.logger import app_logger as logger

PART_SUFFIX = ".downloading"
META_SUFFIX = ".meta"
SEG_STATE_SUFFIX = ".seg.json"
# 只用于构造「查进度 / 丢弃半成品」的请求，这些路径不会真的发起下载。
PLACEHOLDER_URL = "https://placeholder.invalid/x.zip"


class UpdateDownloader:
    """更新包下载管理器。

    传输能力来自 `core/download`；本类只负责构造更新包的请求与翻译结果。
    """

    # 256KB：之前 8KB 一块，129MB 要读 16000 次并回调 16000 次，纯开销
    CHUNK_SIZE = 256 * 1024
    REQUEST_TIMEOUT = 30
    # GitHub release 单连接常被限到两三百 KB/s，多连接才能吃满带宽；
    # 源不支持 Range 时领域层会自动退回单连接。
    SEGMENT_CONNECTIONS = 4

    def __init__(self, temp_dir: Optional[str] = None, settings_manager=None):
        """初始化下载管理器。

        Args:
            temp_dir: 临时目录路径，为 None 时使用更新缓存目录。
            settings_manager: 设置管理器实例（用于获取代理与 GitHub token）。
        """
        self._temp_dir = temp_dir or self._get_default_temp_dir()
        self._settings_manager = settings_manager
        self._downloaded_path: Optional[str] = None
        self._is_downloading = False
        self._cancel_flag = False

    # ------------------------------------------------------------ 代理与目录

    def _get_proxy_config(self) -> Optional[Dict]:
        """获取代理配置；未启用或配置无效返回 None。"""
        try:
            if not self._settings_manager:
                from backend.src.core.settings_manager import SettingsManager
                self._settings_manager = SettingsManager()

            result = self._settings_manager.get_settings()
            if not result.get("success"):
                return None

            proxy = result.get("settings", {}).get("proxy", {})
            if not proxy.get("enabled"):
                return None

            host = str(proxy.get("host", "")).strip()
            port = str(proxy.get("port", "")).strip()
            if not host or not port:
                return None

            proxy_url = f"http://{host}:{port}"
            logger.debug(f"[UpdateDownloader] 使用代理: {proxy_url}")
            return {"http": proxy_url, "https": proxy_url}
        except Exception as error:
            logger.error(f"[UpdateDownloader] 获取代理配置失败: {error}")
            return None

    def _get_default_temp_dir(self) -> str:
        from backend.src.utils.paths import get_update_cache_dir
        return str(get_update_cache_dir())

    # ------------------------------------------------------------ 本地文件检查

    def calculate_file_hash(self, file_path: str) -> str:
        """计算文件的 SHA256 hash。"""
        return calculate_sha256(file_path)

    def check_local_file(self, expected_hash: str, filename: str) -> Dict:
        """检查本地是否已有匹配的更新包。"""
        file_path = os.path.join(self._temp_dir, filename)
        result = {"exists": False, "file_path": "", "hash_match": False, "file_size": 0}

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
                logger.warning(
                    f"[UpdateDownloader] 本地文件 hash 不匹配: {actual_hash[:16]}... != {expected_hash[:16]}..."
                )
        else:
            result["hash_match"] = True
            logger.info("[UpdateDownloader] 无预期 hash，跳过验证")

        return result

    def verify_download(self, file_path: str, expected_size: int) -> bool:
        """验证下载文件的大小。"""
        try:
            if not os.path.exists(file_path):
                logger.warning(f"[UpdateDownloader] 文件不存在: {file_path}")
                return False
            return expected_size <= 0 or os.path.getsize(file_path) == expected_size
        except OSError as error:
            logger.error(f"[UpdateDownloader] 验证下载文件失败: {error}")
            return False

    # ------------------------------------------------------------ 续传信息

    def get_partial_download_info(self, filename: str, expected_version: str, expected_hash: str) -> Dict:
        """获取部分下载信息（用于断点续传）。"""
        request = self._build_request(
            sources=[Source(url=PLACEHOLDER_URL)],
            filename=filename,
            file_size=0,
            file_hash=expected_hash or "",
            version=expected_version or "",
        )
        info = inspect_partial(request, {"version": expected_version or ""})
        saved = load_metadata(request.meta_path)

        return {
            "has_partial": info.has_partial,
            "partial_file": info.part_path,
            "downloaded_size": info.downloaded,
            "total_size": info.total,
            "percentage": info.percentage,
            "version_match": bool(saved) and saved.get("version") == expected_version,
            "hash_match": bool(saved) and saved.get("expected_digest") == expected_hash,
        }

    # ------------------------------------------------------------ 下载主流程

    def download(
        self,
        url: str,
        file_size: int = 0,
        file_hash: Optional[str] = None,
        progress_callback=None,
        dev_token: Optional[str] = None,
        asset_id: Optional[int] = None,
        repo_owner: Optional[str] = None,
        repo_name: Optional[str] = None,
        version: Optional[str] = None,
    ) -> Dict:
        """下载更新包。

        Returns:
            ``{success, zip_path, error, from_local, resumed}``
        """
        if self._is_downloading:
            return {"success": False, "error": "已有下载任务在进行中"}

        self._is_downloading = True
        self._cancel_flag = False
        filename = self._resolve_filename(url)

        try:
            candidates = self._build_candidates(url, dev_token, asset_id, repo_owner, repo_name)
            request = self._build_request(
                sources=candidates,
                filename=filename,
                file_size=file_size,
                file_hash=file_hash or "",
                version=version or "",
                progress_callback=progress_callback,
            )
            result = download_file(request)
            self._downloaded_path = result.path

            return {
                "success": True,
                "zip_path": result.path,
                "from_local": result.from_existing,
                "resumed": result.resumed,
            }
        except DownloadCancelled:
            return {"success": False, "error": "下载已取消"}
        except (DownloadError, OSError) as error:
            logger.error(f"[UpdateDownloader] 下载失败: {error}")
            return {"success": False, "error": describe_for_user(error)}
        finally:
            self._is_downloading = False

    def _resolve_filename(self, url: str) -> str:
        """从 URL 推断文件名；不是 zip 时兜底生成一个。"""
        filename = url.split("/")[-1]
        if not filename.endswith(".zip"):
            filename = f"Comfyui-Box-update-{int(datetime.now().timestamp())}.zip"
        return filename

    def _build_request(
        self,
        sources: List[Source],
        filename: str,
        file_size: int,
        file_hash: str,
        version: str,
        progress_callback=None,
    ) -> DownloadRequest:
        """把更新包的差异翻译成领域请求。

        差异只有三处：候选源来自 GitHub 镜像策略、凭据只发 GitHub 官方域、
        半成品要按版本判断是否还有效。其余（分片 / 续传 / 校验 / 换源重试）
        全部是领域层的事。
        """
        return DownloadRequest(
            sources=sources,
            destination=os.path.join(self._temp_dir, filename),
            expected_size=file_size,
            expected_digest=file_hash,
            digest_algorithm="sha256",
            connections=self.SEGMENT_CONNECTIONS,
            chunk_size=self.CHUNK_SIZE,
            timeout=(10, self.REQUEST_TIMEOUT),
            resume=True,
            reuse_existing=True,
            allowed_hosts=("api.github.com", "github.com", "objects.githubusercontent.com"),
            retry=RetryPolicy(max_attempts=3, max_source_switches=2),
            part_suffix=PART_SUFFIX,
            meta_suffix=META_SUFFIX,
            proxies=self._get_proxy_config(),
            on_progress=progress_callback,
            should_cancel=lambda: self._cancel_flag,
            label=filename,
            fingerprint={"version": version} if version else {},
        )

    def _build_candidates(
        self,
        url: str,
        dev_token: Optional[str],
        asset_id: Optional[int],
        repo_owner: Optional[str],
        repo_name: Optional[str],
    ) -> List[Source]:
        """构造候选下载源：镜像主节点 → 镜像备用 → GitHub 直连。

        源是一个列表而不是单个地址：前一个挂了自动换下一个，
        而不是让用户自己去猜哪个镜像能用。
        """
        headers = {"User-Agent": "Comfyui-Box-UpdateDownloader"}

        token = dev_token
        if not token and self._settings_manager:
            token = self._settings_manager.get_github_api_token()

        if token and asset_id and repo_owner and repo_name:
            api_url = f"https://api.github.com/repos/{repo_owner}/{repo_name}/releases/assets/{asset_id}"
            logger.info(f"[UpdateDownloader] 使用 GitHub API 下载私有仓库资产 (asset_id={asset_id})")
            return [Source(
                url=api_url,
                headers={**headers, "Accept": "application/octet-stream"},
                label="GitHub API",
                requires_auth=True,
            )]

        candidates: List[Source] = []
        try:
            from backend.src.utils.github_mirror import github_mirror_manager
            if github_mirror_manager.is_enabled():
                preset = github_mirror_manager.get_current_preset() or {}
                mirrors = [preset.get("release")]
                mirrors.extend(preset.get("fallback", {}).get("release", []) or [])
                for mirror in dict.fromkeys(item for item in mirrors if item):
                    transformed = github_mirror_manager._do_transform(url, mirror, "release")
                    if transformed == url:
                        continue
                    mirror_headers = github_mirror_manager._get_recommended_headers(mirror, "release")
                    candidates.append(Source(
                        url=transformed,
                        headers={**headers, **mirror_headers},
                        label=f"镜像 {mirror}",
                    ))
        except Exception as error:
            logger.dev(f"[UpdateDownloader] 获取镜像设置失败: {error}")

        candidates.append(Source(url=url, headers=headers, label="GitHub 直连"))
        return candidates

    # ------------------------------------------------------------ 元数据与清理

    def _get_metadata_path(self, filename: str) -> str:
        """获取元数据文件路径。"""
        return os.path.join(self._temp_dir, filename + META_SUFFIX)

    def _get_partial_file_path(self, filename: str) -> str:
        """获取部分下载文件路径。"""
        return os.path.join(self._temp_dir, filename + PART_SUFFIX)

    def cancel_download(self) -> None:
        """取消当前下载。"""
        self._cancel_flag = True

    def discard_partial(self, filename: str) -> None:
        """丢弃指定文件的未完成下载。"""
        request = self._build_request(
            sources=[Source(url=PLACEHOLDER_URL)],
            filename=filename,
            file_size=0,
            file_hash="",
            version="",
        )
        discard_partial(request)

    def cleanup(self) -> None:
        """清理已下载的临时文件。"""
        try:
            if self._downloaded_path and os.path.exists(self._downloaded_path):
                os.remove(self._downloaded_path)
                logger.info(f"[UpdateDownloader] 已清理临时文件: {self._downloaded_path}")
                self._downloaded_path = None
        except OSError as error:
            logger.warning(f"[UpdateDownloader] 清理临时文件失败: {error}")

    def cleanup_old_cache(self, current_version: str) -> None:
        """清理旧版本的缓存文件。"""
        try:
            for file in os.listdir(self._temp_dir):
                if not file.endswith(".zip") or current_version in file:
                    continue
                file_path = os.path.join(self._temp_dir, file)
                os.remove(file_path)
                logger.info(f"[UpdateDownloader] 已清理旧版本缓存: {file}")
                for suffix in (PART_SUFFIX, META_SUFFIX, PART_SUFFIX + SEG_STATE_SUFFIX):
                    extra = os.path.join(self._temp_dir, file + suffix)
                    if os.path.exists(extra):
                        os.remove(extra)
        except OSError as error:
            logger.warning(f"[UpdateDownloader] 清理旧缓存失败: {error}")

    @property
    def downloaded_path(self) -> Optional[str]:
        """获取已下载文件路径。"""
        return self._downloaded_path

    @property
    def is_downloading(self) -> bool:
        """是否正在下载。"""
        return self._is_downloading

    @property
    def temp_dir(self) -> str:
        """获取临时目录。"""
        return self._temp_dir
