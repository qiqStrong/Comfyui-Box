"""多源测速选路测试。

这一组锁住「30GB 选错源代价几小时」这件事：排序必须先看能力，再看吞吐，
最后才看延迟 —— 只按延迟排会选出一个握手快但不支持分段的源。
"""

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

from backend.src.core.download.entity import source  # noqa: E402
from backend.src.core.download.gateway import selector, transport  # noqa: E402


def _src(name: str) -> source.Source:
    return source.Source(url=f"https://{name}/model.gguf", label=name)


# ------------------------------------------------------------- 排序规则


def test_ranks_segment_capable_source_first():
    """支持分段的源必须排在只支持单连接的源前面，哪怕后者延迟更低。"""
    fast_single = selector.SourceProbe(
        source=_src("fast-single"), ok=True, supports_range=False,
        total_size=1000, latency=0.01, throughput=999_999_999,
    )
    slow_segmented = selector.SourceProbe(
        source=_src("slow-segmented"), ok=True, supports_range=True,
        total_size=1000, latency=5.0, throughput=1,
    )

    ordered = selector.rank_sources([fast_single, slow_segmented], expected_size=1000)

    assert ordered[0].label == "slow-segmented", "能力优先于速度：单连接吞吐天花板低得多"


def test_ranks_by_throughput_when_capability_equal():
    slow = selector.SourceProbe(
        source=_src("slow"), ok=True, supports_range=True,
        total_size=1000, latency=0.01, throughput=100_000,
    )
    fast = selector.SourceProbe(
        source=_src("fast"), ok=True, supports_range=True,
        total_size=1000, latency=0.05, throughput=10_000_000,
    )

    ordered = selector.rank_sources([slow, fast], expected_size=1000)

    assert ordered[0].label == "fast", "能力相同时吞吐高者胜，延迟只是兜底"


def test_size_mismatch_demotes_source():
    """大小对不上的源不能排第一：下完才发现不对，浪费的是整个下载时间。"""
    wrong_size = selector.SourceProbe(
        source=_src("wrong"), ok=True, supports_range=True,
        total_size=999, latency=0.01, throughput=10_000_000,
    )
    right_size = selector.SourceProbe(
        source=_src("right"), ok=True, supports_range=True,
        total_size=1000, latency=1.0, throughput=100,
    )

    ordered = selector.rank_sources([wrong_size, right_size], expected_size=1000)

    assert ordered[0].label == "right"


def test_unknown_size_is_not_penalised():
    """源没报大小不算错：很多 CDN 就是不给 Content-Length。"""
    unknown = selector.SourceProbe(
        source=_src("unknown"), ok=True, supports_range=True, total_size=0, latency=0.5
    )
    known = selector.SourceProbe(
        source=_src("known"), ok=True, supports_range=True, total_size=1000, latency=0.5
    )

    ordered = selector.rank_sources([unknown, known], expected_size=1000)

    assert ordered[0].label == "unknown", "大小未知不应被降级"


def test_failed_sources_rank_last():
    failed = selector.SourceProbe(source=_src("dead"), ok=False, error="超时")
    good = selector.SourceProbe(
        source=_src("good"), ok=True, supports_range=True, total_size=1000, latency=9.0
    )

    ordered = selector.rank_sources([failed, good], expected_size=1000)

    assert [item.label for item in ordered] == ["good", "dead"]


def test_all_failed_keeps_all_sources_as_fallback():
    probes = [
        selector.SourceProbe(source=_src("a"), ok=False, error="x"),
        selector.SourceProbe(source=_src("b"), ok=False, error="y"),
    ]

    ordered = selector.rank_sources(probes)

    assert [item.label for item in ordered] == ["a", "b"], "全失败时仍要保留候选，不能返回空"


# ------------------------------------------------------------- 并发探测


