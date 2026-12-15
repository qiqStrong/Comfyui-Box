"""多连接分片下载：把一个文件按 Range 切成 N 段并发拉取。

为什么需要它：GitHub release 的单条 TCP 连接在跨境网络里经常被限到
两三百 KB/s，129 MB 的更新包要下七八分钟。同一个文件拆成 4~8 条 Range
连接并发，通常能吃到数倍带宽——这是单连接流式下载（以及只做任务级并发的
下载队列）拿不到的部分。

不支持 Range 的源（部分代理/镜像）会抛 RangeNotSupported，调用方退回单连接。
每段的完成区间会落盘到 `.seg.json`，中断后再调用可续传，不用从头下。
"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

import requests

DEFAULT_CHUNK_SIZE = 256 * 1024
DEFAULT_TIMEOUT = (10, 30)
MAX_SEGMENT_RETRIES = 2
REPORT_INTERVAL = 0.25


class RangeNotSupported(Exception):
    """源不支持 Range 分片，调用方应退回单连接下载。"""


class SegmentedDownloadError(Exception):
    """分片下载未完成；done 是已落盘的字节数，可据此续传。"""

    def __init__(self, message: str, done: int = 0, total: int = 0):
        super().__init__(message)
        self.done = done
        self.total = total


class ProbeResult:
    __slots__ = ("supports_range", "total_size")

    def __init__(self, supports_range: bool, total_size: int = 0):
        self.supports_range = supports_range
        self.total_size = total_size


def _parse_content_range(value: str) -> Tuple[Optional[int], int]:
    """解析 Content-Range，返回 (起始字节, 总大小)，解析不了返回 (None, 0)。"""
    if not value or "/" not in value:
        return None, 0
    head, tail = value.split("/", 1)
    tail = tail.strip()
    total = int(tail) if tail.isdigit() else 0
    start = None
    parts = head.replace("bytes", "").strip().split("-")
    if parts and parts[0].strip().isdigit():
        start = int(parts[0].strip())
    return start, total


def probe(
    url: str,
    headers: Optional[Dict[str, str]] = None,
    proxies: Optional[Dict[str, str]] = None,
    timeout: tuple = DEFAULT_TIMEOUT,
) -> ProbeResult:
    """探测源是否支持 Range，并尽量拿到文件总大小。

    用 GET + Range: bytes=0-0 而不是 HEAD：不少镜像和 CDN 对 HEAD 返回
    403/405，但带 Range 的 GET 能正常返回 206。
    """
    try:
        with requests.get(
            url,
            headers={**(headers or {}), "Range": "bytes=0-0"},
            stream=True,
            timeout=timeout,
            proxies=proxies,
            allow_redirects=True,
        ) as response:
            if response.status_code == 206:
                _, total = _parse_content_range(response.headers.get("Content-Range", ""))
                return ProbeResult(True, total)
            if response.status_code == 200:
                length = int(response.headers.get("Content-Length") or 0)
                return ProbeResult(False, length)
            return ProbeResult(False, 0)
    except requests.RequestException:
        return ProbeResult(False, 0)


def state_path(part_path: str) -> str:
    return part_path + ".seg.json"


def _load_ranges(part_path: str, total_size: int) -> List[Tuple[int, int]]:
    """读取已完成区间；状态文件缺失/不匹配时返回空列表（调用方重建文件）。"""
    try:
        with open(state_path(part_path), "r", encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        return []
    if state.get("total") != total_size:
        return []
    ranges: List[Tuple[int, int]] = []
    for item in state.get("ranges", []):
        try:
            start, end = int(item[0]), int(item[1])
        except (TypeError, ValueError, IndexError):
            continue
        if 0 <= start < end <= total_size:
            ranges.append((start, end))
    return ranges


def _save_ranges(part_path: str, total_size: int, ranges: List[Tuple[int, int]]) -> None:
    tmp = state_path(part_path) + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"total": total_size, "ranges": [list(r) for r in ranges]}, f)
        os.replace(tmp, state_path(part_path))
    except OSError:
        pass


def _clear_state(part_path: str) -> None:
    try:
        os.remove(state_path(part_path))
    except OSError:
        pass


def _merge_ranges(ranges: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    if not ranges:
        return []
    ordered = sorted(ranges)
    merged = [ordered[0]]
    for start, end in ordered[1:]:
        last_start, last_end = merged[-1]
        if start <= last_end:
            merged[-1] = (last_start, max(last_end, end))
        else:
            merged.append((start, end))
    return merged


def _missing_ranges(done: List[Tuple[int, int]], total: int) -> List[Tuple[int, int]]:
    missing: List[Tuple[int, int]] = []
    cursor = 0
    for start, end in done:
        if start > cursor:
            missing.append((cursor, start))
        cursor = max(cursor, end)
    if cursor < total:
        missing.append((cursor, total))
    return missing


def _split_ranges(ranges: List[Tuple[int, int]], connections: int) -> List[Tuple[int, int]]:
    """把待下载区间切成至多 connections 段，尽量均分。"""
    total_missing = sum(end - start for start, end in ranges)
    if total_missing <= 0:
        return []
    target = max(1, -(-total_missing // max(1, connections)))  # ceil
    chunks: List[Tuple[int, int]] = []
    for start, end in ranges:
        cursor = start
        while cursor < end:
            chunk_end = min(end, cursor + target)
            chunks.append((cursor, chunk_end))
            cursor = chunk_end
    return chunks


def download_segmented(
    url: str,
    part_path: str,
    total_size: int,
    *,
    headers: Optional[Dict[str, str]] = None,
    proxies: Optional[Dict[str, str]] = None,
    connections: int = 4,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    timeout: tuple = DEFAULT_TIMEOUT,
    progress_cb: Optional[Callable[[int, int], None]] = None,
    should_cancel: Optional[Callable[[], bool]] = None,
    max_retries: int = MAX_SEGMENT_RETRIES,
    report_interval: float = REPORT_INTERVAL,
    initial_done: int = 0,
) -> int:
    """并发分片下载到 part_path，成功返回总字节数。

    Args:
        initial_done: 没有分片状态文件时，把文件前 initial_done 字节视为已下好
            （来自上一次单连接续传的连续前缀），只补后面的部分。

    Raises:
        RangeNotSupported: 源忽略了 Range 或响应不是 206，调用方应退回单连接。
        SegmentedDownloadError: 重试耗尽/被取消，done 为已落盘字节数，可续传。
    """
    if total_size <= 0:
        raise RangeNotSupported("未知文件大小，无法分片")

    done_ranges = _merge_ranges(_load_ranges(part_path, total_size))
    file_size = os.path.getsize(part_path) if os.path.exists(part_path) else -1

    if done_ranges and file_size == total_size:
        pass  # 有状态文件且文件尺寸对得上，按状态续传
    elif 0 < initial_done < total_size and file_size >= initial_done:
        # 上一次单连接下载留下的连续前缀：保留它，补全到 total 后从 initial_done 开始分片
        with open(part_path, "r+b") as f:
            f.truncate(total_size)
        done_ranges = [(0, initial_done)]
    else:
        # 新建/尺寸不符：重建为全零文件，已完成区间清零
        with open(part_path, "wb") as f:
            f.truncate(total_size)
        done_ranges = []

    missing = _missing_ranges(done_ranges, total_size)
    if not missing:
        _clear_state(part_path)
        if progress_cb:
            progress_cb(total_size, total_size)
        return total_size

    chunks = _split_ranges(missing, connections)
    cancel_check = should_cancel or (lambda: False)

    lock = threading.Lock()
    counter = {"done": sum(end - start for start, end in done_ranges)}
    finished_ranges: List[Tuple[int, int]] = []
    errors: List[str] = []
    range_unsupported = threading.Event()
    abort = threading.Event()
    last_report = [0.0]

    def _worker(chunk_start: int, chunk_end: int) -> None:
        pos = chunk_start
        failures = 0
        while pos < chunk_end:
            if abort.is_set() or cancel_check():
                break
            try:
                req_headers = dict(headers or {})
                req_headers["Range"] = f"bytes={pos}-{chunk_end - 1}"
                with requests.get(
                    url,
                    headers=req_headers,
                    stream=True,
                    timeout=timeout,
                    proxies=proxies,
                    allow_redirects=True,
                ) as response:
                    if response.status_code == 200:
                        # 源忽略了 Range，整文件从 0 开始返回 —— 不能往分片里写
                        range_unsupported.set()
                        abort.set()
                        return
                    if response.status_code != 206:
                        raise RuntimeError(f"HTTP {response.status_code}")
                    start, _ = _parse_content_range(response.headers.get("Content-Range", ""))
                    if start is not None and start != pos:
                        raise RuntimeError(f"返回区间起点不符: {response.headers.get('Content-Range')}")

                    with open(part_path, "r+b") as f:
                        f.seek(pos)
                        for chunk in response.iter_content(chunk_size=chunk_size):
                            if abort.is_set() or cancel_check():
                                break
                            if not chunk:
                                continue
                            remain = chunk_end - pos
                            if len(chunk) > remain:
                                chunk = chunk[:remain]
                            f.write(chunk)
                            pos += len(chunk)
                            with lock:
                                counter["done"] += len(chunk)
                                done_now = counter["done"]
                            now = time.monotonic()
                            if progress_cb and now - last_report[0] >= report_interval:
                                last_report[0] = now
                                try:
                                    progress_cb(done_now, total_size)
                                except Exception:
                                    pass
                            if pos >= chunk_end:
                                break
                if pos >= chunk_end:
                    break
                # 连接正常结束但没读满这一段，按一次失败计数并续传
                failures += 1
            except requests.RequestException as exc:
                failures += 1
                errors.append(str(exc))
            except Exception as exc:
                failures += 1
                errors.append(str(exc))

            if failures > max_retries:
                break
            # 退避等待，期间可被取消打断
            backoff = min(1.0 * failures, 3.0)
            deadline = time.monotonic() + backoff
            while time.monotonic() < deadline:
                if abort.is_set() or cancel_check():
                    break
                time.sleep(0.05)

        if pos > chunk_start:
            with lock:
                finished_ranges.append((chunk_start, pos))

    threads = [
        threading.Thread(target=_worker, args=(s, e), name=f"dl-seg-{i}", daemon=True)
        for i, (s, e) in enumerate(chunks)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    merged = _merge_ranges(done_ranges + finished_ranges)
    done_total = sum(end - start for start, end in merged)

    if range_unsupported.is_set():
        _clear_state(part_path)
        raise RangeNotSupported("源忽略了 Range 请求")

    if done_total >= total_size:
        _clear_state(part_path)
        if progress_cb:
            progress_cb(total_size, total_size)
        return total_size

    _save_ranges(part_path, total_size, merged)

    if cancel_check():
        raise SegmentedDownloadError("下载已取消", done_total, total_size)

    reason = errors[-1] if errors else "连接提前结束"
    raise SegmentedDownloadError(f"分片下载未完成（{done_total}/{total_size}）：{reason}", done_total, total_size)
