"""下载引擎：按请求编排「选源 → 探测 → 传输 → 校验 → 落盘」。

    一句话    按请求编排整个流程，是业务唯一调用的入口
    改这里    流程顺序、换源策略、磁盘空间检查、落盘与收尾
    别在这    实现传输细节（transport）、拼站点 URL（sites）
    依赖      entity / repository / gateway / errors / defaults

这一层是**技术应用**层：它知道 Box 的存在（用 logger、知道落盘布局），
但仍然不含任何具体业务 —— 业务差异全在 `DownloadRequest` 的字段里。

设计约束（对应 AGENTS.md 4.2）：
- 每个函数只做一件事，控制在 50 行内；
- 差异走数据不走方法，所以这里没有 ``download_update`` / ``download_tela``；
- 传输细节全在 `transport`，引擎只做决策与编排。
"""

from __future__ import annotations

import os
import shutil
import time
from typing import Dict, List, Optional, Tuple

from backend.src.utils.logger import app_logger as logger

from ..gateway import selector, transport
from ..repository import metadata as metadata_mod, progress as ranges_mod
from . import verify
from ..errors import (
    DownloadCancelled,
    DownloadError,
    IncompleteDownload,
    InsufficientSpace,
    IntegrityError,
    NetworkError,
    RangeNotSupported,
    SourceUnavailable,
    is_retryable,
    is_source_fatal,
    is_unrecoverable,
    retry_delay,
)
from ..entity.request import DownloadRequest, DownloadResult, DownloadSession, PartialInfo
from ..entity.source import CredentialScope, Source


def download(request: DownloadRequest) -> DownloadResult:
    """执行一次下载，返回结果。

    这是领域对外的唯一主入口。各业务的区别体现在 `request` 的字段取值，
    而不是调用不同的函数。

    Raises:
        DownloadError: 及其子类，语义见 `errors` 模块。
    """
    _ensure_parent_dir(request.destination)
    session = DownloadSession(request=request)

    if request.reuse_existing:
        existing = _try_reuse_existing(request)
        if existing is not None:
            return existing

    _prepare_resume_state(request)

    scope = CredentialScope(request.allowed_hosts)
    ordered = _resolve_source_order(request, scope)
    last_error: Optional[BaseException] = None

    for index, source in enumerate(ordered[: request.retry.max_source_switches + 1]):
        session.source_index = index
        try:
            return _download_from_source(source, request, session, scope)
        except DownloadCancelled:
            raise
        except (IntegrityError, InsufficientSpace):
            # 校验失败说明拿到的内容不可信，换源重下很可能拿到同一个坏文件；
            # 空间不足换源也只会再撞一次满盘。都必须立刻抛给调用方。
            raise
        except (DownloadError, OSError) as error:
            last_error = error
            session.errors.append(f"{source.label or source.url}: {error}")
            logger.warning(f"[下载] 源 {source.label or source.url} 失败：{error}")
            _persist_progress(request, session)
            if index + 1 < len(ordered[: request.retry.max_source_switches + 1]):
                continue

    raise _finalize_failure(last_error, session)


def _resolve_source_order(request: DownloadRequest, scope: CredentialScope) -> List[Source]:
    """决定候选源的尝试顺序：开了测速就先并发探测，否则按调用方给的顺序。

    测速失败（全部探测失败）时退回原顺序 —— 探测只是排序手段，
    不能因为探测本身出问题就把本来能下的源全丢掉。
    """
    if not request.auto_route or len(request.sources) < 2:
        return list(request.sources)

    probes = selector.probe_all(
        request.sources,
        headers_for=lambda source: _build_headers(source, request, scope),
        proxies=request.proxies,
        timeout=request.timeout,
        expected_size=request.expected_size,
        sample_bytes=request.probe_sample_bytes,
    )
    logger.info(f"[下载] 测速选路：{selector.describe_probes(probes)}")

    if not any(item.ok for item in probes):
        logger.warning("[下载] 所有候选源探测均失败，退回原始顺序逐个尝试")
        return list(request.sources)

    return selector.rank_sources(probes, request.expected_size)


def inspect_partial(request: DownloadRequest, expected: Dict[str, object]) -> PartialInfo:
    """查询未完成下载的进度，供界面展示「可继续」。"""
    return metadata_mod.read_partial_info(request.part_path, request.meta_path, expected)


def discard_partial(request: DownloadRequest) -> None:
    """丢弃未完成下载（.part + 区间状态 + 元数据）。"""
    for path in (request.part_path, ranges_mod.state_path(request.part_path), request.meta_path):
        try:
            os.remove(path)
        except OSError:
            pass