def test_probe_all_returns_results_in_input_order(monkeypatch):
    def fake_probe(url, headers=None, proxies=None, timeout=None):
        if "slow" in url:
            time.sleep(0.05)
            return transport.SourceCapability(True, 1000)
        return transport.SourceCapability(True, 1000)

    monkeypatch.setattr(transport, "probe_source", fake_probe)

    probes = selector.probe_all([_src("slow"), _src("quick")])

    assert [item.source.label for item in probes] == ["slow", "quick"]
    assert all(item.ok for item in probes)


def test_probe_all_runs_concurrently(monkeypatch):
    """三个各睡 0.2s 的源必须在 0.4s 内探完，否则选路本身就成了瓶颈。"""
    def slow_probe(url, headers=None, proxies=None, timeout=None):
        time.sleep(0.2)
        return transport.SourceCapability(True, 1000)

    monkeypatch.setattr(transport, "probe_source", slow_probe)

    started = time.monotonic()
    selector.probe_all([_src("a"), _src("b"), _src("c")])
    elapsed = time.monotonic() - started

    assert elapsed < 0.4, f"探测应当并发，实际耗时 {elapsed:.2f}s"


def test_probe_all_marks_failures_without_raising(monkeypatch):
    def boom(url, headers=None, proxies=None, timeout=None):
        raise requests.exceptions.ConnectionError("拒绝连接")

    monkeypatch.setattr(transport, "probe_source", boom)

    probes = selector.probe_all([_src("dead")])

    assert probes[0].ok is False
    assert "拒绝连接" in probes[0].error


def test_probe_all_uses_per_source_headers(monkeypatch):
    """凭据必须按源构造：镜像站不该拿到官方域的 token。"""
    seen = {}

    def record(url, headers=None, proxies=None, timeout=None):
        seen[url] = dict(headers or {})
        return transport.SourceCapability(True, 1000)

    monkeypatch.setattr(transport, "probe_source", record)

    def headers_for(source):
        return {"Authorization": "Bearer x"} if "official" in source.url else {}

    selector.probe_all([_src("official"), _src("mirror")], headers_for=headers_for)

    assert seen["https://official/model.gguf"].get("Authorization") == "Bearer x"
    assert "Authorization" not in seen["https://mirror/model.gguf"]


def test_probe_all_samples_throughput_when_requested(monkeypatch):
    class _Resp:
        status_code = 206

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def iter_content(self, chunk_size=16384):
            for _ in range(16):
                yield b"x" * 16384

    monkeypatch.setattr(transport, "probe_source", lambda *a, **k: transport.SourceCapability(True, 10**9))
    monkeypatch.setattr(selector.requests, "get", lambda *a, **k: _Resp())

    probes = selector.probe_all([_src("a")], sample_bytes=65536)

    assert probes[0].throughput > 0, "开了抽样就必须测出吞吐"


def test_throughput_is_not_zero_when_transfer_is_instantaneous(monkeypatch):
    """抽样瞬间完成时吞吐不能算成 0 —— 那会把最快的源排到最后。"""
    class _InstantResp:
        status_code = 206

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def iter_content(self, chunk_size=16384):
            yield b"x" * 65536

    monkeypatch.setattr(transport, "probe_source", lambda *a, **k: transport.SourceCapability(True, 10**9))
    monkeypatch.setattr(selector.requests, "get", lambda *a, **k: _InstantResp())

    probes = selector.probe_all([_src("instant")], sample_bytes=65536)

    assert probes[0].throughput > 0, "耗时测不出时吞吐应视为极高，而不是 0"


def test_throughput_is_zero_when_sample_fails(monkeypatch):
    """抽样失败不该让整个探测失败：能力信息仍然有用。"""
    def boom(*args, **kwargs):
        raise requests.exceptions.ConnectionError("抽样中断")

    monkeypatch.setattr(transport, "probe_source", lambda *a, **k: transport.SourceCapability(True, 10**9))
    monkeypatch.setattr(selector.requests, "get", boom)

    probes = selector.probe_all([_src("flaky")], sample_bytes=65536)

    assert probes[0].ok is True, "抽样失败不影响源本身可用"
    assert probes[0].throughput == 0.0
    assert probes[0].supports_range is True
