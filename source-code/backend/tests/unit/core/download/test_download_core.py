"""下载领域技术核心测试：区间模型、传输、校验、源策略。

这一组只测**技术核心**（不含引擎编排），全部 monkeypatch，不发真实网络请求。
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

from backend.src.core.download import errors  # noqa: E402
from backend.src.core.download.entity import source  # noqa: E402
from backend.src.core.download.gateway import transport  # noqa: E402
from backend.src.core.download.repository import progress  # noqa: E402
from backend.src.core.download.service import verify  # noqa: E402


class _FakeResponse:
    """最小化的 requests.Response 替身：按 Range 切片返回，可注入中途断流。"""

    def __init__(self, status=206, headers=None, body=b"", cut_after=None):
        self.status_code = status
        self.headers = headers or {}
        self._body = body
        self._cut_after = cut_after

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_content(self, chunk_size=1024):
        body = self._body[: self._cut_after] if self._cut_after is not None else self._body
        for index in range(0, len(body), chunk_size):
            yield body[index : index + chunk_size]

    def close(self):
        pass


def _make_range_responder(payload: bytes, status=206, fail_times=0):
    """构造一个按 Range 头返回切片的假 requests.get。"""
    state = {"calls": 0, "ranges": []}

    def fake_get(url, headers=None, **kwargs):
        state["calls"] += 1
        spec = (headers or {}).get("Range", "")
        state["ranges"].append(spec)
        if state["calls"] <= fail_times:
            raise requests.exceptions.ConnectionError("boom")
        if status != 206 or not spec.startswith("bytes="):
            return _FakeResponse(
                status=200,
                headers={"Content-Length": str(len(payload))},
                body=payload,
            )
        start_text, end_text = spec.split("=", 1)[1].split("-")
        start = int(start_text)
        end = int(end_text) if end_text else len(payload) - 1
        end = min(end, len(payload) - 1)
        return _FakeResponse(
            status=206,
            headers={"Content-Range": f"bytes {start}-{end}/{len(payload)}"},
            body=payload[start : end + 1],
        )

    return fake_get, state


# ------------------------------------------------------------- 区间模型


def test_merge_ranges_unions_overlaps():
    assert progress.merge_ranges([(10, 20), (0, 5), (5, 8), (18, 30)]) == [(0, 8), (10, 30)]


def test_merge_ranges_handles_empty():
    assert progress.merge_ranges([]) == []


def test_missing_ranges_finds_gaps():
    assert progress.missing_ranges([(0, 8), (10, 30)], 40) == [(8, 10), (30, 40)]


def test_missing_ranges_empty_when_complete():
    assert progress.missing_ranges([(0, 100)], 100) == []


def test_split_ranges_covers_everything_once():
    chunks = progress.split_ranges([(0, 100), (150, 250)], 4)
    assert sum(end - start for start, end in chunks) == 200
    assert len(chunks) == 4
    assert chunks[0][0] == 0
    assert chunks[-1][1] == 250
    for (_, prev_end), (next_start, _) in zip(chunks, chunks[1:]):
        assert prev_end <= next_start


def test_split_ranges_returns_empty_for_nothing_to_do():
    assert progress.split_ranges([], 4) == []


def test_state_roundtrip(tmp_path):
    part = str(tmp_path / "a.zip.downloading")
    progress.save_completed_ranges(part, 1000, [(0, 300), (500, 800)])

    loaded = progress.load_completed_ranges(part, 1000)

    assert loaded == [(0, 300), (500, 800)]


def test_state_rejected_when_total_changes(tmp_path):
    """远端文件大小变了，旧进度必须整份作废，否则会拼出新旧混合的坏文件。"""
    part = str(tmp_path / "a.zip.downloading")
    progress.save_completed_ranges(part, 1000, [(0, 300)])

    assert progress.load_completed_ranges(part, 2000) == []


def test_state_rejected_when_range_out_of_bounds(tmp_path):
    part = str(tmp_path / "a.zip.downloading")
    with open(progress.state_path(part), "w", encoding="utf-8") as handle:
        json.dump({"total": 1000, "ranges": [[0, 5000]]}, handle)

    assert progress.load_completed_ranges(part, 1000) == []


def test_state_rejected_when_malformed(tmp_path):
    part = str(tmp_path / "a.zip.downloading")
    with open(progress.state_path(part), "w", encoding="utf-8") as handle:
        handle.write("{ not json")

    assert progress.load_completed_ranges(part, 1000) == []


def test_state_rejected_when_structure_wrong(tmp_path):
    part = str(tmp_path / "a.zip.downloading")
    with open(progress.state_path(part), "w", encoding="utf-8") as handle:
        json.dump({"total": 1000, "ranges": [[0]]}, handle)

    assert progress.load_completed_ranges(part, 1000) == []


def test_clear_state_removes_file(tmp_path):
    part = str(tmp_path / "a.zip.downloading")
    progress.save_completed_ranges(part, 100, [(0, 50)])
    assert progress.has_state(part) is True

    progress.clear_state(part)

    assert progress.has_state(part) is False


# ------------------------------------------------------------- 探测


def test_probe_detects_range_support(monkeypatch):
    payload = b"x" * 100
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, headers=None, **kw: _FakeResponse(
            status=206, headers={"Content-Range": f"bytes 0-0/{len(payload)}"}, body=payload[:1]
        ),
    )

    capability = transport.probe_source("https://example.com/a.zip")

    assert capability.supports_range is True
    assert capability.total_size == 100


def test_probe_reports_no_range_support_on_200(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, headers=None, **kw: _FakeResponse(
            status=200, headers={"Content-Length": "42"}, body=b"x" * 42
        ),
    )

    capability = transport.probe_source("https://example.com/a.zip")

    assert capability.supports_range is False
    assert capability.total_size == 42


def test_probe_swallows_network_failure(monkeypatch):
    """探测只是优化，失败不该阻断下载。"""
    def boom(url, headers=None, **kw):
        raise requests.exceptions.ConnectionError("down")

    monkeypatch.setattr(requests, "get", boom)

    capability = transport.probe_source("https://example.com/a.zip")

    assert capability.supports_range is False
    assert capability.total_size == 0


def test_should_use_segments_respects_thresholds():
    small = transport.SourceCapability(True, 1024)
    large = transport.SourceCapability(True, 100 * 1024 * 1024)
    no_range = transport.SourceCapability(False, 100 * 1024 * 1024)

    assert transport.should_use_segments(small, 4) is False, "小文件不值得分片"
    assert transport.should_use_segments(large, 4) is True
    assert transport.should_use_segments(large, 1) is False, "单连接时不分片"
    assert transport.should_use_segments(no_range, 4) is False


# ------------------------------------------------------------- 分片传输


def test_segmented_writes_full_file(tmp_path, monkeypatch):
    payload = bytes(range(256)) * 400
    fake_get, state = _make_range_responder(payload)
    monkeypatch.setattr(requests, "get", fake_get)
    part = str(tmp_path / "a.zip.downloading")

    total = transport.fetch_segmented(
        "https://example.com/a.zip", part, len(payload), connections=4, chunk_size=4096
    )

    assert total == len(payload)
    assert Path(part).read_bytes() == payload
    assert len(state["ranges"]) == 4
    assert not os.path.exists(progress.state_path(part)), "完成后应清掉区间状态"


def test_segmented_resumes_from_state(tmp_path, monkeypatch):
    payload = b"A" * 1000 + b"B" * 1000 + b"C" * 1000 + b"D" * 1000
    part = str(tmp_path / "a.zip.downloading")
    with open(part, "wb") as handle:
        handle.truncate(len(payload))
    with open(part, "r+b") as handle:
        handle.write(payload[:2000])
    progress.save_completed_ranges(part, len(payload), [(0, 2000)])

    fake_get, state = _make_range_responder(payload)
    monkeypatch.setattr(requests, "get", fake_get)

    total = transport.fetch_segmented(
        "https://example.com/a.zip", part, len(payload), connections=2, chunk_size=512
    )

    assert total == len(payload)
    assert Path(part).read_bytes() == payload
    assert all(not item.startswith("bytes=0-") for item in state["ranges"]), "已完成区间不应重下"


def test_segmented_raises_when_range_ignored(tmp_path, monkeypatch):
    payload = b"Z" * 4096
    part = str(tmp_path / "a.zip.downloading")
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, headers=None, **kw: _FakeResponse(
            status=200, headers={"Content-Length": str(len(payload))}, body=payload
        ),
    )

    with pytest.raises(errors.RangeNotSupported):
        transport.fetch_segmented("https://example.com/a.zip", part, len(payload), connections=2)


def test_segmented_retries_transient_failure(tmp_path, monkeypatch):
    payload = b"Q" * 8192
    fake_get, state = _make_range_responder(payload, fail_times=1)
    monkeypatch.setattr(requests, "get", fake_get)
    part = str(tmp_path / "a.zip.downloading")

    total = transport.fetch_segmented(
        "https://example.com/a.zip", part, len(payload), connections=2, chunk_size=1024
    )

    assert total == len(payload)
    assert Path(part).read_bytes() == payload
    assert state["calls"] >= 3, "失败的那一段必须重试"


def test_segmented_honours_cancel(tmp_path, monkeypatch):
    payload = b"W" * 8192
    fake_get, _ = _make_range_responder(payload)
    monkeypatch.setattr(requests, "get", fake_get)
    part = str(tmp_path / "a.zip.downloading")

    with pytest.raises(errors.DownloadCancelled):
        transport.fetch_segmented(
            "https://example.com/a.zip", part, len(payload),
            connections=2, chunk_size=512, should_cancel=lambda: True,
        )


def test_segmented_rejects_unknown_size(tmp_path):
    with pytest.raises(errors.RangeNotSupported):
        transport.fetch_segmented("https://x/a.zip", str(tmp_path / "a"), 0)


def test_segmented_raises_incomplete_with_progress(tmp_path, monkeypatch):
    """连接反复失败时抛 IncompleteDownload，并带上已落盘字节供续传。"""
    payload = b"E" * 8192

    def always_fail(url, headers=None, **kw):
        raise requests.exceptions.ConnectionError("down")

    monkeypatch.setattr(requests, "get", always_fail)
    part = str(tmp_path / "a.zip.downloading")

    with pytest.raises(errors.IncompleteDownload) as excinfo:
        transport.fetch_segmented(
            "https://x/a.zip", part, len(payload), connections=2, max_retries=0
        )

    assert excinfo.value.total == len(payload)


def test_segmented_surfaces_rate_limit(tmp_path, monkeypatch):
    payload = b"R" * 8192
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, headers=None, **kw: _FakeResponse(status=429, headers={"Retry-After": "2"}),
    )
    part = str(tmp_path / "a.zip.downloading")

    with pytest.raises(errors.IncompleteDownload):
        transport.fetch_segmented(
            "https://x/a.zip", part, len(payload), connections=1, max_retries=0
        )


# ------------------------------------------------------------- 单连接传输


def test_stream_downloads_whole_file(tmp_path, monkeypatch):
    payload = b"S" * 5000
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, headers=None, **kw: _FakeResponse(
            status=200, headers={"Content-Length": str(len(payload))}, body=payload
        ),
    )
    part = str(tmp_path / "a.zip.downloading")

    downloaded, total, resumed = transport.fetch_stream("https://x/a.zip", part)

    assert downloaded == len(payload)
    assert total == len(payload)
    assert resumed is False
    assert Path(part).read_bytes() == payload


def test_stream_resumes_with_range(tmp_path, monkeypatch):
    payload = b"T" * 4000
    part = tmp_path / "a.zip.downloading"
    part.write_bytes(payload[:2000])
    seen = {}

    def fake_get(url, headers=None, **kw):
        seen["range"] = (headers or {}).get("Range")
        return _FakeResponse(
            status=206,
            headers={"Content-Range": f"bytes 2000-3999/{len(payload)}", "Content-Length": "2000"},
            body=payload[2000:],
        )

    monkeypatch.setattr(requests, "get", fake_get)

    downloaded, total, resumed = transport.fetch_stream("https://x/a.zip", str(part))

    assert seen["range"] == "bytes=2000-"
    assert downloaded == len(payload)
    assert resumed is True
    assert part.read_bytes() == payload


def test_stream_discards_preallocated_segmented_file(tmp_path, monkeypatch):
    """带空洞的预分配文件不能当连续前缀续传，否则会拿 416 当成下完。"""
    payload = b"N" * 4000
    part = tmp_path / "a.zip.downloading"
    part.write_bytes(b"\x00" * len(payload))
    progress.save_completed_ranges(str(part), len(payload), [(0, 1000)])
    seen_ranges = []

    def fake_get(url, headers=None, **kw):
        seen_ranges.append((headers or {}).get("Range"))
        return _FakeResponse(
            status=200, headers={"Content-Length": str(len(payload))}, body=payload
        )

    monkeypatch.setattr(requests, "get", fake_get)

    downloaded, _, _ = transport.fetch_stream("https://x/a.zip", str(part))

    assert seen_ranges and seen_ranges[0] is None, "带空洞的文件必须不带 Range 从头下"
    assert downloaded == len(payload)
    assert part.read_bytes() == payload


def test_stream_treats_416_as_complete(tmp_path, monkeypatch):
    payload = b"U" * 3000
    part = tmp_path / "a.zip.downloading"
    part.write_bytes(payload)
    monkeypatch.setattr(
        requests, "get", lambda url, headers=None, **kw: _FakeResponse(status=416)
    )

    downloaded, total, resumed = transport.fetch_stream(
        "https://x/a.zip", str(part), total_hint=len(payload)
    )

    assert downloaded == len(payload)
    assert resumed is True


def test_stream_raises_on_http_error(tmp_path, monkeypatch):
    monkeypatch.setattr(
        requests, "get", lambda url, headers=None, **kw: _FakeResponse(status=404)
    )

    with pytest.raises(errors.SourceUnavailable):
        transport.fetch_stream("https://x/a.zip", str(tmp_path / "a.zip.downloading"))


def test_stream_raises_network_error(tmp_path, monkeypatch):
    def boom(url, headers=None, **kw):
        raise requests.exceptions.ConnectionError("down")

    monkeypatch.setattr(requests, "get", boom)

    with pytest.raises(errors.NetworkError):
        transport.fetch_stream("https://x/a.zip", str(tmp_path / "a.zip.downloading"))


def test_stream_honours_cancel(tmp_path, monkeypatch):
    payload = b"V" * 8192
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, headers=None, **kw: _FakeResponse(
            status=200, headers={"Content-Length": str(len(payload))}, body=payload
        ),
    )

    with pytest.raises(errors.DownloadCancelled):
        transport.fetch_stream(
            "https://x/a.zip", str(tmp_path / "a.zip.downloading"),
            should_cancel=lambda: True,
        )


def test_stream_raises_incomplete_when_short(tmp_path, monkeypatch):
    payload = b"P" * 3000
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, headers=None, **kw: _FakeResponse(
            status=200, headers={"Content-Length": "5000"}, body=payload
        ),
    )

    with pytest.raises(errors.IncompleteDownload):
        transport.fetch_stream("https://x/a.zip", str(tmp_path / "a.zip.downloading"))


# ------------------------------------------------------------- 校验


def test_sha256_matches_hashlib(tmp_path):
    payload = b"hello world" * 1000
    path = tmp_path / "f.bin"
    path.write_bytes(payload)

    assert verify.calculate_sha256(str(path)) == hashlib.sha256(payload).hexdigest()


def test_md5_matches_hashlib(tmp_path):
    payload = b"hello world" * 1000
    path = tmp_path / "f.bin"
    path.write_bytes(payload)

    assert verify.calculate_md5(str(path)) == hashlib.md5(payload).hexdigest()


def test_verify_size_passes_and_fails(tmp_path):
    path = tmp_path / "f.bin"
    path.write_bytes(b"x" * 100)

    verify.verify_size(str(path), 100)
    with pytest.raises(errors.IntegrityError):
        verify.verify_size(str(path), 200)


def test_verify_size_skips_when_unknown(tmp_path):
    path = tmp_path / "f.bin"
    path.write_bytes(b"x" * 100)

    verify.verify_size(str(path), 0)


def test_verify_file_returns_digest(tmp_path):
    payload = b"abc" * 100
    path = tmp_path / "f.bin"
    path.write_bytes(payload)
    expected = hashlib.sha256(payload).hexdigest()

    digest = verify.verify_file(str(path), len(payload), expected)

    assert digest == expected


def test_verify_file_raises_on_digest_mismatch(tmp_path):
    path = tmp_path / "f.bin"
    path.write_bytes(b"abc" * 100)

    with pytest.raises(errors.IntegrityError):
        verify.verify_file(str(path), 0, "0" * 64)


def test_verify_file_skips_digest_when_not_required(tmp_path):
    path = tmp_path / "f.bin"
    path.write_bytes(b"abc")

    assert verify.verify_file(str(path), 3, "") is None


# ------------------------------------------------------------- 源策略


def test_source_injects_credentials_only_when_required():
    public = source.Source(url="https://mirror.com/a.zip")
    private = source.Source(url="https://huggingface.co/a.zip", requires_auth=True)
    creds = {"Authorization": "Bearer t"}

    assert public.with_credentials(creds) == {}
    assert private.with_credentials(creds) == {"Authorization": "Bearer t"}


def test_credential_scope_allows_only_listed_https_hosts():
    scope = source.CredentialScope(["huggingface.co", "modelscope.cn"])
    creds = {"Authorization": "Bearer t"}

    assert scope.is_allowed("https://huggingface.co/a") is True
    assert scope.is_allowed("https://hf-mirror.com/a") is False, "镜像站不该拿到 token"
    assert scope.is_allowed("http://huggingface.co/a") is False, "非 https 不带凭据"
    assert scope.filter_for("https://hf-mirror.com/a", creds) is None


def test_credential_scope_ignores_empty_hosts():
    scope = source.CredentialScope([])

    assert scope.is_allowed("https://huggingface.co/a") is False


def test_order_sources_dedupes_and_keeps_order():
    first = source.Source(url="https://a/x", label="A")
    duplicate = source.Source(url="https://a/x", label="A2")
    second = source.Source(url="https://b/x", label="B")

    ordered = source.order_sources([first, duplicate, second])

    assert [item.label for item in ordered] == ["A", "B"]


def test_order_sources_can_prefer():
    mirror = source.Source(url="https://mirror/x", label="镜像")
    official = source.Source(url="https://official/x", label="官方")

    ordered = source.order_sources([official, mirror], prefer=lambda item: "镜像" in item.label)

    assert [item.label for item in ordered] == ["镜像", "官方"]


def test_order_sources_drops_empty_urls():
    ordered = source.order_sources([source.Source(url=""), source.Source(url="https://a/x")])

    assert len(ordered) == 1


# ------------------------------------------------------------- 异常语义


def test_retryable_classification():
    assert errors.is_retryable(errors.NetworkError("x")) is True
    assert errors.is_retryable(errors.RateLimited("x")) is True
    assert errors.is_retryable(errors.IncompleteDownload("x")) is True
    assert errors.is_retryable(errors.AuthRequired("x")) is False
    assert errors.is_retryable(errors.IntegrityError("x")) is False


def test_source_fatal_classification():
    assert errors.is_source_fatal(errors.SourceUnavailable("x")) is True
    assert errors.is_source_fatal(errors.AuthRequired("x")) is True
    assert errors.is_source_fatal(errors.NetworkError("x")) is False


def test_describe_for_user_is_human_readable():
    assert "限流" in errors.describe_for_user(errors.RateLimited("x"))
    assert "授权" in errors.describe_for_user(errors.AuthRequired("x"))
    assert "校验失败" in errors.describe_for_user(errors.IntegrityError("x"))
    assert "取消" in errors.describe_for_user(errors.DownloadCancelled("x"))


def test_retry_delay_respects_retry_after():
    assert errors.retry_delay(errors.RateLimited("x", retry_after=7.0), 1) == 7.0
    assert errors.retry_delay(errors.NetworkError("x"), 1) == 1.0
    assert errors.retry_delay(errors.NetworkError("x"), 99) == 5.0, "退避要有上限"


# --------------------------------------------- 分片重试预算（100GB 场景）


def test_retry_budget_grows_with_segment_size():
    """分片越大重试机会越多 —— 写死 2 次对 25GB 的分片等于「抖两次就放弃」。"""
    one_mb = 1024 * 1024
    gb = 1024**3

    assert transport.segment_retry_budget(one_mb) == 2, "小分片沿用默认值"
    assert transport.segment_retry_budget(25 * gb) > 2, "25GB 分片必须比默认多"
    assert transport.segment_retry_budget(100 * gb) > transport.segment_retry_budget(25 * gb)


def test_retry_budget_is_capped():
    """必须有上限：否则一个已经挂掉的源会被无限重试，用户只能干等。"""
    huge = 100 * 1024**4
    budget = transport.segment_retry_budget(huge)

    assert budget == transport.MAX_SEGMENT_RETRIES
    assert budget <= 12, "上限要足够小，避免把「源挂了」伪装成「还在努力」"


def test_retry_budget_respects_explicit_base():
    """业务显式给了重试次数时，以它为基数叠加，而不是被忽略。"""
    gb = 1024**3

    assert transport.segment_retry_budget(8 * gb, base=1) == 3
    assert transport.segment_retry_budget(1024, base=5) == 5, "小分片不该额外加次数"


def test_retry_budget_never_negative_for_garbage_input():
    """区间状态可能来自损坏的文件，负数不能让预算变成负值。"""
    assert transport.segment_retry_budget(-1) >= 2


def test_large_segment_actually_retries_more_than_default(tmp_path, monkeypatch):
    """端到端确认预算真的生效：小分片放弃，大分片坚持到成功。

    只测预算函数不够 —— 如果 `_worker` 没读它，函数再正确也没用。
    """
    part = tmp_path / "big.part"
    total = 16 * 1024**3  # 16GB：预算应为 2 + 4 = 6 次
    attempts = {"count": 0}

    class _AlwaysDropResponse:
        """每次连接都立刻断流，模拟一个持续抖动的网络。"""

        status_code = 206
        headers = {"Content-Range": f"bytes 0-{total - 1}/{total}"}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def iter_content(self, chunk_size=1024):
            attempts["count"] += 1
            return iter(())

        def close(self):
            pass

    monkeypatch.setattr(transport.requests, "get", lambda *a, **k: _AlwaysDropResponse())
    monkeypatch.setattr(transport, "_backoff", lambda *a, **k: None, raising=False)
    monkeypatch.setattr(transport._SegmentSession, "_backoff", lambda self, n: None)

    with pytest.raises(Exception):
        transport.fetch_segmented(
            "https://x/big.bin", str(part), total,
            connections=1, max_retries=2,
        )

    # 预算 6 次（2 基数 + 16GB/4GB），所以应尝试 1 + 6 = 7 次左右，明显多于写死的 3 次
    assert attempts["count"] > 3, f"大文件分片应重试更多次，实际只试了 {attempts['count']} 次"


# ------------------------------------------------------------- 进度落盘（30GB 断电不丢）


class _ProcessKilled(BaseException):
    """模拟进程被强杀：刻意继承 BaseException 而非 Exception。

    继承 Exception 的话会被 worker 或收尾里的 ``except Exception`` 兜住，
    测出来的就不是「进程消失」而是「正常收尾」—— 那证明不了周期落盘有效。
    """


def test_segmented_persists_progress_before_all_workers_finish(tmp_path, monkeypatch):
    """分片还在跑时状态文件就必须已经写好。

    这是 30GB 场景最要命的一条：进度只在全部 worker 结束后才落盘的话，
    下到 29GB 时断电或强杀，状态文件不存在，下次启动会把预分配文件
    当成「没有可信进度」直接 truncate 重下 —— 几小时白费。

    观察点放在取消回调里：那时 worker 正在循环中、下载尚未结束，
    状态文件里能读到区间就证明落盘不是「结束后补写」。
    """
    payload = b"P" * 400_000
    part = str(tmp_path / "big.bin.downloading")
    observed = {"mid_run": None, "checks": 0}

    # 真实阈值是 64MB（30GB 场景下每个分片会触发上百次），
    # 这里调到 8KB 才能在小载荷上观察到「进行中就落盘」。
    monkeypatch.setattr(transport, "SYNC_BYTES_PER_FLUSH", 8192)

    base_get, _ = _make_range_responder(payload)

    def slow_get(url, headers=None, **kwargs):
        response = base_get(url, headers=headers, **kwargs)
        # 每个 chunk 之间真实耗时，让后台落盘线程有机会跑起来。
        # 否则内存假响应瞬间跑完，测不出「进行中是否落盘」。
        original_iter = response.iter_content

        def slow_iter(chunk_size=1024):
            for chunk in original_iter(chunk_size=chunk_size):
                time.sleep(0.002)
                yield chunk

        response.iter_content = slow_iter
        return response

    monkeypatch.setattr(requests, "get", slow_get)

    def watch_mid_run() -> bool:
        observed["checks"] += 1
        if observed["checks"] > 30 and observed["mid_run"] is None:
            # 持续轮询而不是只读一次：后台落盘线程在机器繁忙时可能被饿死，
            # 只读一次会把「实现没问题」误判成失败（跑全量单测时出现过）。
            found = progress.load_completed_ranges(part, len(payload))
            if found:
                observed["mid_run"] = found
        return False

    transport.fetch_segmented(
        "https://example.com/big.bin", part, len(payload),
        connections=2, chunk_size=1024, persist_interval=0.01,
        should_cancel=watch_mid_run,
    )

    assert observed["checks"] > 30, "取消回调应当被多次调用（下载确实在跑）"
    assert observed["mid_run"], "分片进行中就应当已经有落盘的区间状态"
    assert sum(end - start for start, end in observed["mid_run"]) > 0


def test_persisted_progress_survives_simulated_crash(tmp_path, monkeypatch):
    """模拟进程被强杀（断电 / 任务管理器结束）：不经过任何收尾逻辑。

    取消会走 `_settle_segments` 正常落盘，所以「取消后能续传」证明不了什么。
    真正的风险是进程直接消失 —— 磁盘上必须已经躺着周期落盘写下的状态文件。
    这里把收尾整个替换成「进程消失」，只留下后台落盘线程写的东西。
    """
    payload = b"K" * 120_000
    part = str(tmp_path / "big.bin.downloading")

    base_get, _ = _make_range_responder(payload)

    def die_midway(url, headers=None, **kwargs):
        response = base_get(url, headers=headers, **kwargs)
        original_iter = response.iter_content

        def dying_iter(chunk_size=1024):
            for index, chunk in enumerate(original_iter(chunk_size=chunk_size)):
                if index >= 10:
                    # 传输中途进程直接消失：worker 的 except 只捕 Exception，
                    # 继承 BaseException 的 _ProcessKilled 会真的逃出去。
                    raise _ProcessKilled("传输中途进程被强杀")
                time.sleep(0.002)
                yield chunk

        response.iter_content = dying_iter
        return response

    monkeypatch.setattr(requests, "get", die_midway)
    monkeypatch.setattr(transport, "SYNC_BYTES_PER_FLUSH", 4096)

    def process_died(*args, **kwargs):
        raise _ProcessKilled("模拟进程被强杀：收尾逻辑一行都没执行")

    monkeypatch.setattr(transport, "_settle_segments", process_died)

    with pytest.raises(_ProcessKilled):
        transport.fetch_segmented(
            "https://example.com/big.bin", part, len(payload),
            connections=2, chunk_size=2048, persist_interval=0.01,
        )

    saved = progress.load_completed_ranges(part, len(payload))
    assert saved, "进程被杀时磁盘上必须已经有周期落盘写下的进度"
    first_done = sum(end - start for start, end in saved)
    assert 0 < first_done < len(payload), f"应当只下了一部分，实际 {first_done}"


def test_killed_download_resumes_without_redownloading(tmp_path, monkeypatch):
    """端到端验证 30GB 场景的核心承诺：进程被杀后，续传不重下已完成部分。

    对照「只在全部 worker 结束后才落盘」的旧行为：那时磁盘上根本没有状态文件，
    `_prepare_part_file` 会把预分配文件 truncate 后从零重下。
    这里断言续传请求的起点都落在未完成区间内，且请求总量明显小于整文件。
    """
    payload = bytes(range(256)) * 800  # 204800 字节
    part = str(tmp_path / "huge.bin.downloading")

    base_get, _ = _make_range_responder(payload)

    def die_midway(url, headers=None, **kwargs):
        response = base_get(url, headers=headers, **kwargs)
        original_iter = response.iter_content

        def dying_iter(chunk_size=1024):
            for index, chunk in enumerate(original_iter(chunk_size=chunk_size)):
                if index >= 20:
                    raise _ProcessKilled("传输中途进程被强杀")
                time.sleep(0.002)
                yield chunk

        response.iter_content = dying_iter
        return response

    monkeypatch.setattr(transport, "SYNC_BYTES_PER_FLUSH", 8192)
    monkeypatch.setattr(requests, "get", die_midway)

    def process_died(*args, **kwargs):
        raise _ProcessKilled("模拟进程被强杀")

    monkeypatch.setattr(transport, "_settle_segments", process_died)

    with pytest.raises(_ProcessKilled):
        transport.fetch_segmented(
            "https://example.com/huge.bin", part, len(payload),
            connections=2, chunk_size=1024, persist_interval=0.01,
        )

    saved = progress.load_completed_ranges(part, len(payload))
    first_done = sum(end - start for start, end in saved)
    assert 0 < first_done < len(payload), f"应当只下了一部分就中断，实际 {first_done}"

    # 第二次：正常续传（收尾恢复原样）
    monkeypatch.undo()
    resume_get, state = _make_range_responder(payload)
    monkeypatch.setattr(requests, "get", resume_get)

    total = transport.fetch_segmented(
        "https://example.com/huge.bin", part, len(payload),
        connections=2, chunk_size=1024,
    )

    assert total == len(payload)
    assert Path(part).read_bytes() == payload, "续传后文件内容必须完整正确"

    # 续传请求的起点不能落在已完成区间里
    requested = 0
    for spec in state["ranges"]:
        start_text, end_text = spec.split("=", 1)[1].split("-")
        start, end = int(start_text), int(end_text)
        requested += end - start + 1
        for done_start, done_end in saved:
            assert not (done_start <= start < done_end), (
                f"续传请求 {spec} 起点落在已完成区间 ({done_start}, {done_end}) 内 —— 进度没被利用"
            )
    assert requested <= len(payload), f"续传请求总量 {requested} 不应超过文件大小 {len(payload)}"
    assert requested < len(payload), "续传必须比从头重下更省流量"