def _download_from_source(
    source: Source,
    request: DownloadRequest,
    session: DownloadSession,
    scope: CredentialScope,
) -> DownloadResult:
    """从单个源下载：重试 → 探测 → 分片或单连接 → 校验 → 落盘。"""
    headers = _build_headers(source, request, scope)
    attempt = 0

    while attempt < request.retry.max_attempts:
        attempt += 1
        session.attempts += 1
        try:
            return _attempt(source, request, session, headers)
        except DownloadCancelled:
            raise
        except IntegrityError:
            # 校验失败说明文件不可信，续传只会再失败一次，直接抛。
            discard_partial(request)
            raise
        except InsufficientSpace:
            # 与校验失败相反：半成品是好的，用户腾出空间后应当能续传，
            # 所以这里必须保留进度，只抛异常。
            _persist_progress(request, session)
            raise
        except (DownloadError, OSError) as error:
            _persist_progress(request, session)
            if not is_retryable(error) or attempt >= request.retry.max_attempts:
                raise
            delay = retry_delay(error, attempt)
            logger.info(f"[下载] 第 {attempt} 次失败（{error}），{delay:.1f}s 后续传重试")
            if _sleep_interruptible(delay, request):
                raise DownloadCancelled("下载已取消") from error

    raise NetworkError(f"重试次数用尽：{source.label or source.url}")


def _attempt(
    source: Source,
    request: DownloadRequest,
    session: DownloadSession,
    headers: Dict[str, str],
) -> DownloadResult:
    """单次尝试：探测源能力后选择传输方式。"""
    capability = transport.probe_source(source.url, headers, request.proxies, request.timeout)
    total = capability.total_size or request.expected_size
    connections = request.effective_connections()

    _ensure_disk_space(request, total)

    if transport.should_use_segments(capability, connections):
        try:
            downloaded = transport.fetch_segmented(
                source.url, request.part_path, total,
                headers=headers, proxies=request.proxies, connections=connections,
                chunk_size=request.chunk_size, timeout=request.timeout,
                on_progress=request.on_progress, should_cancel=request.should_cancel,
            )
            session.used_segments = True
            return _finalize(request, session, source, downloaded, total)
        except RangeNotSupported:
            logger.info("[下载] 源不支持分片，退回单连接")
            # 分片会预分配整文件并乱序写入，留下带空洞的文件，单连接不能接着写。
            _remove_part(request)

    downloaded, actual_total, resumed = transport.fetch_stream(
        source.url, request.part_path,
        headers=headers, proxies=request.proxies, chunk_size=request.chunk_size,
        timeout=request.timeout, on_progress=request.on_progress,
        should_cancel=request.should_cancel, total_hint=total, resume=request.resume,
    )
    session.resumed = session.resumed or resumed
    return _finalize(request, session, source, downloaded, actual_total)


def _ensure_disk_space(request: DownloadRequest, total: int) -> None:
    """落盘前确认磁盘放得下，放不下就明确报「空间不足」而不是让它中途失败。

    为什么必须在预分配之前查：分片会 ``truncate`` 到总大小，空间不够时
    写入会在中途抛 ``OSError``，而它会被传输层当成网络错误重试 ——
    用户看到「网络失败」，实际是磁盘满了，白白重试几十分钟。

    已存在的 .part 要扣掉：续传场景下那部分空间已经占着了，
    再按完整大小检查会把「刚好够用」误判成不够。
    """
    if not request.check_disk_space or total <= 0:
        return

    already = _existing_part_bytes(request.part_path)
    required = total - already
    if required <= 0:
        return

    try:
        usage = shutil.disk_usage(os.path.dirname(request.destination) or ".")
    except OSError:
        # 查不到就放行：这是提前预警，不该因此阻断一个本来能成功的下载。
        return

    if usage.free >= required:
        return

    raise InsufficientSpace(
        f"磁盘空间不足：需要 {required} 字节，可用 {usage.free} 字节",
        required=required,
        available=usage.free,
    )


def _existing_part_bytes(part_path: str) -> int:
    """已存在的半成品占用的字节数（不存在则 0）。"""
    try:
        return os.path.getsize(part_path)
    except OSError:
        return 0


