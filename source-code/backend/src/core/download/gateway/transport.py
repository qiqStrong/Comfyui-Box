"""传输核心：Range 探测、分片并发、单连接流式。

    一句话    把字节从 URL 搬到 .part 文件，完全不知道业务是谁
    改这里    传输行为本身要变 —— 分片策略、重试退避、fsync 节奏、断点续传
    别在这    判断该下什么、拼 URL、算哈希、决定换不换源
    依赖      repository.progress / errors / defaults（零 Box 依赖，可脱离应用单独测试）

这一层刻意**不 import 任何 Box 模块**（只用标准库 + requests），
所以它可以被更新包、tela、MinGit、未来的模型下载共用，
也可以脱离整个应用单独测试。

对外只有三个入口：
- `probe_source()`      源支不支持 Range、文件多大
- `fetch_segmented()`   多连接分片并发
- `fetch_stream()`      单连接流式（不支持 Range 时用）

「用哪个」由调用方按探测结果决定 —— 传输层不替业务做选择。
"""

from __future__ import annotations

import os
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

import requests

from ..repository import progress as ranges_mod
from ..defaults import (
    DEFAULT_CHUNK_SIZE,
    DEFAULT_CONNECTIONS,
    DEFAULT_MAX_RETRIES,
    DEFAULT_PERSIST_INTERVAL,
    DEFAULT_REPORT_INTERVAL,
    DEFAULT_TIMEOUT,
    MAX_SEGMENT_RETRIES,
    MIN_SEGMENT_BYTES,
    RETRY_BYTES_PER_ATTEMPT,
    SYNC_BYTES_PER_FLUSH,
)
from ..errors import (
    DownloadCancelled,
    DownloadError,
    IncompleteDownload,
    NetworkError,
    RangeNotSupported,
    RateLimited,
    SourceUnavailable,
)


class SourceCapability:
    """探测结果：源是否支持 Range，以及已知的文件总大小。"""

    __slots__ = ("supports_range", "total_size")

    def __init__(self, supports_range: bool, total_size: int = 0):
        self.supports_range = supports_range
        self.total_size = total_size


