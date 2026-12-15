"""更新包分片下载测试

背景：129MB 的更新包直连 GitHub 单连接只有两三百 KB/s，下完要七八分钟。
参考 models_manager 的做法改成：多源候选 + 自动续传重试 + 大 chunk/进度节流，
并补上它没有的多连接 Range 分片。

全部 monkeypatch，不发真实网络请求。
"""

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest
import requests

_BACKEND_DIR = Path(__file__).resolve().parents[4]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.core.updater import segmented_download as seg  # noqa: E402
from backend.src.core.updater import update_downloader as ud_module  # noqa: E402
from backend.src.core.updater.update_downloader import UpdateDownloader  # noqa: E402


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
        for i in range(0, len(body), chunk_size):
            yield body[i : i + chunk_size]

    def close(self):
        pass


def _make_range_responder(payload: bytes, status=206, fail_times=0):
    """构造一个按 Range 头返回切片的假 requests.get。"""
    state = {"calls": 0, "ranges": []}

    def fake_get(url, headers=None, **kwargs):
        state["calls"] += 1
        rng = (headers or {}).get("Range", "")
        state["ranges"].append(rng)
        if state["calls"] <= fail_times:
            raise requests.exceptions.ConnectionError("boom")
        if status != 206 or not rng.startswith("bytes="):
            return _FakeResponse(
                status=200,
                headers={"Content-Length": str(len(payload))},
                body=payload,
            )
        spec = rng.split("=", 1)[1]
        start_s, end_s = spec.split("-")
        start = int(start_s)
        end = int(end_s) if end_s else len(payload) - 1
        end = min(end, len(payload) - 1)
        body = payload[start : end + 1]
        return _FakeResponse(
            status=206,
            headers={"Content-Range": f"bytes {start}-{end}/{len(payload)}"},
            body=body,
        )

    return fake_get, state


# ------------------------------------------------------------- 区间计算


def test_merge_and_missing_ranges():
    merged = seg._merge_ranges([(10, 20), (0, 5), (5, 8), (18, 30)])
    assert merged == [(0, 8), (10, 30)]

    missing = seg._missing_ranges(merged, 40)
    assert missing == [(8, 10), (30, 40)]


def test_split_ranges_covers_everything_once():
    ranges = [(0, 100), (150, 250)]
    chunks = seg._split_ranges(ranges, 4)
    assert sum(e - s for s, e in chunks) == 200
    assert len(chunks) == 4
    assert chunks[0][0] == 0
    assert chunks[-1][1] == 250
    for (_, prev_end), (next_start, _) in zip(chunks, chunks[1:]):
        assert prev_end <= next_start


# ------------------------------------------------------------- probe


def test_probe_detects_range_support(monkeypatch):
    payload = b"x" * 100
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, headers=None, **kw: _FakeResponse(
            status=206,
            headers={"Content-Range": f"bytes 0-0/{len(payload)}"},
            body=payload[:1],
        ),
    )

    result = seg.probe("https://example.com/a.zip")

    assert result.supports_range is True
    assert result.total_size == 100


def test_probe_reports_no_range_support_on_200(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, headers=None, **kw: _FakeResponse(
            status=200, headers={"Content-Length": "42"}, body=b"x" * 42
        ),
    )

    result = seg.probe("https://example.com/a.zip")

    assert result.supports_range is False
    assert result.total_size == 42


# ------------------------------------------------------------- 分片下载


def test_segmented_download_writes_full_file(tmp_path, monkeypatch):
    payload = bytes(range(256)) * 400  # 102400 字节
    fake_get, state = _make_range_responder(payload)
    monkeypatch.setattr(requests, "get", fake_get)
    part = tmp_path / "a.zip.downloading"

    total = seg.download_segmented(
        "https://example.com/a.zip", str(part), len(payload), connections=4, chunk_size=4096
    )

    assert total == len(payload)
    assert part.read_bytes() == payload
    assert len(state["ranges"]) == 4, "应该按 4 个分片并发请求"
    assert all(r.startswith("bytes=") for r in state["ranges"])
    assert not os.path.exists(seg.state_path(str(part))), "完成后应清掉分片状态文件"


def test_segmented_download_resumes_from_state_file(tmp_path, monkeypatch):
    payload = b"A" * 1000 + b"B" * 1000 + b"C" * 1000 + b"D" * 1000
    part = tmp_path / "a.zip.downloading"
    with open(part, "wb") as f:
        f.truncate(len(payload))
    with open(part, "r+b") as f:
        f.seek(0)
        f.write(payload[:2000])
    with open(seg.state_path(str(part)), "w", encoding="utf-8") as f:
        json.dump({"total": len(payload), "ranges": [[0, 2000]]}, f)

    fake_get, state = _make_range_responder(payload)
    monkeypatch.setattr(requests, "get", fake_get)

    total = seg.download_segmented(
        "https://example.com/a.zip", str(part), len(payload), connections=2, chunk_size=512
    )

    assert total == len(payload)
    assert part.read_bytes() == payload
    assert state["ranges"][0].startswith("bytes=2000-")
    assert all(not r.startswith("bytes=0-") for r in state["ranges"]), "已完成的 0-2000 不应重复下载"


def test_segmented_download_falls_back_when_range_ignored(tmp_path, monkeypatch):
    payload = b"Z" * 4096
    part = tmp_path / "a.zip.downloading"
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, headers=None, **kw: _FakeResponse(
            status=200, headers={"Content-Length": str(len(payload))}, body=payload
        ),
    )

    with pytest.raises(seg.RangeNotSupported):
        seg.download_segmented("https://example.com/a.zip", str(part), len(payload), connections=2)


def test_segmented_download_retries_transient_failure(tmp_path, monkeypatch):
    payload = b"Q" * 8192
    fake_get, state = _make_range_responder(payload, fail_times=1)
    monkeypatch.setattr(requests, "get", fake_get)
    part = tmp_path / "a.zip.downloading"

    total = seg.download_segmented(
        "https://example.com/a.zip", str(part), len(payload), connections=2, chunk_size=1024
    )

    assert total == len(payload)
    assert part.read_bytes() == payload
    assert state["calls"] >= 3, "失败的那一段必须重试"


def test_segmented_download_honours_cancel(tmp_path, monkeypatch):
    payload = b"W" * 8192
    fake_get, _ = _make_range_responder(payload)
    monkeypatch.setattr(requests, "get", fake_get)
    part = tmp_path / "a.zip.downloading"

    with pytest.raises(seg.SegmentedDownloadError):
        seg.download_segmented(
            "https://example.com/a.zip",
            str(part),
            len(payload),
            connections=2,
            chunk_size=512,
            should_cancel=lambda: True,
        )


# ------------------------------------------------------------- 下载器


def _make_downloader(tmp_path, monkeypatch):
    dl = UpdateDownloader(temp_dir=str(tmp_path))
    monkeypatch.setattr(dl, "_get_proxy_config", lambda: None)
    return dl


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


def test_candidates_prefer_mirrors_then_direct(tmp_path, monkeypatch):
    dl = _make_downloader(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "backend.src.utils.github_mirror.github_mirror_manager", _FakeMirrorManager(True)
    )
    url = "https://github.com/o/r/releases/download/v1/a.zip"

    cands = dl._build_candidates(url, None, None, None, None)

    urls = [c[0] for c in cands]
    assert urls[0].startswith("https://ghproxy.net/")
    assert urls[1].startswith("https://fastgit.cc/")
    assert urls[-1] == url, "直连必须兜底"


def test_build_candidates_without_mirror_only_direct(tmp_path, monkeypatch):
    dl = _make_downloader(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "backend.src.utils.github_mirror.github_mirror_manager", _FakeMirrorManager(False)
    )
    url = "https://github.com/o/r/releases/download/v1/a.zip"

    cands = dl._build_candidates(url, None, None, None, None)

    assert [c[0] for c in cands] == [url]


def test_download_uses_segmented_and_verifies_hash(tmp_path, monkeypatch):
    payload = b"M" * 8192
    expected_hash = hashlib.sha256(payload).hexdigest()
    dl = _make_downloader(tmp_path, monkeypatch)
    monkeypatch.setattr(UpdateDownloader, "SEGMENT_MIN_SIZE", 1)
    monkeypatch.setattr(dl, "_build_candidates", lambda *a, **k: [("https://x/a.zip", {}, "直连")])
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, headers=None, **kw: _FakeResponse(
            status=206, headers={"Content-Range": f"bytes 0-0/{len(payload)}"}, body=payload[:1]
        ),
    )
    used = {}

    def fake_segmented(url, part_path, total, **kwargs):
        used["called"] = True
        used["total"] = total
        Path(part_path).write_bytes(payload)
        return len(payload)

    monkeypatch.setattr(seg, "download_segmented", fake_segmented)

    result = dl.download(
        "https://github.com/o/r/releases/download/v1/Comfyui-Box-v1.0.15-win64.zip",
        file_size=len(payload),
        file_hash=expected_hash,
    )

    assert used.get("called") is True, "支持 Range 且超过阈值时必须走分片"
    assert result["success"] is True
    assert Path(result["zip_path"]).read_bytes() == payload


