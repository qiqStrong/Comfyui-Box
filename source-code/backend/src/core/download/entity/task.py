"""下载任务实体：可序列化的任务声明与运行态。

    一句话    任务是什么（TaskSpec）与任务现在怎样（TaskState），纯数据
    改这里    任务字段、状态取值、落盘时的脱敏规则
    别在这    调度与并发控制 —— 那是 service/queue.py
    依赖      request / source / defaults

为什么和调度代码分开：实体是纯数据，可以单独序列化、单独测试；
调度逻辑会一直改，实体一旦被埋进调度类里就很难单独复用。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Callable, Dict, List, Optional

from ..defaults import DEFAULT_CONNECTIONS
from .request import DownloadRequest, RetryPolicy
from .source import Source

# 任务状态
STATE_QUEUED = "queued"
STATE_DOWNLOADING = "downloading"
STATE_PAUSED = "paused"
STATE_DONE = "done"
STATE_ERROR = "error"
STATE_CANCELLED = "cancelled"

ACTIVE_STATES = (STATE_QUEUED, STATE_DOWNLOADING)
# 重启后需要转成 paused 的状态：它们当时正在跑
INTERRUPTED_STATES = (STATE_QUEUED, STATE_DOWNLOADING)

# 落盘时必须抹掉的请求头。token 写进 JSON 等于泄露。
REDACTED_HEADERS = frozenset({"authorization", "cookie", "x-api-key", "proxy-authorization"})


@dataclass
class TaskSpec:
    """可序列化的任务声明。

    Attributes:
        id: 任务唯一标识。
        sources: 候选源，每项含 url / label / headers / requires_auth。
        destination: 最终落盘路径。
        label: 给用户看的任务名。
    """

    id: str
    sources: List[Dict[str, object]]
    destination: str
    label: str = ""
    expected_size: int = 0
    expected_digest: str = ""
    digest_algorithm: str = "sha256"
    connections: int = DEFAULT_CONNECTIONS
    allow_segments: bool = True
    resume: bool = True
    reuse_existing: bool = True
    check_disk_space: bool = True
    auto_route: bool = False
    probe_sample_bytes: int = 0
    part_suffix: str = ".downloading"
    meta_suffix: str = ".meta"
    allowed_hosts: List[str] = field(default_factory=list)
    fingerprint: Dict[str, str] = field(default_factory=dict)
    max_attempts: int = 3
    max_source_switches: int = 2

    def to_json(self) -> Dict[str, object]:
        """转成可安全落盘的字典（凭据头已抹掉）。"""
        data = asdict(self)
        data["sources"] = [_redact_source(item) for item in self.sources]
        return data

    @classmethod
    def from_json(cls, data: Dict[str, object]) -> "TaskSpec":
        """从落盘字典还原；缺字段用默认值，不因版本差异整体失败。"""
        known = {item for item in cls.__dataclass_fields__}
        return cls(**{key: value for key, value in data.items() if key in known})

    def to_request(
        self,
        credentials: Optional[Dict[str, str]] = None,
        on_progress: Optional[Callable[[int, int], None]] = None,
        should_cancel: Optional[Callable[[], bool]] = None,
    ) -> DownloadRequest:
        """组装成引擎能吃的请求。"""
        return DownloadRequest(
            sources=[
                Source(
                    url=str(item.get("url", "")),
                    headers=dict(item.get("headers") or {}),
                    label=str(item.get("label", "")),
                    requires_auth=bool(item.get("requires_auth", False)),
                )
                for item in self.sources
            ],
            destination=self.destination,
            expected_size=self.expected_size,
            expected_digest=self.expected_digest,
            digest_algorithm=self.digest_algorithm,
            connections=self.connections,
            allow_segments=self.allow_segments,
            resume=self.resume,
            reuse_existing=self.reuse_existing,
            check_disk_space=self.check_disk_space,
            auto_route=self.auto_route,
            probe_sample_bytes=self.probe_sample_bytes,
            part_suffix=self.part_suffix,
            meta_suffix=self.meta_suffix,
            allowed_hosts=tuple(self.allowed_hosts),
            fingerprint=dict(self.fingerprint),
            retry=RetryPolicy(self.max_attempts, self.max_source_switches),
            credentials=credentials,
            on_progress=on_progress,
            should_cancel=should_cancel,
            label=self.label,
        )


@dataclass
class TaskState:
    """任务运行态（可变，不落盘的部分由队列维护）。"""

    state: str = STATE_QUEUED
    done: int = 0
    total: int = 0
    speed: float = 0.0
    error: str = ""
    note: str = "排队中"
    source_label: str = ""
    created_at: float = 0.0
    updated_at: float = 0.0
    finished_at: float = 0.0

    def to_json(self) -> Dict[str, object]:
        return asdict(self)


def _redact_source(item: Dict[str, object]) -> Dict[str, object]:
    """抹掉源里的敏感请求头，只保留结构信息。"""
    headers = {
        key: value for key, value in (item.get("headers") or {}).items()
        if key.lower() not in REDACTED_HEADERS
    }
    return {
        "url": item.get("url", ""),
        "label": item.get("label", ""),
        "headers": headers,
        "requires_auth": item.get("requires_auth", False),
    }


__all__ = [
    "TaskSpec",
    "TaskState",
    "STATE_QUEUED",
    "STATE_DOWNLOADING",
    "STATE_PAUSED",
    "STATE_DONE",
    "STATE_ERROR",
    "STATE_CANCELLED",
    "ACTIVE_STATES",
    "INTERRUPTED_STATES",
    "REDACTED_HEADERS",
]
