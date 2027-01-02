"""下载元数据持久化。

    一句话    记下「这个半成品是谁的、下了多少」，并判断它还认不认
    改这里    元数据字段、身份指纹（fingerprint）的比对规则
    别在这    记区间进度 —— 那是 ranges 的状态文件
    依赖      entity.request

为什么需要它：分片下载会**预分配整文件**（``truncate`` 到总大小），
所以 ``os.path.getsize()`` 不等于「已下多少」。不记元数据的话，
续传界面会显示 100%，用户以为下完了。

元数据还负责「这个半成品还认不认」—— 源文件换了版本或哈希，
旧进度必须作废，否则会拼出一个新旧混合的坏文件。
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

from ..entity.request import PartialInfo


def save_metadata(meta_path: str, metadata: Dict[str, Any]) -> bool:
    """原子写入元数据。写失败返回 False，不抛 —— 元数据丢失只影响续传体验。"""
    tmp_path = meta_path + ".tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(metadata, handle, ensure_ascii=False, indent=2)
        os.replace(tmp_path, meta_path)
        return True
    except (OSError, TypeError, ValueError):
        _remove_quietly(tmp_path)
        return False


def load_metadata(meta_path: str) -> Optional[Dict[str, Any]]:
    """读取元数据；缺失或损坏返回 None。"""
    try:
        with open(meta_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def clear_metadata(meta_path: str) -> None:
    """删除元数据文件。"""
    _remove_quietly(meta_path)


def is_resumable(metadata: Optional[Dict[str, Any]], expected: Dict[str, Any]) -> bool:
    """判断已有进度是否仍然有效。

    比对的是**身份字段**（版本、摘要、大小），不是时间 ——
    只要还是同一个文件，隔多久都该能续；换了文件，多新都得作废。
    """
    if not metadata:
        return False
    for key, value in expected.items():
        if value in (None, "", 0):
            continue
        if metadata.get(key) != value:
            return False
    return True


def read_partial_info(
    part_path: str,
    meta_path: str,
    expected: Dict[str, Any],
) -> PartialInfo:
    """读取未完成下载的进度快照。"""
    if not os.path.exists(part_path):
        return PartialInfo()

    metadata = load_metadata(meta_path)
    if not metadata:
        # 有 .part 但没有元数据：无法确认它属于哪个版本，按不可续传处理。
        return PartialInfo(has_partial=True, part_path=part_path, is_resumable=False)

    file_size = os.path.getsize(part_path)
    recorded = metadata.get("downloaded_size")
    # 分片预分配后文件大小 == 总大小，但实际只下了一部分，必须以元数据为准。
    downloaded = recorded if isinstance(recorded, int) and 0 <= recorded < file_size else file_size
    total = int(metadata.get("expected_size") or 0)
    percentage = int(downloaded * 100 / total) if total > 0 else 0

    return PartialInfo(
        has_partial=True,
        part_path=part_path,
        downloaded=downloaded,
        total=total,
        percentage=min(100, percentage),
        is_resumable=is_resumable(metadata, expected),
    )


def _remove_quietly(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass
