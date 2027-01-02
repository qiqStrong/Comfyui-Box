"""字节区间模型：分片下载的进度用「已完成区间列表」表达。

    一句话    用区间列表记进度，缺什么补什么；固定 N 段无法表达「部分完成」
    改这里    区间合并 / 切分 / 缺口计算、状态文件的读写与原子替换
    别在这    发起网络请求、决定用几个连接
    依赖      无（纯计算 + JSON 落盘，最内层）

为什么用区间列表而不是固定 N 段：分片数会变（源能力不同、连接数调整、
中途换源），固定分段在「部分完成 + 重新切分」时无法表达已有进度，
只能整份作废。区间模型对任意分布都成立 —— 缺什么补什么。

状态文件与 .part 同目录，写入用 tmp + os.replace 原子替换，
崩溃不会留下半截 JSON 让人误判进度。
"""

from __future__ import annotations

import json
import os
from typing import List, Sequence, Tuple

Range = Tuple[int, int]

STATE_SUFFIX = ".seg.json"


def state_path(part_path: str) -> str:
    """返回与 .part 配套的区间状态文件路径。"""
    return part_path + STATE_SUFFIX


def merge_ranges(ranges: Sequence[Range]) -> List[Range]:
    """合并重叠与相邻区间，返回升序无重叠列表。

    分片是乱序完成的，直接求和会重复计数，必须先归一。
    """
    if not ranges:
        return []
    ordered = sorted(ranges)
    merged: List[Range] = [ordered[0]]
    for start, end in ordered[1:]:
        last_start, last_end = merged[-1]
        if start <= last_end:
            merged[-1] = (last_start, max(last_end, end))
        else:
            merged.append((start, end))
    return merged


def missing_ranges(done: Sequence[Range], total: int) -> List[Range]:
    """算出还没下的区间。`done` 必须已归一（升序无重叠）。"""
    missing: List[Range] = []
    cursor = 0
    for start, end in done:
        if start > cursor:
            missing.append((cursor, start))
        cursor = max(cursor, end)
    if cursor < total:
        missing.append((cursor, total))
    return missing


def split_ranges(ranges: Sequence[Range], connections: int) -> List[Range]:
    """把待下载区间切成至多 `connections` 段，尽量均分。

    切分只决定「这一次怎么并发」，不影响状态文件语义 ——
    下次重切时已完成区间照样有效，这是区间模型相对固定分段的关键好处。
    """
    total_missing = sum(end - start for start, end in ranges)
    if total_missing <= 0:
        return []
    target = max(1, -(-total_missing // max(1, connections)))
    chunks: List[Range] = []
    for start, end in ranges:
        cursor = start
        while cursor < end:
            chunk_end = min(end, cursor + target)
            chunks.append((cursor, chunk_end))
            cursor = chunk_end
    return chunks


def is_valid_range(start: int, end: int, total: int) -> bool:
    """单个区间是否落在文件范围内。"""
    return 0 <= start < end <= total


def load_completed_ranges(part_path: str, total_size: int) -> List[Range]:
    """读取已完成区间；状态缺失、损坏或与当前文件不符时返回空列表。

    宁可重下也不错下：任何一处对不上都整份作废，由调用方重建文件。
    校验比「只看起点终点在范围内」更严 —— 区间越界或重叠都会让续传写错位置。
    """
    try:
        with open(state_path(part_path), "r", encoding="utf-8") as handle:
            state = json.load(handle)
    except (OSError, ValueError):
        return []

    if not isinstance(state, dict) or state.get("total") != total_size:
        return []

    raw_ranges = state.get("ranges")
    if not isinstance(raw_ranges, list):
        return []

    parsed: List[Range] = []
    for item in raw_ranges:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            return []
        try:
            start, end = int(item[0]), int(item[1])
        except (TypeError, ValueError):
            return []
        if not is_valid_range(start, end, total_size):
            return []
        parsed.append((start, end))

    merged = merge_ranges(parsed)
    if sum(end - start for start, end in merged) > total_size:
        return []
    return merged


def save_completed_ranges(part_path: str, total_size: int, ranges: Sequence[Range]) -> None:
    """原子写入已完成区间。写失败不抛 —— 状态丢失只影响续传，不该让下载崩掉。"""
    tmp_path = state_path(part_path) + ".tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(
                {"total": total_size, "ranges": [list(item) for item in merge_ranges(ranges)]},
                handle,
            )
        os.replace(tmp_path, state_path(part_path))
    except OSError:
        _remove_quietly(tmp_path)


def clear_state(part_path: str) -> None:
    """删除区间状态文件（下载完成或需要作废进度时调用）。"""
    _remove_quietly(state_path(part_path))


def has_state(part_path: str) -> bool:
    """是否存在区间状态文件。

    单连接续传前必须查这个：分片会预分配整文件并乱序写入，
    带空洞的文件大小不能当连续前缀用，否则会把残缺文件当成下完了。
    """
    return os.path.exists(state_path(part_path))


def _remove_quietly(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass
