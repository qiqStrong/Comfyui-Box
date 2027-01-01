"""完整性校验：大小与摘要。

    一句话    校验大小与摘要，保证落盘文件可信
    改这里    新增校验算法，或改「怎么算、怎么比」
    别在这    决定这个文件该不该校验 —— 那是业务的事
    依赖      errors

放在领域层而不是各业务里，是因为「怎么算哈希、算完怎么比」是纯技术问题，
而「这个文件该不该校验」才是业务问题 —— 前者只该有一份实现。

一个刻意的取舍：分片是乱序写入的，拼不出增量哈希，所以只能整读一遍。
129MB 约 0.3 秒，换来的是「绝不放过损坏文件」，值得。
"""

from __future__ import annotations

import hashlib
import os
from typing import Optional

from ..errors import IntegrityError

DEFAULT_HASH_CHUNK = 1024 * 1024


def calculate_sha256(path: str, chunk_size: int = DEFAULT_HASH_CHUNK) -> str:
    """计算文件的 SHA-256 十六进制摘要。

    分块读取而不是一次读进内存：模型文件动辄几个 GB。
    """
    hasher = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(chunk_size), b""):
            hasher.update(block)
    return hasher.hexdigest()


def calculate_md5(path: str, chunk_size: int = DEFAULT_HASH_CHUNK) -> str:
    """计算文件的 MD5 摘要。

    有些源站只给 MD5（比如部分模型仓库的校验文件），所以两种都提供，
    而不是让业务自己拼 hashlib。
    """
    hasher = hashlib.md5()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(chunk_size), b""):
            hasher.update(block)
    return hasher.hexdigest()


def verify_size(path: str, expected_size: int) -> None:
    """校验文件大小。不符则抛 `IntegrityError`。"""
    if expected_size <= 0:
        return
    actual = os.path.getsize(path)
    if actual != expected_size:
        raise IntegrityError(f"文件大小不匹配：期望 {expected_size}，实际 {actual}")


def verify_digest(path: str, expected_digest: str, algorithm: str = "sha256") -> None:
    """校验文件摘要。不符则抛 `IntegrityError`。"""
    if not expected_digest:
        return
    normalized = expected_digest.strip().lower()
    if algorithm == "md5":
        actual = calculate_md5(path).lower()
    else:
        actual = calculate_sha256(path).lower()
    if actual != normalized:
        raise IntegrityError(f"{algorithm.upper()} 校验失败：期望 {normalized[:16]}…，实际 {actual[:16]}…")


def verify_file(
    path: str,
    expected_size: int = 0,
    expected_digest: str = "",
    algorithm: str = "sha256",
) -> Optional[str]:
    """一次性校验大小与摘要，返回实际摘要（没给摘要时返回 None）。

    先查大小再算摘要：大小不符时不必白读一遍几个 GB 的文件。
    摘要只算一遍并回传，避免调用方为了拿摘要再读一遍磁盘。
    """
    verify_size(path, expected_size)
    if not expected_digest:
        return None

    normalized = expected_digest.strip().lower()
    actual = calculate_md5(path).lower() if algorithm == "md5" else calculate_sha256(path).lower()
    if actual != normalized:
        raise IntegrityError(f"{algorithm.upper()} 校验失败：期望 {normalized[:16]}…，实际 {actual[:16]}…")
    return actual
