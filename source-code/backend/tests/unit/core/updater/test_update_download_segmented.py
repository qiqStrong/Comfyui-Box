"""更新包下载适配器测试。

**测什么**：更新包独有的业务规则 —— 镜像候选顺序、私有库资产 API、
按版本判断半成品是否有效、旧缓存清理、对外返回契约。

**不测什么**：分片并发、区间续传、摘要校验、换源重试 —— 这些是技术核心，
由 `tests/unit/core/download/` 的 88 项测试覆盖。这里再测一遍就是重复，
而且会诱使人把技术核心塞回适配器。

背景：129MB 的更新包直连 GitHub 单连接只有两三百 KB/s，下完要七八分钟，
所以传输层要做多连接 Range 分片；这部分现在归 `core/download` 领域管。
"""

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

_BACKEND_DIR = Path(__file__).resolve().parents[4]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _path in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from backend.src.core.download import DownloadRequest, DownloadResult  # noqa: E402
from backend.src.core.download.repository import metadata as metadata_mod  # noqa: E402
from backend.src.core.updater import update_downloader as ud_module  # noqa: E402
from backend.src.core.updater.update_downloader import UpdateDownloader  # noqa: E402


def _make_downloader(tmp_path, monkeypatch):
    downloader = UpdateDownloader(temp_dir=str(tmp_path))
    monkeypatch.setattr(downloader, "_get_proxy_config", lambda: None)
    return downloader


class _FakeMirrorManager:
    def __init__(self, enabled=True):
        self._enabled = enabled

    def is_enabled(self):
        return self._enabled

    def get_current_preset(self):
        return {"release": "ghproxy.net", "fallback": {"release": ["fastgit.cc"]}}

    def _do_transform(self, url, mirror, url_type):
        return f"https://{mirror}/{url}"

    def _get_recommended_headers(self, mirror, url_type):
        return {}


def _patch_domain_download(monkeypatch, payload=b"", *, error=None, record=None):
    """把领域层 download 换成假实现，只观察适配器传了什么请求。"""
    def fake_download(request: DownloadRequest):
        if record is not None:
            record["request"] = request
        if error is not None:
            raise error
        Path(request.destination).write_bytes(payload)
        return DownloadResult(
            path=request.destination,
            size=len(payload),
            digest=hashlib.sha256(payload).hexdigest() if payload else "",
        )

    monkeypatch.setattr(ud_module, "download_file", fake_download)


# ------------------------------------------------------------- 候选源


def test_candidates_prefer_mirrors_then_direct(tmp_path, monkeypatch):
    downloader = _make_downloader(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "backend.src.utils.github_mirror.github_mirror_manager", _FakeMirrorManager(True)
    )
    url = "https://github.com/o/r/releases/download/v1/a.zip"

    candidates = downloader._build_candidates(url, None, None, None, None)

    assert candidates[0].url.startswith("https://ghproxy.net/")
    assert candidates[1].url.startswith("https://fastgit.cc/")
    assert candidates[-1].url == url, "直连必须兜底"
    assert candidates[-1].label == "GitHub 直连"


def test_build_candidates_without_mirror_only_direct(tmp_path, monkeypatch):
    downloader = _make_downloader(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "backend.src.utils.github_mirror.github_mirror_manager", _FakeMirrorManager(False)
    )
    url = "https://github.com/o/r/releases/download/v1/a.zip"

    candidates = downloader._build_candidates(url, None, None, None, None)

    assert [item.url for item in candidates] == [url]


def test_private_repo_uses_api_asset(tmp_path, monkeypatch):
    """私有仓库走 GitHub API 资产端点，并标记需要凭据。"""
    downloader = _make_downloader(tmp_path, monkeypatch)

    candidates = downloader._build_candidates(
        "https://github.com/o/r/releases/download/v1/a.zip",
        "tok", asset_id=42, repo_owner="o", repo_name="r",
    )

    assert len(candidates) == 1
    assert candidates[0].url == "https://api.github.com/repos/o/r/releases/assets/42"
    assert candidates[0].requires_auth is True, "私有资产必须标记需要凭据"


