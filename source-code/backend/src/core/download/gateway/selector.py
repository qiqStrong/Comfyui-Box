"""多源测速选路：并发探测候选源，按「能不能分段 + 大小对不对 + 快不快」排序。

    一句话    并发探测所有候选源，按「能力 → 吞吐 → 延迟」排序
    改这里    探测方式、抽样测速、排序依据
    别在这    真正下载文件、决定失败后换不换源
    依赖      transport（同层）/ entity.source / defaults

为什么需要它：30GB 的模型选错源的代价是几个小时。原先引擎按 `sources` 顺序
逐个试，等第一个源失败才换下一个 —— 那个源可能只是慢，并不是坏，
于是用户盯着 200KB/s 跑三小时，而旁边就有一个能跑满带宽的镜像。

排序依据（照搬 llama-manager `choose_source` 的判定，理由是它经过实战）：

1. **能力优先**：支持 Range 且大小与预期一致的排最前。只看延迟不看能力，
   会选出一个「延迟很低但不支持分段」的源，实际吞吐反而更差。
2. **吞吐其次**：抽样下载一小段测实际速度。延迟低不代表带宽够 ——
   镜像站常见「握手快、传输慢」。
3. **延迟兜底**：不做抽样时退化为按探测延迟排序。

并发探测而不是串行：候选源通常 3 个以内，并发只多开两条连接，
却能把选路时间从「三个源延迟之和」压到「最慢那个源的延迟」。
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import requests

from . import transport
from ..defaults import DEFAULT_TIMEOUT, PROBE_SAMPLE_BYTES
from ..entity.source import Source


@dataclass(frozen=True)
class SourceProbe:
    """单个候选源的探测结果。

    Attributes:
        source: 被探测的源。
        ok: 探测是否成功。失败的源不参与排序，但错误会汇总给调用方。
        supports_range: 是否支持 Range 分段。
        total_size: 探测到的文件大小，0 表示未知。
        latency: 探测往返耗时（秒）。
        throughput: 抽样测得的吞吐（字节/秒），0 表示没做抽样。
        error: 失败原因（成功时为空）。
    """

    source: Source
    ok: bool
    supports_range: bool = False
    total_size: int = 0
    latency: float = 0.0
    throughput: float = 0.0
    error: str = ""

    def rank_key(self, expected_size: int) -> Tuple[int, float, float]:
        """排序键：能力等级升序，吞吐降序，延迟升序。

        能力等级：
        - 0 = 支持分段且大小一致（理想）
        - 1 = 大小一致但不支持分段
        - 2 = 支持分段但大小对不上
        - 3 = 两者都不行
        """
        size_ok = expected_size <= 0 or self.total_size <= 0 or self.total_size == expected_size
        if self.supports_range and size_ok:
            tier = 0
        elif size_ok:
            tier = 1
        elif self.supports_range:
            tier = 2
        else:
            tier = 3
        return (tier, -self.throughput, self.latency)


def rank_sources(
    probes: Sequence[SourceProbe],
    expected_size: int = 0,
) -> List[Source]:
    """按探测结果排出尝试顺序，失败的源排到最后（保留作兜底）。"""
    usable = sorted(
        (item for item in probes if item.ok),
        key=lambda item: item.rank_key(expected_size),
    )
    failed = [item.source for item in probes if not item.ok]
    return [item.source for item in usable] + failed


def probe_all(
    sources: Sequence[Source],
    *,
    headers_for: Optional[Callable[[Source], Dict[str, str]]] = None,
    proxies: Optional[Dict[str, str]] = None,
    timeout: tuple = DEFAULT_TIMEOUT,
    expected_size: int = 0,
    sample_bytes: int = 0,
) -> List[SourceProbe]:
    """并发探测所有候选源，返回与入参同序的结果列表。

    Args:
        headers_for: 按源构造请求头（凭据注入要按源判断，不能共用一份）。
        sample_bytes: 大于 0 时额外抽样下载这么多字节测吞吐。
            30GB 场景建议开（几千字节就够区分快慢），小文件不值得。
    """
    results: List[Optional[SourceProbe]] = [None] * len(sources)

    def worker(index: int, source: Source) -> None:
        results[index] = _probe_one(
            source, headers_for, proxies, timeout, expected_size, sample_bytes
        )

    threads = [
        threading.Thread(target=worker, args=(index, source), name=f"dl-probe-{index}", daemon=True)
        for index, source in enumerate(sources)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    return [item for item in results if item is not None]


def _probe_one(
    source: Source,
    headers_for: Optional[Callable[[Source], Dict[str, str]]],
    proxies: Optional[Dict[str, str]],
    timeout: tuple,
    expected_size: int,
    sample_bytes: int,
) -> SourceProbe:
    """探测单个源：能力 + 延迟，可选抽样测吞吐。"""
    headers = headers_for(source) if headers_for else dict(source.headers)
    started = time.monotonic()
    try:
        capability = transport.probe_source(source.url, headers, proxies, timeout)
    except Exception as error:  # 探测是 optimization，任何异常都不该炸掉选路
        return SourceProbe(source=source, ok=False, error=str(error))
    latency = time.monotonic() - started

    throughput = 0.0
    if sample_bytes > 0 and capability.supports_range:
        throughput = _sample_throughput(source.url, headers, proxies, timeout, sample_bytes)

    return SourceProbe(
        source=source,
        ok=True,
        supports_range=capability.supports_range,
        total_size=capability.total_size or expected_size,
        latency=latency,
        throughput=throughput,
    )


def _sample_throughput(
    url: str,
    headers: Dict[str, str],
    proxies: Optional[Dict[str, str]],
    timeout: tuple,
    sample_bytes: int,
) -> float:
    """抽样下载开头一小段，返回吞吐（字节/秒）。失败返回 0。"""
    request_headers = dict(headers)
    request_headers["Range"] = f"bytes=0-{sample_bytes - 1}"
    started = time.monotonic()
    try:
        with requests.get(
            url, headers=request_headers, stream=True, timeout=timeout,
            proxies=proxies, allow_redirects=True,
        ) as response:
            if response.status_code not in (200, 206):
                return 0.0
            received = 0
            for chunk in response.iter_content(chunk_size=16384):
                received += len(chunk)
                if received >= sample_bytes:
                    break
    except (requests.RequestException, OSError):
        return 0.0

    elapsed = time.monotonic() - started
    if received <= 0:
        return 0.0
    # elapsed 可能为 0（本地/内存源快到 monotonic 分辨率都测不出），
    # 此时吞吐是无穷大，绝不能返回 0 —— 那会把最快的源排到最后。
    return received / max(elapsed, 1e-6)


def describe_probes(probes: Sequence[SourceProbe]) -> str:
    """把探测结果写成一行日志，便于排查「为什么选了这个源」。"""
    parts = []
    for item in probes:
        name = item.source.label or item.source.url
        if not item.ok:
            parts.append(f"{name}=失败({item.error})")
            continue
        speed = f"{item.throughput / 1024 / 1024:.1f}MB/s" if item.throughput else "未抽样"
        parts.append(
            f"{name}={'分段' if item.supports_range else '单连接'}"
            f"/{item.latency * 1000:.0f}ms/{speed}"
        )
    return "，".join(parts)


__all__ = [
    "SourceProbe",
    "probe_all",
    "rank_sources",
    "describe_probes",
    "PROBE_SAMPLE_BYTES",
]
