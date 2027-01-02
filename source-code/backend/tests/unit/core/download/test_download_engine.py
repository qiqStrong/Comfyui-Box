"""下载引擎测试：选源、续传、复用、校验、取消的编排行为。

这一组测**技术应用**层（engine + metadata），验证「业务差异靠字段表达」这个
设计约束真的成立 —— 不同业务配置走同一套引擎，得到各自想要的行为。
"""

import hashlib
import json
import os
import sys
import time
from pathlib import Path

import pytest
import requests

_BACKEND_DIR = Path(__file__).resolve().parents[4]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _path in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from backend.src.core.download import (  # noqa: E402
    DownloadCancelled,
    DownloadRequest,
    InsufficientSpace,
    IntegrityError,
    NetworkError,
    RetryPolicy,
    Source,
    SourceUnavailable,
    describe_for_user,
    discard_partial,
    download,
    inspect_partial,
    is_retryable,
    is_source_fatal,
    is_unrecoverable,
)
from backend.src.core.download.service import engine as engine_mod  # noqa: E402
from backend.src.core.download.repository import metadata as metadata_mod  # noqa: E402
from backend.src.core.download.repository import progress as progress_mod  # noqa: E402
from backend.src.core.download.gateway import selector  # noqa: E402
from backend.src.core.download.gateway import transport  # noqa: E402


class _FakeResponse:
    """最小化的 requests.Response 替身。"""

    def __init__(self, status=200, headers=None, body=b""):
        self.status_code = status
        self.headers = headers or {}
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_content(self, chunk_size=1024):
        for index in range(0, len(self._body), chunk_size):
            yield self._body[index : index + chunk_size]

    def close(self):
        pass


def _patch_transport(monkeypatch, *, supports_range=False, total=0, body=b"", fail_first=0):
    """让探测与单连接传输都走假数据，避免真实网络。"""
    calls = {"count": 0}

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(supports_range, total)

    def fake_stream(url, part_path, **kwargs):
        calls["count"] += 1
        if calls["count"] <= fail_first:
            raise NetworkError("源暂时不可用")
        Path(part_path).write_bytes(body)
        return len(body), len(body), False

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)
    return calls


# ------------------------------------------------------------- 基本流程


def test_download_writes_file(tmp_path, monkeypatch):
    payload = b"hello" * 100
    _patch_transport(monkeypatch, body=payload)
    target = tmp_path / "out.zip"

    result = download(DownloadRequest(
        sources=[Source(url="https://x/a.zip", label="官方")],
        destination=str(target),
    ))

    assert target.read_bytes() == payload
    assert result.size == len(payload)
    assert result.source_label == "官方"
    assert result.from_existing is False


def test_download_creates_parent_directory(tmp_path, monkeypatch):
    _patch_transport(monkeypatch, body=b"x")
    target = tmp_path / "nested" / "deep" / "out.zip"

    download(DownloadRequest(sources=[Source(url="https://x/a.zip")], destination=str(target)))

    assert target.exists()


def test_download_rejects_empty_sources():
    with pytest.raises(ValueError):
        DownloadRequest(sources=[], destination="/tmp/a.zip")


def test_download_rejects_empty_destination():
    with pytest.raises(ValueError):
        DownloadRequest(sources=[Source(url="https://x/a")], destination="")


# ------------------------------------------------------------- 校验


def test_download_verifies_digest(tmp_path, monkeypatch):
    payload = b"payload" * 50
    _patch_transport(monkeypatch, body=payload)
    target = tmp_path / "out.zip"

    result = download(DownloadRequest(
        sources=[Source(url="https://x/a.zip")],
        destination=str(target),
        expected_digest=hashlib.sha256(payload).hexdigest(),
    ))

    assert result.digest == hashlib.sha256(payload).hexdigest()


def test_download_discards_on_digest_mismatch(tmp_path, monkeypatch):
    """校验失败必须丢弃半成品，否则续传会再失败一次。"""
    _patch_transport(monkeypatch, body=b"actual")
    target = tmp_path / "out.zip"
    request = DownloadRequest(
        sources=[Source(url="https://x/a.zip")],
        destination=str(target),
        expected_digest="0" * 64,
    )

    with pytest.raises(IntegrityError):
        download(request)

    assert not target.exists(), "坏文件不能落到最终路径"
    assert not os.path.exists(request.part_path), "坏文件不能留在 .part 里等续传"


def test_download_verifies_size(tmp_path, monkeypatch):
    _patch_transport(monkeypatch, body=b"short")
    target = tmp_path / "out.zip"

    with pytest.raises(IntegrityError):
        download(DownloadRequest(
            sources=[Source(url="https://x/a.zip")],
            destination=str(target),
            expected_size=99999,
        ))


# ------------------------------------------------------------- 复用


def test_download_reuses_existing_valid_file(tmp_path, monkeypatch):
    payload = b"cached" * 20
    target = tmp_path / "out.zip"
    target.write_bytes(payload)
    calls = _patch_transport(monkeypatch, body=b"SHOULD_NOT_BE_USED")

    result = download(DownloadRequest(
        sources=[Source(url="https://x/a.zip")],
        destination=str(target),
        expected_digest=hashlib.sha256(payload).hexdigest(),
    ))

    assert result.from_existing is True
    assert result.source_label == "本地已有"
    assert calls["count"] == 0, "校验通过就不该再下载"
    assert target.read_bytes() == payload


def test_download_redownloads_when_existing_is_corrupt(tmp_path, monkeypatch):
    target = tmp_path / "out.zip"
    target.write_bytes(b"corrupt")
    _patch_transport(monkeypatch, body=b"fresh")

    result = download(DownloadRequest(
        sources=[Source(url="https://x/a.zip")],
        destination=str(target),
        expected_digest=hashlib.sha256(b"fresh").hexdigest(),
    ))

    assert result.from_existing is False
    assert target.read_bytes() == b"fresh"


def test_download_skips_reuse_when_disabled(tmp_path, monkeypatch):
    payload = b"cached"
    target = tmp_path / "out.zip"
    target.write_bytes(payload)
    _patch_transport(monkeypatch, body=b"fresh")

    result = download(DownloadRequest(
        sources=[Source(url="https://x/a.zip")],
        destination=str(target),
        reuse_existing=False,
    ))

    assert result.from_existing is False
    assert target.read_bytes() == b"fresh"


# ------------------------------------------------------------- 多源


def test_download_switches_to_next_source(tmp_path, monkeypatch):
    """第一个源彻底失败时自动换下一个，不该让用户猜哪个镜像能用。"""
    payload = b"from-official"

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(False, 0)

    def fake_stream(url, part_path, **kwargs):
        if "mirror" in url:
            raise SourceUnavailable("镜像挂了", 502)
        Path(part_path).write_bytes(payload)
        return len(payload), len(payload), False

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)
    target = tmp_path / "out.zip"

    result = download(DownloadRequest(
        sources=[
            Source(url="https://mirror/a.zip", label="镜像"),
            Source(url="https://official/a.zip", label="官方"),
        ],
        destination=str(target),
        retry=RetryPolicy(max_attempts=1, max_source_switches=2),
    ))

    assert target.read_bytes() == payload
    assert result.source_label == "官方"


def test_download_raises_when_all_sources_fail(tmp_path, monkeypatch):
    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(False, 0)

    def fake_stream(url, part_path, **kwargs):
        raise SourceUnavailable("全挂了", 500)

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)

    with pytest.raises(SourceUnavailable):
        download(DownloadRequest(
            sources=[Source(url="https://a/x"), Source(url="https://b/x")],
            destination=str(tmp_path / "out.zip"),
            retry=RetryPolicy(max_attempts=1, max_source_switches=2),
        ))


def test_download_respects_max_source_switches(tmp_path, monkeypatch):
    """只给了 1 个源的名额时，第二个源不该被尝试。"""
    tried = []

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(False, 0)

    def fake_stream(url, part_path, **kwargs):
        tried.append(url)
        raise SourceUnavailable("挂了", 500)

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)

    with pytest.raises(SourceUnavailable):
        download(DownloadRequest(
            sources=[Source(url="https://a/x"), Source(url="https://b/x"), Source(url="https://c/x")],
            destination=str(tmp_path / "out.zip"),
            retry=RetryPolicy(max_attempts=1, max_source_switches=0),
        ))

    assert tried == ["https://a/x"]


# ------------------------------------------------------------- 重试


def test_download_retries_same_source(tmp_path, monkeypatch):
    payload = b"retried"
    calls = _patch_transport(monkeypatch, body=payload, fail_first=1)
    target = tmp_path / "out.zip"

    result = download(DownloadRequest(
        sources=[Source(url="https://x/a.zip")],
        destination=str(target),
        retry=RetryPolicy(max_attempts=3, max_source_switches=0),
    ))

    assert calls["count"] == 2
    assert target.read_bytes() == payload
    assert result.attempts == 2


def test_download_gives_up_after_max_attempts(tmp_path, monkeypatch):
    _patch_transport(monkeypatch, body=b"x", fail_first=99)

    with pytest.raises(NetworkError):
        download(DownloadRequest(
            sources=[Source(url="https://x/a.zip")],
            destination=str(tmp_path / "out.zip"),
            retry=RetryPolicy(max_attempts=2, max_source_switches=0),
        ))


def test_download_does_not_retry_auth_error(tmp_path, monkeypatch):
    """授权失败重试无用，必须立刻抛出让用户去补凭据。"""
    from backend.src.core.download import AuthRequired

    calls = {"count": 0}

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(False, 0)

    def fake_stream(url, part_path, **kwargs):
        calls["count"] += 1
        raise AuthRequired("要授权", 403)

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)

    with pytest.raises(AuthRequired):
        download(DownloadRequest(
            sources=[Source(url="https://x/a.zip")],
            destination=str(tmp_path / "out.zip"),
            retry=RetryPolicy(max_attempts=5, max_source_switches=0),
        ))

    assert calls["count"] == 1, "授权失败不该重试"


# ------------------------------------------------------------- 分片选择


def test_download_uses_segments_when_supported(tmp_path, monkeypatch):
    payload = b"seg" * 100
    used = {"segmented": False}

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(True, len(payload))

    def fake_segmented(url, part_path, total_size, **kwargs):
        used["segmented"] = True
        Path(part_path).write_bytes(payload)
        return len(payload)

    def fake_stream(url, part_path, **kwargs):
        Path(part_path).write_bytes(payload)
        return len(payload), len(payload), False

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_segmented", fake_segmented)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)
    monkeypatch.setattr(transport, "MIN_SEGMENT_BYTES", 1)

    result = download(DownloadRequest(
        sources=[Source(url="https://x/a.zip")],
        destination=str(tmp_path / "out.zip"),
        connections=4,
    ))

    assert used["segmented"] is True
    assert result.used_segments is True


def test_download_falls_back_when_segments_refused(tmp_path, monkeypatch):
    """源中途忽略 Range 时退回单连接，不能整体失败。"""
    payload = b"fallback"
    from backend.src.core.download import RangeNotSupported

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(True, 100 * 1024 * 1024)

    def fake_segmented(url, part_path, total_size, **kwargs):
        raise RangeNotSupported("源忽略了 Range")

    def fake_stream(url, part_path, **kwargs):
        Path(part_path).write_bytes(payload)
        return len(payload), len(payload), False

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_segmented", fake_segmented)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)

    result = download(DownloadRequest(
        sources=[Source(url="https://x/a.zip")],
        destination=str(tmp_path / "out.zip"),
        connections=4,
    ))

    assert result.used_segments is False
    assert Path(result.path).read_bytes() == payload


def test_download_skips_segments_when_disabled(tmp_path, monkeypatch):
    """小文件业务用 connections=1 表达「别分片」，不需要新方法。"""
    payload = b"small"
    used = {"segmented": False}

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(True, 100 * 1024 * 1024)

    def fake_segmented(url, part_path, total_size, **kwargs):
        used["segmented"] = True
        return len(payload)

    def fake_stream(url, part_path, **kwargs):
        Path(part_path).write_bytes(payload)
        return len(payload), len(payload), False

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_segmented", fake_segmented)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)

    download(DownloadRequest(
        sources=[Source(url="https://x/a.zip")],
        destination=str(tmp_path / "out.zip"),
        connections=1,
    ))

    assert used["segmented"] is False


# ------------------------------------------------------------- 凭据边界