def probe_source(
    url: str,
    headers: Optional[Dict[str, str]] = None,
    proxies: Optional[Dict[str, str]] = None,
    timeout: tuple = DEFAULT_TIMEOUT,
) -> SourceCapability:
    """探测源是否支持 Range，并尽量拿到文件总大小。

    用 GET + ``Range: bytes=0-0`` 而不是 HEAD：不少镜像和 CDN 对 HEAD
    返回 403/405，但带 Range 的 GET 能正常返回 206。

    探测失败一律当作「不支持且大小未知」返回，不抛异常 ——
    探测只是 optimization，失败不该阻断下载。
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
                total = _parse_total(response.headers.get("Content-Range", ""))
                return SourceCapability(True, total)
            if response.status_code == 200:
                length = response.headers.get("Content-Length") or "0"
                return SourceCapability(False, int(length) if length.isdigit() else 0)
            return SourceCapability(False, 0)
    except requests.RequestException:
        return SourceCapability(False, 0)


def should_use_segments(capability: SourceCapability, connections: int) -> bool:
    """判断这次下载该不该走分片。

    集中放在这里，避免每个业务各写一份「多大才分片」的判断 ——
    阈值是传输层的性能特性，不是业务语义。
    """
    if connections <= 1 or not capability.supports_range:
        return False
    return capability.total_size >= MIN_SEGMENT_BYTES * connections


def segment_retry_budget(chunk_bytes: int, base: int = DEFAULT_MAX_RETRIES) -> int:
    """按分片大小算这个分片该有多少次重试机会。

    写死 2 次对 1MB 的分片很宽裕，对 25GB 的分片却等于「抖两次就放弃」。
    按 ``RETRY_BYTES_PER_ATTEMPT`` 每 4GB 加一次，并封顶 ``MAX_SEGMENT_RETRIES`` ——
    封顶是必须的，否则一个已经挂掉的源会被无限重试，用户只能干等。

    放在函数里而不是内联：这是可解释的策略，值得单测覆盖。
    """
    extra = max(0, chunk_bytes) // RETRY_BYTES_PER_ATTEMPT
    return min(base + extra, MAX_SEGMENT_RETRIES)


def fetch_segmented(
    url: str,
    part_path: str,
    total_size: int,
    *,
    headers: Optional[Dict[str, str]] = None,
    proxies: Optional[Dict[str, str]] = None,
    connections: int = DEFAULT_CONNECTIONS,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    timeout: tuple = DEFAULT_TIMEOUT,
    on_progress: Optional[Callable[[int, int], None]] = None,
    should_cancel: Optional[Callable[[], bool]] = None,
    max_retries: int = DEFAULT_MAX_RETRIES,
    report_interval: float = DEFAULT_REPORT_INTERVAL,
    persist_interval: float = DEFAULT_PERSIST_INTERVAL,
    initial_done: int = 0,
) -> int:
    """并发分片下载到 `part_path`，成功返回总字节数。

    Args:
        initial_done: 没有区间状态文件时，把文件前 ``initial_done`` 字节视为已下好
            （来自上一次单连接续传的连续前缀），只补后面的部分。
        persist_interval: 已完成区间落盘的最小间隔（秒）。调大可减少磁盘写入，
            代价是断电时最多丢掉这段时间的进度。

    Raises:
        RangeNotSupported: 源忽略了 Range，调用方应退回单连接。
        IncompleteDownload: 重试耗尽或被取消，``done`` 为已落盘字节数，可续传。
    """
    if total_size <= 0:
        raise RangeNotSupported("未知文件大小，无法分片")

    done_ranges = _prepare_part_file(part_path, total_size, initial_done)
    missing = ranges_mod.missing_ranges(done_ranges, total_size)
    if not missing:
        ranges_mod.clear_state(part_path)
        _report(on_progress, total_size, total_size)
        return total_size

    session = _build_segment_session(
        url, part_path, total_size, headers, proxies, connections, chunk_size,
        timeout, on_progress, should_cancel, max_retries, report_interval,
        persist_interval, done_ranges,
    )
    finished = session.run(ranges_mod.split_ranges(missing, connections))
    return _settle_segments(session, part_path, total_size, done_ranges, finished)


def _build_segment_session(
    url, part_path, total_size, headers, proxies, connections, chunk_size,
    timeout, on_progress, should_cancel, max_retries, report_interval,
    persist_interval, done_ranges,
) -> "_SegmentSession":
    """组装一次分片会话。抽出来是为了让 `fetch_segmented` 保持短小。"""
    return _SegmentSession(
        url=url,
        part_path=part_path,
        total_size=total_size,
        headers=headers or {},
        proxies=proxies,
        chunk_size=chunk_size,
        timeout=timeout,
        on_progress=on_progress,
        should_cancel=should_cancel or (lambda: False),
        max_retries=max_retries,
        report_interval=report_interval,
        persist_interval=persist_interval,
        base_ranges=list(done_ranges),
        already_done=sum(end - start for start, end in done_ranges),
    )


def _settle_segments(
    session: "_SegmentSession",
    part_path: str,
    total_size: int,
    done_ranges: List[Tuple[int, int]],
    finished: List[Tuple[int, int]],
) -> int:
    """分片跑完后统一裁决：完成 / 源不支持 / 未完成（可续传）。

    异常收集在 worker 里、裁决放在主线程，是刻意的分工 ——
    多线程并发抛异常会互相覆盖，主线程统一判断才能给出确定的语义。
    """
    merged = ranges_mod.merge_ranges(list(done_ranges) + finished + session.live_ranges())

    if session.range_unsupported.is_set():
        ranges_mod.clear_state(part_path)
        raise RangeNotSupported("源忽略了 Range 请求")

    done_total = sum(end - start for start, end in merged)

    if done_total >= total_size:
        ranges_mod.clear_state(part_path)
        _report(session.on_progress, total_size, total_size)
        return total_size

    ranges_mod.save_completed_ranges(part_path, total_size, merged)
    if session.should_cancel():
        raise DownloadCancelled("下载已取消")
    reason = session.errors[-1] if session.errors else "连接提前结束"
    raise IncompleteDownload(f"分片下载未完成（{done_total}/{total_size}）：{reason}", done_total, total_size)


def fetch_stream(
    url: str,
    part_path: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    proxies: Optional[Dict[str, str]] = None,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    timeout: tuple = DEFAULT_TIMEOUT,
    on_progress: Optional[Callable[[int, int], None]] = None,
    should_cancel: Optional[Callable[[], bool]] = None,
    total_hint: int = 0,
    resume: bool = True,
    report_interval: float = DEFAULT_REPORT_INTERVAL,
) -> Tuple[int, int, bool]:
    """单连接流式下载，返回 ``(已下字节, 总字节, 是否续传)``。

    Raises:
        IncompleteDownload: 连接中断，``done`` 可用于续传。
        SourceUnavailable: HTTP 状态码异常。
    """
    existing = 0
    if resume and not ranges_mod.has_state(part_path) and os.path.exists(part_path):
        existing = os.path.getsize(part_path)

    request_headers = dict(headers or {})
    if existing > 0:
        request_headers["Range"] = f"bytes={existing}-"

    cancel_check = should_cancel or (lambda: False)
    response = _open_stream(url, request_headers, proxies, timeout)

    with response:
        if response.status_code == 416 and existing > 0:
            # 416 + 本地已有数据 = 其实已经下完了，别当失败。
            return existing, max(existing, total_hint), True

        mode, downloaded, total = _plan_stream(response, part_path, existing, total_hint)
        try:
            with open(part_path, mode) as handle:
                downloaded = _pump(
                    response, handle, downloaded, total, chunk_size,
                    on_progress, cancel_check, report_interval,
                )
        except requests.RequestException as error:
            raise IncompleteDownload(f"下载中断：{error}", downloaded, total) from error

    if total > 0 and downloaded < total:
        raise IncompleteDownload(f"下载不完整 {downloaded}/{total}", downloaded, total)
    return downloaded, total or downloaded, existing > 0 and mode == "ab"


class _SegmentSession:
    """一次分片下载的共享状态。

    抽成类而不是一堆闭包：worker 需要同时读写进度计数、错误列表、
    中止标志，用类能让「哪些状态是共享的」一目了然，也便于单测构造。

    进度落盘的两条约束（30GB 场景下任一条破了都会丢几小时进度）：
    1. **周期落盘**：只在全部 worker 结束后写状态文件，断电就等于从头再来；
    2. **先 fsync 再登记**：状态文件声称的字节必须已经在磁盘上，
       否则续传会从一段全零开始，用户还看不出异常。
    """

    def __init__(self, *, url, part_path, total_size, headers, proxies, chunk_size,
                 timeout, on_progress, should_cancel, max_retries, report_interval,
                 persist_interval, base_ranges, already_done):
        self.url = url
        self.part_path = part_path
        self.total_size = total_size
        self.headers = headers
        self.proxies = proxies
        self.chunk_size = chunk_size
        self.timeout = timeout
        self.on_progress = on_progress
        self.should_cancel = should_cancel
        self.max_retries = max_retries
        self.report_interval = report_interval
        self.persist_interval = persist_interval

        self.base_ranges = list(base_ranges)
        self.lock = threading.Lock()
        self.persist_lock = threading.Lock()
        self.counter = {"done": already_done}
        self.finished: List[Tuple[int, int]] = []
        # 分片进行中的已落盘区间：index -> (起点, 已 fsync 的位置)
        self.live: Dict[int, Tuple[int, int]] = {}
        self.errors: List[str] = []
        self.range_unsupported = threading.Event()
        self.abort = threading.Event()
        self.last_report = [0.0]
        self._persist_stop = threading.Event()

    def run(self, chunks: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
        """并发跑完所有分片，返回本次实际完成的区间。"""
        threads = [
            threading.Thread(
                target=self._worker, args=(index, start, end),
                name=f"dl-seg-{index}", daemon=True,
            )
            for index, (start, end) in enumerate(chunks)
        ]
        persister = threading.Thread(target=self._persist_loop, name="dl-persist", daemon=True)
        persister.start()
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self._persist_stop.set()
        persister.join(timeout=2.0)
        return self.finished

    def live_ranges(self) -> List[Tuple[int, int]]:
        """各分片当前已落盘的区间快照。"""
        with self.lock:
            return [item for item in self.live.values() if item[1] > item[0]]

    def persist(self) -> None:
        """把「已完成 + 进行中已落盘」的区间写进状态文件。

        串行化写入：状态文件用固定 tmp 路径，并发写会互相覆盖成坏 JSON。
        """
        with self.persist_lock:
            merged = ranges_mod.merge_ranges(
                self.base_ranges + self.finished + self.live_ranges()
            )
            ranges_mod.save_completed_ranges(self.part_path, self.total_size, merged)

    def _persist_loop(self) -> None:
        while not self._persist_stop.wait(self.persist_interval):
            self.persist()

    def _worker(self, index: int, chunk_start: int, chunk_end: int) -> None:
        position = chunk_start
        failures = 0
        budget = segment_retry_budget(chunk_end - chunk_start, self.max_retries)
        while position < chunk_end and not self._should_stop():
            try:
                position = self._fetch_range(index, chunk_start, position, chunk_end)
                if position >= chunk_end:
                    break
                failures += 1  # 连接正常结束但没读满，按一次失败计
            except _RangeIgnored:
                self.range_unsupported.set()
                self.abort.set()
                return
            except (requests.RequestException, OSError, ValueError, DownloadError) as error:
                # 领域异常（限流、源不可用）也必须被 worker 收住：
                # 逃出线程会变成未捕获异常，主线程拿不到任何信息。
                failures += 1
                self.errors.append(f"{type(error).__name__}: {error}")
            if failures > budget:
                break
            self._backoff(failures)

        with self.lock:
            self.live.pop(index, None)
            if position > chunk_start:
                self.finished.append((chunk_start, position))
        # 立刻落盘：这一段已经确定结束，不必等下一个周期
        self.persist()

    def _fetch_range(self, index: int, chunk_start: int, position: int, chunk_end: int) -> int:
        """拉取 [position, chunk_end) 这一段，返回新的写入位置。"""
        request_headers = dict(self.headers)
        request_headers["Range"] = f"bytes={position}-{chunk_end - 1}"
        with requests.get(
            self.url, headers=request_headers, stream=True, timeout=self.timeout,
            proxies=self.proxies, allow_redirects=True,
        ) as response:
            if response.status_code == 200:
                # 源忽略了 Range，从 0 返回整文件 —— 绝不能往分片里写。
                raise _RangeIgnored()
            if response.status_code == 429:
                raise RateLimited("下载源限流", _parse_retry_after(response))
            if response.status_code != 206:
                raise SourceUnavailable(f"HTTP {response.status_code}", response.status_code)

            start = _parse_start(response.headers.get("Content-Range", ""))
            if start is not None and start != position:
                raise ValueError(f"返回区间起点不符：{response.headers.get('Content-Range')}")

            with open(self.part_path, "r+b") as handle:
                handle.seek(position)
                unsynced = 0
                for chunk in response.iter_content(chunk_size=self.chunk_size):
                    if self._should_stop() or not chunk:
                        break
                    chunk = chunk[: chunk_end - position]
                    handle.write(chunk)
                    position += len(chunk)
                    unsynced += len(chunk)
                    self._advance(len(chunk))
                    if position >= chunk_end:
                        break
                    if unsynced >= SYNC_BYTES_PER_FLUSH:
                        self._mark_durable(index, handle, chunk_start, position)
                        unsynced = 0
                self._mark_durable(index, handle, chunk_start, position)
        return position

    def _mark_durable(self, index: int, handle, chunk_start: int, position: int) -> None:
        """数据真正落盘后才登记进度。

        顺序不能反：先写状态文件再 fsync 的话，断电会留下一份「声称已下好、
        实际是全零」的区间，续传时没有任何校验能发现它。
        """
        try:
            handle.flush()
            os.fsync(handle.fileno())
        except OSError:
            return
        with self.lock:
            self.live[index] = (chunk_start, position)

    def _advance(self, byte_count: int) -> None:
        with self.lock:
            self.counter["done"] += byte_count
            done_now = self.counter["done"]
        now = time.monotonic()
        if now - self.last_report[0] < self.report_interval:
            return
        self.last_report[0] = now
        _report(self.on_progress, done_now, self.total_size)

    def _should_stop(self) -> bool:
        return self.abort.is_set() or self.should_cancel()

    def _backoff(self, failures: int) -> None:
        """退避等待，期间可被取消立刻打断。

        不用 ``time.sleep``：用户点了取消还要干等几秒才响应，体验很差。
        """
        deadline = time.monotonic() + min(1.0 * failures, 3.0)
        while time.monotonic() < deadline:
            if self._should_stop():
                return
            time.sleep(0.05)


class _RangeIgnored(Exception):
    """内部控制流：源忽略了 Range。不会逃出模块。"""


def _prepare_part_file(part_path: str, total_size: int, initial_done: int) -> List[Tuple[int, int]]:
    """按现场情况准备 .part 文件，返回可信的已完成区间。

    三种情况：状态文件与文件尺寸都对得上 → 按状态续传；
    没有状态但有单连接留下的连续前缀 → 保留前缀、补齐到总大小；
    其余 → 重建为全零文件，进度清零。
    """
    done_ranges = ranges_mod.load_completed_ranges(part_path, total_size)
    file_size = os.path.getsize(part_path) if os.path.exists(part_path) else -1

    if done_ranges and file_size == total_size:
        return done_ranges
    if 0 < initial_done < total_size and file_size >= initial_done:
        with open(part_path, "r+b") as handle:
            handle.truncate(total_size)
        return [(0, initial_done)]

    with open(part_path, "wb") as handle:
        handle.truncate(total_size)
    ranges_mod.clear_state(part_path)
    return []


def _open_stream(url, headers, proxies, timeout):
    try:
        return requests.get(url, headers=headers, stream=True, timeout=timeout,
                            proxies=proxies, allow_redirects=True)
    except requests.RequestException as error:
        raise NetworkError(f"网络连接失败：{error}") from error


def _plan_stream(response, part_path: str, existing: int, total_hint: int) -> Tuple[str, int, int]:
    """根据响应决定写模式、起始计数与总大小。"""
    if response.status_code not in (200, 206):
        raise SourceUnavailable(f"HTTP {response.status_code}", response.status_code)
    mode, downloaded = _resolve_write_mode(response, existing, part_path)
    return mode, downloaded, _resolve_total(response, existing, total_hint)


def _resolve_write_mode(response, existing: int, part_path: str) -> Tuple[str, int]:
    """决定写模式与起始计数。

    带空洞的预分配文件（分片留下的）不能当连续前缀续传，
    必须丢弃从头下 —— 否则会拿 416 直接当成下完。
    """
    if ranges_mod.has_state(part_path):
        _truncate_quietly(part_path)
        return "wb", 0
    if existing > 0 and response.status_code == 206:
        return "ab", existing
    return "wb", 0


def _resolve_total(response, existing: int, total_hint: int) -> int:
    length = response.headers.get("Content-Length") or "0"
    content_length = int(length) if length.isdigit() else 0
    if existing > 0 and response.status_code == 206:
        return total_hint or (existing + content_length)
    return content_length or total_hint


def _pump(response, handle, downloaded, total, chunk_size, on_progress, should_cancel, report_interval) -> int:
    """把响应体写进文件，返回累计字节数。"""
    last_report = 0.0
    for chunk in response.iter_content(chunk_size=chunk_size):
        if should_cancel():
            raise DownloadCancelled("下载已取消")
        if not chunk:
            continue
        handle.write(chunk)
        downloaded += len(chunk)
        now = time.monotonic()
        if now - last_report >= report_interval:
            last_report = now
            _report(on_progress, downloaded, total)
    return downloaded


def _report(on_progress: Optional[Callable[[int, int], None]], done: int, total: int) -> None:
    """进度回调：回调抛异常不该让下载失败。"""
    if not on_progress:
        return
    try:
        on_progress(done, total)
    except Exception:
        pass


def _parse_content_range(value: str) -> Tuple[Optional[int], int]:
    """解析 Content-Range，返回 (起始字节, 总大小)；解析不了返回 (None, 0)。"""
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


def _parse_start(value: str) -> Optional[int]:
    return _parse_content_range(value)[0]


def _parse_total(value: str) -> int:
    return _parse_content_range(value)[1]


def _parse_retry_after(response) -> float:
    raw = response.headers.get("Retry-After") or "0"
    try:
        return float(raw)
    except (TypeError, ValueError):
        return 0.0


def _truncate_quietly(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass
