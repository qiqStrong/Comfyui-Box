"""下载请求模型：业务差异的表达方式。

    一句话    业务差异全部表达为这里的字段，不产生新函数
    改这里    业务需要一种新的下载差异 → 加字段，不加方法
    别在这    写下载逻辑、拼 URL、做校验
    依赖      source / defaults

这是整个领域的核心设计约束：**各业务的区别只体现为这里的字段取值，
不体现为新的函数或方法。**

所以不会有 ``download_update()`` / ``download_tela()`` / ``download_model()``
这种按「长相」分出来的方法 —— 那会让同一套传输逻辑被复制多份，
日后修一个续传 bug 要改四处。也不会有一个带二十个 if 的超级方法 ——
差异是数据，引擎按数据分支，逻辑本身保持短小。

对照表（业务差异 → 字段）：

| 业务 | 差异 | 字段取值 |
| --- | --- | --- |
| Box 自更新 | 多镜像候选、私有库凭据 | `sources` 多个 + `credentials` |
| tela 安装 | 只信任 GitHub 官方域 | `sources` 单个 + `allowed_hosts` |
| MinGit | 大文件续传 | `resume=True` |
| 模型下载 | 多源、分片数高 | `connections=8` |
| 小图片 | 不值得分片 | `connections=1` |
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence

from ..defaults import DEFAULT_CHUNK_SIZE, DEFAULT_CONNECTIONS, DEFAULT_TIMEOUT
from .source import Source

# 落盘布局默认值
DEFAULT_PART_SUFFIX = ".downloading"
DEFAULT_META_SUFFIX = ".meta"


@dataclass(frozen=True)
class RetryPolicy:
    """重试策略。

    Attributes:
        max_attempts: 单个源最多尝试几次（含首次）。
        max_source_switches: 最多换几个源。0 表示只用第一个源。
    """

    max_attempts: int = 3
    max_source_switches: int = 2


@dataclass(frozen=True)
class DownloadRequest:
    """一次下载请求。

    刻意做成不可变数据类：请求是「要什么」的声明，
    「怎么做」全在引擎里，两者不混。

    Attributes:
        sources: 候选源，按优先级排列，第一个失败自动换下一个。
        destination: 最终落盘路径（完整文件路径）。
        expected_size: 预期大小（字节），0 表示未知。
        expected_digest: 预期摘要，空表示不校验。
        digest_algorithm: 摘要算法，``sha256`` 或 ``md5``。
        connections: 分片并发数。1 表示强制单连接（适合小文件）。
        chunk_size: 单次读写块大小。
        timeout: (连接超时, 读取超时)。
        resume: 是否启用断点续传。
        allow_segments: 是否允许分片。False 时即使源支持也走单连接。
        reuse_existing: 目标文件已存在且校验通过时是否直接复用。
        credentials: 凭据请求头（如 Authorization），按 `CredentialScope` 决定发给谁。
        allowed_hosts: 允许携带凭据的主机白名单。
        retry: 重试策略。
        part_suffix: 未完成文件的扩展名。
        meta_suffix: 下载元数据文件扩展名。
        user_agent: 请求 UA。
        verify_tls: 是否校验 TLS 证书。
        proxies: 代理配置。
        on_progress: 进度回调 ``(已下, 总数)``。
        should_cancel: 取消判断，返回 True 即中止。
        label: 给日志用的任务名。
        fingerprint: 身份指纹，用于判断已有半成品是否仍然有效。
            键值由业务给（例如 ``{"version": "v1.0.29"}``），
            续传前逐项比对，任何一项对不上就作废重下。
            这是通用机制，不是更新包专属。
        check_disk_space: 是否在下载前检查磁盘空间。
            默认开启 —— 预分配整文件后空间不足会在中途失败，
            报出来的却是「网络错误」，用户会被误导。
            只有在明确知道落盘位置是网络盘/配额盘时可关掉。
        auto_route: 是否先并发测速再决定从哪个源下。
            多候选源时开启：30GB 选错源的代价是几个小时，而测速只花几百毫秒。
            单源时无意义，引擎会自动跳过。
        probe_sample_bytes: 测速抽样字节数。0 表示只按延迟排序，不测吞吐。
    """

    sources: Sequence[Source]
    destination: str

    expected_size: int = 0
    expected_digest: str = ""
    digest_algorithm: str = "sha256"

    connections: int = DEFAULT_CONNECTIONS
    chunk_size: int = DEFAULT_CHUNK_SIZE
    timeout: tuple = DEFAULT_TIMEOUT

    resume: bool = True
    allow_segments: bool = True
    reuse_existing: bool = True

    credentials: Optional[Dict[str, str]] = None
    allowed_hosts: Sequence[str] = field(default_factory=tuple)

    retry: RetryPolicy = field(default_factory=RetryPolicy)

    part_suffix: str = DEFAULT_PART_SUFFIX
    meta_suffix: str = DEFAULT_META_SUFFIX
    user_agent: str = "Comfyui-Box"
    verify_tls: bool = True
    proxies: Optional[Dict[str, str]] = None

    on_progress: Optional[Callable[[int, int], None]] = None
    should_cancel: Optional[Callable[[], bool]] = None
    label: str = ""
    fingerprint: Dict[str, str] = field(default_factory=dict)
    check_disk_space: bool = True
    auto_route: bool = False
    probe_sample_bytes: int = 0

    def __post_init__(self) -> None:
        if not self.sources:
            raise ValueError("至少需要一个下载源")
        if not self.destination:
            raise ValueError("必须指定落盘路径")

    @property
    def part_path(self) -> str:
        """未完成文件路径。"""
        return self.destination + self.part_suffix

    @property
    def meta_path(self) -> str:
        """下载元数据文件路径。

        刻意挂在 destination 上而不是 part 上：元数据描述的是「目标文件」，
        不是「临时文件」。这样也与更新包历史布局 ``{filename}.meta`` 保持一致，
        升级后用户已有的半成品下载仍能续传。
        """
        return self.destination + self.meta_suffix

    @property
    def primary_source(self) -> Source:
        """第一个候选源。"""
        return self.sources[0]

    def effective_connections(self) -> int:
        """实际生效的分片数。"""
        if not self.allow_segments:
            return 1
        return max(1, self.connections)


@dataclass(frozen=True)
class DownloadResult:
    """下载结果。

    Attributes:
        path: 最终文件路径。
        size: 文件实际大小。
        digest: 实际摘要（没要求校验时为空）。
        resumed: 是否从断点续传。
        from_existing: 是否直接复用了已存在的文件。
        source_label: 实际成功的源。
        used_segments: 是否走了分片并发。
        attempts: 总尝试次数。
    """

    path: str
    size: int
    digest: str = ""
    resumed: bool = False
    from_existing: bool = False
    source_label: str = ""
    used_segments: bool = False
    attempts: int = 1


@dataclass(frozen=True)
class PartialInfo:
    """未完成下载的进度快照。

    供界面显示「已下 37%，可继续」用。``downloaded`` 取自元数据而非文件大小 ——
    分片会预分配整文件，直接读大小会显示成 100%。
    """

    has_partial: bool = False
    part_path: str = ""
    downloaded: int = 0
    total: int = 0
    percentage: int = 0
    is_resumable: bool = False

    def to_dict(self) -> Dict[str, object]:
        """转成桥接层可直接回传前端的字典。"""
        return {
            "has_partial": self.has_partial,
            "part_path": self.part_path,
            "downloaded_size": self.downloaded,
            "total_size": self.total,
            "percentage": self.percentage,
            "is_resumable": self.is_resumable,
        }


@dataclass
class DownloadSession:
    """一次下载的可变运行态。

    与不可变的 `DownloadRequest` 分开：请求是声明，会话是过程。
    引擎内部用，调用方一般只读 `DownloadResult`。
    """

    request: DownloadRequest
    attempts: int = 0
    source_index: int = 0
    used_segments: bool = False
    resumed: bool = False
    errors: List[str] = field(default_factory=list)