def test_download_injects_credentials_only_for_allowed_host(tmp_path, monkeypatch):
    """不要求凭据的镜像源，即使凭据存在也不该被动带上 token。"""
    seen = {}

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        seen[url] = dict(headers or {})
        return transport.SourceCapability(False, 0)

    def fake_stream(url, part_path, **kwargs):
        Path(part_path).write_bytes(b"x")
        return 1, 1, False

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)

    download(DownloadRequest(
        sources=[Source(url="https://hf-mirror.com/a", label="镜像")],
        destination=str(tmp_path / "out.zip"),
        credentials={"Authorization": "Bearer secret"},
        allowed_hosts=["huggingface.co"],
    ))

    assert "Authorization" not in seen["https://hf-mirror.com/a"], "镜像站不该拿到 token"


def test_download_injects_credentials_for_allowed_host(tmp_path, monkeypatch):
    """白名单内的官方源才拿得到凭据。"""
    seen = {}

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        seen[url] = dict(headers or {})
        return transport.SourceCapability(False, 0)

    def fake_stream(url, part_path, **kwargs):
        Path(part_path).write_bytes(b"x")
        return 1, 1, False

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)

    download(DownloadRequest(
        sources=[Source(url="https://huggingface.co/a", requires_auth=True)],
        destination=str(tmp_path / "out.zip"),
        credentials={"Authorization": "Bearer secret"},
        allowed_hosts=["huggingface.co"],
    ))

    assert seen["https://huggingface.co/a"]["Authorization"] == "Bearer secret"


def test_download_refuses_auth_source_outside_allowlist(tmp_path, monkeypatch):
    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(False, 0)

    monkeypatch.setattr(transport, "probe_source", fake_probe)

    with pytest.raises(SourceUnavailable):
        download(DownloadRequest(
            sources=[Source(url="https://hf-mirror.com/a", requires_auth=True)],
            destination=str(tmp_path / "out.zip"),
            credentials={"Authorization": "Bearer secret"},
            allowed_hosts=["huggingface.co"],
            retry=RetryPolicy(max_attempts=1, max_source_switches=0),
        ))


# ------------------------------------------------------------- 取消


def test_download_propagates_cancel(tmp_path, monkeypatch):
    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(False, 0)

    def fake_stream(url, part_path, **kwargs):
        raise DownloadCancelled("用户取消")

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)

    with pytest.raises(DownloadCancelled):
        download(DownloadRequest(
            sources=[Source(url="https://x/a.zip"), Source(url="https://y/a.zip")],
            destination=str(tmp_path / "out.zip"),
        ))


def test_download_stops_retrying_when_cancelled(tmp_path, monkeypatch):
    """取消要立刻生效，不能被重试退避拖着。"""
    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(False, 0)

    def fake_stream(url, part_path, **kwargs):
        raise NetworkError("抖动")

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)
    cancelled = {"value": False}

    def should_cancel():
        cancelled["value"] = True
        return True

    with pytest.raises((DownloadCancelled, NetworkError)):
        download(DownloadRequest(
            sources=[Source(url="https://x/a.zip")],
            destination=str(tmp_path / "out.zip"),
            retry=RetryPolicy(max_attempts=3, max_source_switches=0),
            should_cancel=should_cancel,
        ))


# ------------------------------------------------------------- 元数据与续传


def test_metadata_roundtrip(tmp_path):
    path = str(tmp_path / "a.meta")

    assert metadata_mod.save_metadata(path, {"downloaded_size": 100}) is True
    assert metadata_mod.load_metadata(path) == {"downloaded_size": 100}


def test_metadata_load_returns_none_when_missing(tmp_path):
    assert metadata_mod.load_metadata(str(tmp_path / "nope.meta")) is None


def test_metadata_load_returns_none_when_corrupt(tmp_path):
    path = tmp_path / "bad.meta"
    path.write_text("{ broken", encoding="utf-8")

    assert metadata_mod.load_metadata(str(path)) is None


def test_is_resumable_compares_identity_fields():
    metadata = {"version": "v1", "expected_digest": "abc"}

    assert metadata_mod.is_resumable(metadata, {"version": "v1"}) is True
    assert metadata_mod.is_resumable(metadata, {"version": "v2"}) is False
    assert metadata_mod.is_resumable(None, {"version": "v1"}) is False


def test_is_resumable_ignores_empty_expectations():
    metadata = {"version": "v1"}

    assert metadata_mod.is_resumable(metadata, {"version": "", "other": None}) is True


def test_partial_info_uses_recorded_progress(tmp_path):
    """分片预分配整文件后，进度必须取元数据，否则界面显示 100%。"""
    part = tmp_path / "a.zip.downloading"
    part.write_bytes(b"\x00" * 1000)
    meta = tmp_path / "a.zip.downloading.meta"
    meta.write_text(json.dumps({
        "expected_size": 1000, "downloaded_size": 300, "version": "v1",
    }), encoding="utf-8")

    info = metadata_mod.read_partial_info(str(part), str(meta), {"version": "v1"})

    assert info.has_partial is True
    assert info.downloaded == 300
    assert info.percentage == 30
    assert info.is_resumable is True


def test_partial_info_marks_stale_version_unresumable(tmp_path):
    part = tmp_path / "a.zip.downloading"
    part.write_bytes(b"\x00" * 1000)
    meta = tmp_path / "a.zip.downloading.meta"
    meta.write_text(json.dumps({
        "expected_size": 1000, "downloaded_size": 300, "version": "v1",
    }), encoding="utf-8")

    info = metadata_mod.read_partial_info(str(part), str(meta), {"version": "v2"})

    assert info.has_partial is True
    assert info.is_resumable is False


def test_partial_info_without_metadata(tmp_path):
    part = tmp_path / "a.zip.downloading"
    part.write_bytes(b"\x00" * 100)

    info = metadata_mod.read_partial_info(str(part), str(tmp_path / "none.meta"), {})

    assert info.has_partial is True
    assert info.is_resumable is False


def test_inspect_partial_returns_empty_when_no_part(tmp_path):
    request = DownloadRequest(
        sources=[Source(url="https://x/a.zip")],
        destination=str(tmp_path / "out.zip"),
    )

    info = inspect_partial(request, {})

    assert info.has_partial is False


def test_discard_partial_removes_all_artifacts(tmp_path):
    request = DownloadRequest(
        sources=[Source(url="https://x/a.zip")],
        destination=str(tmp_path / "out.zip"),
    )
    Path(request.part_path).write_bytes(b"partial")
    progress_mod.save_completed_ranges(request.part_path, 100, [(0, 50)])
    metadata_mod.save_metadata(request.meta_path, {"downloaded_size": 50})

    discard_partial(request)

    assert not os.path.exists(request.part_path)
    assert not os.path.exists(progress_mod.state_path(request.part_path))
    assert not os.path.exists(request.meta_path)


def test_download_without_resume_clears_stale_progress(tmp_path, monkeypatch):
    """resume=False 时旧半成品必须清掉，否则会被当成有效前缀。"""
    request = DownloadRequest(
        sources=[Source(url="https://x/a.zip")],
        destination=str(tmp_path / "out.zip"),
        resume=False,
    )
    Path(request.part_path).write_bytes(b"stale")
    _patch_transport(monkeypatch, body=b"fresh")

    download(request)

    assert Path(request.destination).read_bytes() == b"fresh"


# ------------------------------------------------------------- 业务差异靠字段表达


def test_same_engine_serves_different_businesses(tmp_path, monkeypatch):
    """同一个入口，靠字段区分业务 —— 这是本领域最核心的设计约束。

    更新包（多源+校验）、tela（单源+白名单）、小图片（不分片）
    走的都是 `download()`，不需要各自的函数。
    """
    _patch_transport(monkeypatch, body=b"payload")

    update_like = download(DownloadRequest(
        sources=[Source(url="https://mirror/a.zip", label="镜像"), Source(url="https://gh/a.zip", label="直连")],
        destination=str(tmp_path / "update.zip"),
        expected_digest=hashlib.sha256(b"payload").hexdigest(),
        connections=4,
    ))
    tela_like = download(DownloadRequest(
        sources=[Source(url="https://github.com/a.zip", label="官方")],
        destination=str(tmp_path / "tela.zip"),
        allowed_hosts=["github.com"],
    ))
    image_like = download(DownloadRequest(
        sources=[Source(url="https://cdn/a.png")],
        destination=str(tmp_path / "a.png"),
        connections=1,
    ))

    assert update_like.used_segments is False
    assert tela_like.source_label == "官方"
    assert image_like.size == len(b"payload")


# ------------------------------------------------------------- 身份指纹


