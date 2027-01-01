"""下载领域：Box 的一等业务领域（DDD domain 层）。

    一句话    整个 Box 只有一个下载入口 download(request)，业务差异全在请求字段里
    改这里    只改导出清单；逻辑改动请去对应文件（先查下面那张表）
    别在这    写任何下载逻辑 —— 这个文件只做门面
    依赖      全部子模块

我要改 X → 打开哪个文件（先查这张表，别逐个文件翻）：

| 我要改的东西 | 文件 |
| --- | --- |
| 分片策略 / 重试退避 / fsync 节奏 / 断点续传 | gateway/transport.py |
| 多源测速与排序 | gateway/selector.py |
| HF / ModelScope 的 URL 与 token 边界 | gateway/sites.py |
| 进度区间模型与状态文件 | repository/progress.py |
| 半成品元数据与版本指纹 | repository/metadata.py |
| 业务差异（新增一种下载需求） | entity/request.py 加字段，不加方法 |
| 候选源数据结构、凭据能发给谁 | entity/source.py |
| 任务字段、状态取值、落盘脱敏 | entity/task.py |
| 整体流程编排、换源、磁盘空间检查 | service/engine.py |
| 任务队列、暂停 / 继续 / 取消 / 重试 | service/queue.py |
| 大小与哈希校验 | service/verify.py |
| 失败语义（可重试 / 可换源 / 不可恢复） | errors.py |
| 默认块大小 / 超时 / 连接数 / 落盘间隔 | defaults.py |

目录即角色（DDD）：

::

    entity/       实体与值对象 —— 业务差异全在字段里，不产生新方法
    service/      领域服务 —— 用例编排，唯一知道 Box 的一层
    repository/   仓储 —— 进度与元数据落盘（即三层架构里的 dao）
    gateway/      网关 —— 一切对外发请求的地方
    errors.py     横切 —— 异常语义，决定调用方下一步该做什么
    defaults.py   横切 —— 全领域唯一的默认值来源

依赖规则（可用脚本检查）：**只有 service/ 能 import Box 模块**；
entity / repository / gateway 零 Box 依赖，可脱离整个应用单独测试。
service 依赖内层，内层不依赖 service。

**业务差异只体现为 `DownloadRequest` 的字段取值，不产生新函数。**
所以没有 ``download_update()`` / ``download_tela()`` / ``download_model()``。

典型用法::

    from backend.src.core.download import DownloadRequest, Source, download

    result = download(DownloadRequest(
        sources=[Source(url=mirror_url, label="镜像"), Source(url=official_url, label="官方")],
        destination="/path/to/file.zip",
        expected_size=123456,
        expected_digest="abc...",
        connections=4,
        on_progress=lambda done, total: print(done, total),
    ))
"""

from .entity.request import (
    DEFAULT_META_SUFFIX,
    DEFAULT_PART_SUFFIX,
    DownloadRequest,
    DownloadResult,
    DownloadSession,
    PartialInfo,
    RetryPolicy,
)
from .entity.source import CredentialScope, Source, dedupe_sources, order_sources
from .entity.task import (
    STATE_CANCELLED,
    STATE_DONE,
    STATE_DOWNLOADING,
    STATE_ERROR,
    STATE_PAUSED,
    STATE_QUEUED,
    TaskSpec,
    TaskState,
)
from .errors import (
    AuthRequired,
    DownloadCancelled,
    DownloadError,
    IncompleteDownload,
    InsufficientSpace,
    IntegrityError,
    NetworkError,
    RangeNotSupported,
    RateLimited,
    SourceUnavailable,
    describe_for_user,
    is_retryable,
    is_source_fatal,
    is_unrecoverable,
    retry_delay,
)
from .gateway.selector import SourceProbe, describe_probes, probe_all, rank_sources
from .gateway.sites import (
    SITE_HF_MIRROR,
    SITE_HUGGINGFACE,
    SITE_MODELSCOPE,
    SITES,
    SiteSpec,
    build_sources,
    build_url,
    official_hosts,
)
from .repository.metadata import clear_metadata, load_metadata, save_metadata
from .service.engine import discard_partial, download, inspect_partial
from .service.queue import DownloadQueue
from .service.verify import calculate_md5, calculate_sha256

__all__ = [
    # 主入口
    "download",
    "inspect_partial",
    "discard_partial",
    # 请求与结果
    "DownloadRequest",
    "DownloadResult",
    "DownloadSession",
    "PartialInfo",
    "RetryPolicy",
    "DEFAULT_PART_SUFFIX",
    "DEFAULT_META_SUFFIX",
    # 源
    "Source",
    "CredentialScope",
    "order_sources",
    "dedupe_sources",
    # 测速选路
    "SourceProbe",
    "probe_all",
    "rank_sources",
    "describe_probes",
    # 模型站点
    "SiteSpec",
    "SITES",
    "SITE_HF_MIRROR",
    "SITE_HUGGINGFACE",
    "SITE_MODELSCOPE",
    "build_url",
    "build_sources",
    "official_hosts",
    # 任务队列
    "DownloadQueue",
    "TaskSpec",
    "TaskState",
    "STATE_QUEUED",
    "STATE_DOWNLOADING",
    "STATE_PAUSED",
    "STATE_DONE",
    "STATE_ERROR",
    "STATE_CANCELLED",
    # 异常
    "DownloadError",
    "DownloadCancelled",
    "IncompleteDownload",
    "NetworkError",
    "RateLimited",
    "RangeNotSupported",
    "AuthRequired",
    "SourceUnavailable",
    "IntegrityError",
    "InsufficientSpace",
    # 校验与元数据（业务侧不必钻进子包）
    "calculate_sha256",
    "calculate_md5",
    "load_metadata",
    "save_metadata",
    "clear_metadata",
    # 异常判定与翻译
    "is_retryable",
    "is_source_fatal",
    "is_unrecoverable",
    "describe_for_user",
    "retry_delay",
]