def test_download_falls_back_to_single_stream_without_range(tmp_path, monkeypatch):
    payload = b"S" * 5000
    expected_hash = hashlib.sha256(payload).hexdigest()
    dl = _make_downloader(tmp_path, monkeypatch)
    monkeypatch.setattr(dl, "_build_candidates", lambda *a, **k: [("https://x/a.zip", {}, "直连")])
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, headers=None, **kw: _FakeResponse(
            status=200, headers={"Content-Length": str(len(payload))}, body=payload
        ),
    )

    result = dl.download(
        "https://x/Comfyui-Box-v1.0.15-win64.zip", file_size=len(payload), file_hash=expected_hash
    )

    assert result["success"] is True
    assert Path(result["zip_path"]).read_bytes() == payload


def test_download_retries_next_source_on_failure(tmp_path, monkeypatch):
    payload = b"R" * 3000
    expected_hash = hashlib.sha256(payload).hexdigest()
    dl = _make_downloader(tmp_path, monkeypatch)
    monkeypatch.setattr(
        dl,
        "_build_candidates",
        lambda *a, **k: [("https://mirror/a.zip", {}, "镜像"), ("https://x/a.zip", {}, "直连")],
    )
    monkeypatch.setattr(ud_module.time, "sleep", lambda *_: None)

    def fake_get(url, headers=None, **kwargs):
        if "mirror" in url:
            raise requests.exceptions.ConnectionError("mirror down")
        return _FakeResponse(
            status=200, headers={"Content-Length": str(len(payload))}, body=payload
        )

    monkeypatch.setattr(requests, "get", fake_get)

    result = dl.download(
        "https://x/Comfyui-Box-v1.0.15-win64.zip", file_size=len(payload), file_hash=expected_hash
    )

    assert result["success"] is True, result
    assert Path(result["zip_path"]).read_bytes() == payload


def test_partial_info_uses_recorded_progress_for_preallocated_file(tmp_path, monkeypatch):
    """分片下载预分配整文件后，续传界面不能显示 100%。"""
    dl = _make_downloader(tmp_path, monkeypatch)
    filename = "a.zip"
    (tmp_path / "a.zip.downloading").write_bytes(b"\x00" * 1000)
    meta = {
        "filename": filename,
        "expected_size": 1000,
        "expected_hash": "h",
        "version": "v1",
        "downloaded_size": 300,
    }
    (tmp_path / f"{filename}.meta").write_text(json.dumps(meta), encoding="utf-8")

    info = dl.get_partial_download_info(filename, "v1", "h")

    assert info["has_partial"] is True
    assert info["downloaded_size"] == 300
    assert info["percentage"] == 30


def test_stream_fallback_discards_preallocated_segmented_file(tmp_path, monkeypatch):
    """分片失败后换到不支持 Range 的源时，不能把带空洞的预分配文件当已下完。"""
    payload = b"N" * 4000
    expected_hash = hashlib.sha256(payload).hexdigest()
    dl = _make_downloader(tmp_path, monkeypatch)
    partial = tmp_path / "Comfyui-Box-v1.0.15-win64.zip.downloading"
    # 模拟分片留下的现场：文件已被预分配成总大小，且带状态文件
    partial.write_bytes(b"\x00" * len(payload))
    (tmp_path / (partial.name + ".seg.json")).write_text(
        json.dumps({"total": len(payload), "ranges": [[0, 1000]]}), encoding="utf-8"
    )

    seen_ranges = []

    def fake_get(url, headers=None, **kwargs):
        seen_ranges.append((headers or {}).get("Range"))
        return _FakeResponse(
            status=200, headers={"Content-Length": str(len(payload))}, body=payload
        )

    monkeypatch.setattr(requests, "get", fake_get)

    result = dl._stream_download(
        "https://x/a.zip",
        {},
        str(partial),
        len(payload),
        None,
        {"filename": partial.name},
        None,
    )

    assert result["success"] is True
    assert seen_ranges and seen_ranges[0] is None, "带空洞的文件必须不带 Range 从头下"
    assert partial.read_bytes() == payload