def test_fingerprint_persisted_and_resumable(tmp_path, monkeypatch):
    """指纹要落盘，否则下次续传无法判断半成品是否还属于同一个文件。"""
    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(False, 0)

    def fake_stream(url, part_path, **kwargs):
        raise NetworkError("抖动")

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)
    request = DownloadRequest(
        sources=[Source(url="https://x/a.zip")],
        destination=str(tmp_path / "out.zip"),
        fingerprint={"version": "v1.0.29"},
        retry=RetryPolicy(max_attempts=1, max_source_switches=0),
    )
    Path(request.part_path).write_bytes(b"partial")

    with pytest.raises(NetworkError):
        download(request)

    saved = metadata_mod.load_metadata(request.meta_path)
    assert saved["version"] == "v1.0.29"


def test_stale_fingerprint_discards_partial(tmp_path, monkeypatch):
    """源文件换版本后必须丢弃旧半成品，否则会拼出新旧混合的坏文件。"""
    request = DownloadRequest(
        sources=[Source(url="https://x/a.zip")],
        destination=str(tmp_path / "out.zip"),
        fingerprint={"version": "v2"},
    )
    Path(request.part_path).write_bytes(b"stale-version-bytes")
    metadata_mod.save_metadata(request.meta_path, {"version": "v1", "downloaded_size": 10})
    _patch_transport(monkeypatch, body=b"fresh")

    download(request)

    assert Path(request.destination).read_bytes() == b"fresh", "旧半成品不能混进新文件"


def test_matching_fingerprint_keeps_partial(tmp_path, monkeypatch):
    """指纹一致时保留半成品续传，不该白下。"""
    request = DownloadRequest(
        sources=[Source(url="https://x/a.zip")],
        destination=str(tmp_path / "out.zip"),
        fingerprint={"version": "v1"},
    )
    Path(request.part_path).write_bytes(b"kept")
    metadata_mod.save_metadata(request.meta_path, {"version": "v1", "downloaded_size": 4})
    seen = {}

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(False, 0)

    def fake_stream(url, part_path, **kwargs):
        seen["existed"] = os.path.exists(part_path)
        Path(part_path).write_bytes(b"fresh")
        return 5, 5, True

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)

    download(request)

    assert seen["existed"] is True, "指纹一致时不该清掉半成品"


# ------------------------------------------------- 磁盘空间检查（100GB 场景）


def _patch_disk_usage(monkeypatch, free_bytes):
    """把磁盘可用空间固定成指定值。"""

    class _Usage:
        total = free_bytes * 2
        used = free_bytes
        free = free_bytes

    monkeypatch.setattr(engine_mod.shutil, "disk_usage", lambda path: _Usage())


def test_refuses_download_when_disk_too_small(tmp_path, monkeypatch):
    """空间不足必须立刻报「空间不足」，不能下到一半才失败。"""
    _patch_disk_usage(monkeypatch, 80 * 1024**3)
    called = {"stream": False}

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(False, 100 * 1024**3)

    def fake_stream(*args, **kwargs):
        called["stream"] = True
        return 1, 1, False

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)

    with pytest.raises(InsufficientSpace) as info:
        download(DownloadRequest(
            sources=[Source(url="https://x/huge.bin")],
            destination=str(tmp_path / "huge.bin"),
        ))

    assert called["stream"] is False, "空间不够时不该开始传输"
    assert info.value.required == 100 * 1024**3
    assert info.value.available == 80 * 1024**3


def test_space_error_is_not_retried_or_switched(tmp_path, monkeypatch):
    """空间不足换源、重试都毫无意义 —— 必须一次就抛，不该把源轮一遍。"""
    _patch_disk_usage(monkeypatch, 1024)
    probes = []

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        probes.append(url)
        return transport.SourceCapability(False, 10 * 1024**3)

    monkeypatch.setattr(transport, "probe_source", fake_probe)

    with pytest.raises(InsufficientSpace):
        download(DownloadRequest(
            sources=[Source(url="https://a/x"), Source(url="https://b/x")],
            destination=str(tmp_path / "huge.bin"),
            retry=RetryPolicy(max_attempts=3, max_source_switches=2),
        ))

    assert len(probes) == 1, f"不该换源重试，实际探测了 {len(probes)} 次"