def _finalize(
    request: DownloadRequest,
    session: DownloadSession,
    source: Source,
    downloaded: int,
    total: int,
) -> DownloadResult:
    """校验并把 .part 原子改名为最终文件。"""
    digest = ""
    try:
        # 调用方声明的 expected_size 是契约，优先于传输层报告的大小：
        # 源少给字节时传输层只会如实报告，不能因此放过一个残缺文件。
        digest = verify.verify_file(
            request.part_path, request.expected_size or total,
            request.expected_digest, request.digest_algorithm,
        ) or ""
    except IntegrityError:
        discard_partial(request)
        raise

    if os.path.exists(request.destination):
        os.remove(request.destination)
    os.replace(request.part_path, request.destination)
    ranges_mod.clear_state(request.part_path)
    metadata_mod.clear_metadata(request.meta_path)

    logger.info(
        f"[下载] 完成 {request.label or os.path.basename(request.destination)}"
        f"（{downloaded} 字节，源 {source.label or source.url}）"
    )
    return DownloadResult(
        path=request.destination,
        size=downloaded,
        digest=digest,
        resumed=session.resumed,
        source_label=source.label or source.url,
        used_segments=session.used_segments,
        attempts=session.attempts,
    )


def _try_reuse_existing(request: DownloadRequest) -> Optional[DownloadResult]:
    """目标文件已存在且校验通过时直接复用，省掉整个下载。"""
    if not os.path.exists(request.destination):
        return None
    try:
        digest = verify.verify_file(
            request.destination, request.expected_size,
            request.expected_digest, request.digest_algorithm,
        ) or ""
    except (IntegrityError, OSError):
        return None

    logger.info(f"[下载] 复用已存在文件：{request.destination}")
    return DownloadResult(
        path=request.destination,
        size=os.path.getsize(request.destination),
        digest=digest,
        from_existing=True,
        source_label="本地已有",
    )


def _prepare_resume_state(request: DownloadRequest) -> None:
    """续传前清理不该保留的进度。

    两种情况要清：不续传时清掉旧半成品（否则会被当成有效前缀）；
    指纹对不上时也要清 —— 源文件换了版本还接着下，会拼出一个新旧混合的坏文件。
    """
    if not request.resume:
        discard_partial(request)
        return
    if not request.fingerprint:
        return
    metadata = metadata_mod.load_metadata(request.meta_path)
    if metadata and not metadata_mod.is_resumable(metadata, request.fingerprint):
        logger.info("[下载] 半成品身份指纹已过期，丢弃后重新下载")
        discard_partial(request)


def _build_headers(source: Source, request: DownloadRequest, scope: CredentialScope) -> Dict[str, str]:
    """组装请求头：UA + 源专用头 + 按白名单注入的凭据。"""
    headers = {"User-Agent": request.user_agent}
    headers.update(source.headers)
    if request.credentials:
        injected = scope.filter_for(source.url, request.credentials)
        if injected:
            headers.update(injected)
        elif source.requires_auth:
            raise SourceUnavailable(f"源 {source.url} 需要凭据，但不在允许的主机白名单内")
    return headers


def _persist_progress(request: DownloadRequest, session: DownloadSession) -> None:
    """把当前进度落盘，供下次续传与界面查询。"""
    part = request.part_path
    if not os.path.exists(part):
        return
    downloaded = _count_downloaded(part)
    record: Dict[str, object] = {
        "expected_size": request.expected_size,
        "expected_digest": request.expected_digest,
        "downloaded_size": downloaded,
        "sources": [item.url for item in request.sources],
        "attempts": session.attempts,
    }
    # 身份指纹一并落盘：下次续传靠它判断半成品是否还属于同一个文件。
    record.update(request.fingerprint)
    metadata_mod.save_metadata(request.meta_path, record)


def _count_downloaded(part_path: str) -> int:
    """统计真实已下字节：优先按区间状态求和，否则按文件大小。"""
    state_file = ranges_mod.state_path(part_path)
    if os.path.exists(state_file):
        try:
            total = os.path.getsize(part_path)
            done = ranges_mod.load_completed_ranges(part_path, total)
            return sum(end - start for start, end in done)
        except OSError:
            return 0
    try:
        return os.path.getsize(part_path)
    except OSError:
        return 0


def _finalize_failure(last_error: Optional[BaseException], session: DownloadSession) -> DownloadError:
    """所有源都失败时，抛出一个携带完整上下文的异常。"""
    detail = "；".join(session.errors) if session.errors else "未知错误"
    if last_error is not None and is_source_fatal(last_error):
        return last_error if isinstance(last_error, DownloadError) else SourceUnavailable(detail)
    return NetworkError(f"所有下载源均失败：{detail}")


def _ensure_parent_dir(path: str) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)


def _remove_part(request: DownloadRequest) -> None:
    for path in (request.part_path, ranges_mod.state_path(request.part_path)):
        try:
            os.remove(path)
        except OSError:
            pass


def _sleep_interruptible(seconds: float, request: DownloadRequest) -> bool:
    """可被取消打断的等待，返回是否被取消。

    不用 ``time.sleep``：用户点了取消还要干等几秒才响应。
    """
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if request.should_cancel and request.should_cancel():
            return True
        time.sleep(0.05)
    return False