def test_request_carries_update_specific_policy(tmp_path, monkeypatch):
    """更新包的差异必须落在请求字段上：分片数、官方域白名单、版本指纹。"""
    downloader = _make_downloader(tmp_path, monkeypatch)
    record = {}
    _patch_domain_download(monkeypatch, payload=b"payload", record=record)

    downloader.download(
        "https://github.com/o/r/releases/download/v1/Comfyui-Box.zip",
        file_size=7, file_hash="", version="v1.0.29",
    )

    request = record["request"]
    assert request.connections == downloader.SEGMENT_CONNECTIONS
    assert "api.github.com" in request.allowed_hosts
    assert request.fingerprint == {"version": "v1.0.29"}
    assert request.expected_size == 7
    assert request.part_suffix == ".downloading"
    assert request.meta_suffix == ".meta"


# ------------------------------------------------------------- 返回契约


def test_download_returns_expected_shape(tmp_path, monkeypatch):
    """`UpdateController` 依赖的字段一个都不能少。"""
    downloader = _make_downloader(tmp_path, monkeypatch)
    payload = b"M" * 100
    _patch_domain_download(monkeypatch, payload=payload)

    result = downloader.download("https://x/Comfyui-Box-v1.zip")

    assert result["success"] is True
    assert Path(result["zip_path"]).read_bytes() == payload
    assert result["from_local"] is False
    assert result["resumed"] is False
    assert downloader.downloaded_path == result["zip_path"]


def test_download_reports_from_local(tmp_path, monkeypatch):
    downloader = _make_downloader(tmp_path, monkeypatch)
    _patch_domain_download(monkeypatch, payload=b"cached")
    record = {}

    def fake_download(request):
        record["request"] = request
        return DownloadResult(path=request.destination, size=6, from_existing=True)

    monkeypatch.setattr(ud_module, "download_file", fake_download)

    result = downloader.download("https://x/Comfyui-Box-v1.zip")

    assert result["from_local"] is True


def test_download_rejects_concurrent_task(tmp_path, monkeypatch):
    downloader = _make_downloader(tmp_path, monkeypatch)
    downloader._is_downloading = True

    result = downloader.download("https://x/a.zip")

    assert result["success"] is False
    assert "已有下载任务" in result["error"]


def test_download_translates_domain_error_to_human_message(tmp_path, monkeypatch):
    """领域异常要翻译成人话回传前端，不能把 HTTP 状态码甩给用户。"""
    from backend.src.core.download import RateLimited

    downloader = _make_downloader(tmp_path, monkeypatch)
    _patch_domain_download(monkeypatch, error=RateLimited("429"))

    result = downloader.download("https://x/a.zip")

    assert result["success"] is False
    assert "限流" in result["error"]
    assert "429" not in result["error"]


def test_download_reports_cancel(tmp_path, monkeypatch):
    from backend.src.core.download import DownloadCancelled

    downloader = _make_downloader(tmp_path, monkeypatch)
    _patch_domain_download(monkeypatch, error=DownloadCancelled("取消"))

    result = downloader.download("https://x/a.zip")

    assert result["success"] is False
    assert result["error"] == "下载已取消"


def test_download_fallback_filename_for_non_zip(tmp_path, monkeypatch):
    downloader = _make_downloader(tmp_path, monkeypatch)
    record = {}
    _patch_domain_download(monkeypatch, payload=b"x", record=record)

    downloader.download("https://x/download")

    assert record["request"].destination.endswith(".zip")


# ------------------------------------------------------------- 半成品信息


def test_partial_info_uses_recorded_progress(tmp_path, monkeypatch):
    """分片预分配整文件后，续传界面不能显示 100%。"""
    downloader = _make_downloader(tmp_path, monkeypatch)
    filename = "a.zip"
    (tmp_path / "a.zip.downloading").write_bytes(b"\x00" * 1000)
    metadata_mod.save_metadata(str(tmp_path / "a.zip.meta"), {
        "expected_size": 1000,
        "expected_digest": "h",
        "downloaded_size": 300,
        "version": "v1",
    })

    info = downloader.get_partial_download_info(filename, "v1", "h")

    assert info["has_partial"] is True
    assert info["downloaded_size"] == 300
    assert info["percentage"] == 30
    assert info["version_match"] is True
    assert info["hash_match"] is True


def test_partial_info_flags_version_mismatch(tmp_path, monkeypatch):
    """版本对不上时必须标记为不可续传，界面要提示重新下载。"""
    downloader = _make_downloader(tmp_path, monkeypatch)
    (tmp_path / "a.zip.downloading").write_bytes(b"\x00" * 1000)
    metadata_mod.save_metadata(str(tmp_path / "a.zip.meta"), {
        "expected_size": 1000, "downloaded_size": 300, "version": "v1",
    })

    info = downloader.get_partial_download_info("a.zip", "v2", "h")

    assert info["has_partial"] is True
    assert info["version_match"] is False


def test_partial_info_empty_when_no_part(tmp_path, monkeypatch):
    downloader = _make_downloader(tmp_path, monkeypatch)

    info = downloader.get_partial_download_info("nope.zip", "v1", "h")

    assert info["has_partial"] is False


# ------------------------------------------------------------- 本地文件与校验


def test_check_local_file_matches_hash(tmp_path, monkeypatch):
    downloader = _make_downloader(tmp_path, monkeypatch)
    payload = b"local-package"
    (tmp_path / "a.zip").write_bytes(payload)

    result = downloader.check_local_file(hashlib.sha256(payload).hexdigest(), "a.zip")

    assert result["exists"] is True
    assert result["hash_match"] is True
    assert result["file_size"] == len(payload)


def test_check_local_file_detects_mismatch(tmp_path, monkeypatch):
    downloader = _make_downloader(tmp_path, monkeypatch)
    (tmp_path / "a.zip").write_bytes(b"local-package")

    result = downloader.check_local_file("0" * 64, "a.zip")

    assert result["exists"] is True
    assert result["hash_match"] is False


def test_check_local_file_missing(tmp_path, monkeypatch):
    downloader = _make_downloader(tmp_path, monkeypatch)

    result = downloader.check_local_file("x", "nope.zip")

    assert result["exists"] is False


def test_verify_download_checks_size(tmp_path, monkeypatch):
    downloader = _make_downloader(tmp_path, monkeypatch)
    path = tmp_path / "a.zip"
    path.write_bytes(b"x" * 100)

    assert downloader.verify_download(str(path), 100) is True
    assert downloader.verify_download(str(path), 200) is False
    assert downloader.verify_download(str(tmp_path / "missing.zip"), 0) is False


# ------------------------------------------------------------- 取消与清理


def test_cancel_flag_reaches_request(tmp_path, monkeypatch):
    """取消标记必须接到领域层，否则界面点取消没反应。"""
    downloader = _make_downloader(tmp_path, monkeypatch)
    record = {}
    _patch_domain_download(monkeypatch, payload=b"x", record=record)

    downloader.download("https://x/a.zip")

    assert record["request"].should_cancel() is False
    downloader.cancel_download()
    assert record["request"].should_cancel() is True


def test_cleanup_old_cache_removes_stale_files(tmp_path, monkeypatch):
    downloader = _make_downloader(tmp_path, monkeypatch)
    (tmp_path / "old-v1.zip").write_bytes(b"old")
    (tmp_path / "old-v1.zip.downloading").write_bytes(b"partial")
    (tmp_path / "old-v1.zip.meta").write_text("{}", encoding="utf-8")
    (tmp_path / "new-v2.zip").write_bytes(b"new")

    downloader.cleanup_old_cache("v2")

    assert not (tmp_path / "old-v1.zip").exists()
    assert not (tmp_path / "old-v1.zip.downloading").exists()
    assert not (tmp_path / "old-v1.zip.meta").exists()
    assert (tmp_path / "new-v2.zip").exists(), "当前版本必须保留"


def test_cleanup_removes_downloaded_file(tmp_path, monkeypatch):
    downloader = _make_downloader(tmp_path, monkeypatch)
    _patch_domain_download(monkeypatch, payload=b"x")

    result = downloader.download("https://x/a.zip")
    downloader.cleanup()

    assert not Path(result["zip_path"]).exists()
    assert downloader.downloaded_path is None