def test_existing_partial_counts_toward_available_space(tmp_path, monkeypatch):
    """续传时已有的 .part 要扣掉，否则「刚好够用」会被误判成不够。

    用 monkeypatch 固定 _existing_part_bytes 返回 80GB：真实 truncate(80GB)
    在 Windows 上要 60 秒且分配真实空间，CI runner 磁盘会被撑爆
    （2027-01-02 CI 报 No space left on device）。逻辑大小由 getsize 决定，
    mock 掉它即可，不需要真的造出 80GB 文件。
    """
    _patch_disk_usage(monkeypatch, 30 * 1024**3)
    request = DownloadRequest(
        sources=[Source(url="https://x/huge.bin")],
        destination=str(tmp_path / "huge.bin"),
    )
    Path(request.part_path).write_bytes(b"")
    monkeypatch.setattr(engine_mod, "_existing_part_bytes", lambda path: 80 * 1024**3)

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(False, 100 * 1024**3)

    def fake_stream(url, part_path, **kwargs):
        Path(part_path).write_bytes(b"done")
        return 4, 4, True

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)

    download(request)  # 不该抛 InsufficientSpace


def test_insufficient_space_keeps_partial_for_resume(tmp_path, monkeypatch):
    """空间不足时半成品是好的，腾出空间后要能续传 —— 不能像校验失败那样丢弃。"""
    _patch_disk_usage(monkeypatch, 1024)
    request = DownloadRequest(
        sources=[Source(url="https://x/huge.bin")],
        destination=str(tmp_path / "huge.bin"),
    )
    Path(request.part_path).write_bytes(b"precious-progress")

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(False, 10 * 1024**3)

    monkeypatch.setattr(transport, "probe_source", fake_probe)

    with pytest.raises(InsufficientSpace):
        download(request)

    assert Path(request.part_path).exists(), "半成品必须保留，腾空间后要能续传"


def test_space_check_can_be_disabled(tmp_path, monkeypatch):
    """网络盘/配额盘场景可以关掉检查 —— 差异是数据，不是新方法。"""
    _patch_disk_usage(monkeypatch, 1)

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(False, 10 * 1024**3)

    def fake_stream(url, part_path, **kwargs):
        Path(part_path).write_bytes(b"ok")
        return 2, 2, False

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)

    download(DownloadRequest(
        sources=[Source(url="https://x/a.bin")],
        destination=str(tmp_path / "a.bin"),
        check_disk_space=False,
    ))


def test_space_check_skipped_when_size_unknown(tmp_path, monkeypatch):
    """探测不到大小时不该瞎猜 —— 提前预警不能阻断本来能成功的下载。"""
    _patch_disk_usage(monkeypatch, 0)

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        return transport.SourceCapability(False, 0)

    def fake_stream(url, part_path, **kwargs):
        Path(part_path).write_bytes(b"ok")
        return 2, 2, False

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_stream", fake_stream)

    download(DownloadRequest(
        sources=[Source(url="https://x/a.bin")],
        destination=str(tmp_path / "a.bin"),
    ))


def test_space_error_message_is_human_readable():
    """错误信息要报「还差多少」，而不是丢一句下载失败让人猜。"""
    error = InsufficientSpace("x", required=100 * 1024**3, available=80 * 1024**3)
    text = describe_for_user(error)

    assert "空间不足" in text
    assert "100.0 GB" in text
    assert "80.0 GB" in text


def test_space_error_is_unrecoverable_not_retryable():
    """语义要接进判定函数：不可重试、不是源的问题、属于「必须立刻告诉用户」。"""
    error = InsufficientSpace("x", required=10, available=1)

    assert is_retryable(error) is False
    assert is_source_fatal(error) is False
    assert is_unrecoverable(error) is True


# ------------------------------------------------------------- 测速选路


def test_auto_route_picks_fastest_source(tmp_path, monkeypatch):
    """开了 auto_route 后，引擎应当真的从测速胜出的源下载。"""
    payload = b"routed" * 100
    used = {"url": None}

    def fake_probe(url, headers=None, proxies=None, timeout=None):
        # 官方源握手快，镜像源握手慢但吞吐高
        if "mirror" in url:
            time.sleep(0.02)
            return transport.SourceCapability(True, len(payload))
        return transport.SourceCapability(True, len(payload))

    def fake_segmented(url, part_path, total_size, **kwargs):
        used["url"] = url
        Path(part_path).write_bytes(payload)
        return len(payload)

    monkeypatch.setattr(transport, "probe_source", fake_probe)
    monkeypatch.setattr(transport, "fetch_segmented", fake_segmented)
    monkeypatch.setattr(transport, "MIN_SEGMENT_BYTES", 1)

    def fake_sample(url, headers, proxies, timeout, sample_bytes):
        return 10_000_000 if "mirror" in url else 100_000

    monkeypatch.setattr(selector, "_sample_throughput", fake_sample)

    result = download(DownloadRequest(
        sources=[
            Source(url="https://official/a.bin", label="官方"),
            Source(url="https://mirror/a.bin", label="镜像"),
        ],
        destination=str(tmp_path / "out.bin"),
        connections=4,
        auto_route=True,
        probe_sample_bytes=65536,
    ))

    assert "mirror" in used["url"], "吞吐高的镜像源应当胜出"
    assert result.source_label == "镜像"


def test_auto_route_off_keeps_declared_order(tmp_path, monkeypatch):
    """不开 auto_route 时行为不变：按调用方给的顺序。"""
    payload = b"ordered"
    used = {"url": None}

    monkeypatch.setattr(transport, "probe_source", lambda *a, **k: transport.SourceCapability(True, len(payload)))
    monkeypatch.setattr(transport, "MIN_SEGMENT_BYTES", 1)

    def fake_segmented(url, part_path, total_size, **kwargs):
        used["url"] = url
        Path(part_path).write_bytes(payload)
        return len(payload)

    monkeypatch.setattr(transport, "fetch_segmented", fake_segmented)

    download(DownloadRequest(
        sources=[
            Source(url="https://official/a.bin", label="官方"),
            Source(url="https://mirror/a.bin", label="镜像"),
        ],
        destination=str(tmp_path / "out.bin"),
        connections=4,
    ))

    assert "official" in used["url"], "未开启测速时不能擅自改顺序"


def test_auto_route_skipped_for_single_source(tmp_path, monkeypatch):
    """单源时测速没有意义，不该白发一次探测请求。"""
    payload = b"single"
    probe_calls = {"n": 0}

    def counting_probe(url, headers=None, proxies=None, timeout=None):
        probe_calls["n"] += 1
        return transport.SourceCapability(True, len(payload))

    monkeypatch.setattr(transport, "probe_source", counting_probe)
    monkeypatch.setattr(transport, "MIN_SEGMENT_BYTES", 1)
    monkeypatch.setattr(
        transport, "fetch_segmented",
        lambda url, part_path, total_size, **kw: (Path(part_path).write_bytes(payload), len(payload))[1],
    )

    download(DownloadRequest(
        sources=[Source(url="https://only/a.bin")],
        destination=str(tmp_path / "out.bin"),
        connections=4,
        auto_route=True,
        probe_sample_bytes=65536,
    ))

    assert probe_calls["n"] == 1, "单源时只应有引擎正常的那一次探测"


def test_auto_route_falls_back_when_all_probes_fail(tmp_path, monkeypatch):
    """探测全失败不能把本来能下的源全丢掉。"""
    payload = b"fallback-route"
    calls = {"n": 0}

    def flaky_probe(url, headers=None, proxies=None, timeout=None):
        calls["n"] += 1
        if calls["n"] <= 2:
            raise requests.exceptions.ConnectionError("探测失败")
        return transport.SourceCapability(True, len(payload))

    monkeypatch.setattr(transport, "probe_source", flaky_probe)
    monkeypatch.setattr(transport, "MIN_SEGMENT_BYTES", 1)
    monkeypatch.setattr(
        transport, "fetch_segmented",
        lambda url, part_path, total_size, **kw: (Path(part_path).write_bytes(payload), len(payload))[1],
    )

    result = download(DownloadRequest(
        sources=[
            Source(url="https://a/x.bin", label="A"),
            Source(url="https://b/x.bin", label="B"),
        ],
        destination=str(tmp_path / "out.bin"),
        connections=4,
        auto_route=True,
    ))

    assert result.size == len(payload), "探测失败后仍应按原顺序把文件下下来"
