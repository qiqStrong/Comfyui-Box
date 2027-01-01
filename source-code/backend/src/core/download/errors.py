"""下载领域的异常体系。

    一句话    用异常类型告诉调用方「下一步该做什么」，而不是「哪个环节炸了」
    改这里    新增一种失败语义，或调整「可重试 / 可换源 / 不可恢复」的判定
    别在这    写日志文案、拼给用户看的话（那是 describe_for_user 的事）
    依赖      无

为什么按「调用方下一步该做什么」分层，而不是按「哪个环节炸了」分层：
引擎和未来的队列层都要靠异常语义做决策 —— 可续传的不能当失败重下，
要授权的重试也没用，用户主动停的不该显示成错误。语义混在一起，
每个调用方都得自己重新判断一遍。

分层与决策的对应关系：

| 异常 | 引擎/队列该怎么做 |
| --- | --- |
| `DownloadCancelled` | 用户意图，停止且不算失败 |
| `IncompleteDownload` | 已落盘字节有效，可续传 |
| `NetworkError` | 可自动重试 / 换源 |
| `RateLimited` | 退避后重试，别放大请求 |
| `RangeNotSupported` | 退回单连接，不是错误 |
| `AuthRequired` | 重试无用，要用户补凭据 |
| `IntegrityError` | 文件不可信，必须丢弃重下 |
| `SourceUnavailable` | 这个源不行，换下一个 |
| `InsufficientSpace` | 磁盘放不下，要用户腾空间（换源无用） |
"""

from __future__ import annotations

from typing import Optional


class DownloadError(Exception):
    """下载领域所有异常的基类。"""


class DownloadCancelled(DownloadError):
    """用户主动取消。已落盘字节保留，可续传；界面不应显示为失败。"""


class IncompleteDownload(DownloadError):
    """连接提前结束，文件没下完。

    携带 ``done`` / ``total`` 是为了让调用方能续传而不是从头再来 ——
    一次网络抖动不该让几百 MB 白下。
    """

    def __init__(self, message: str, done: int = 0, total: int = 0) -> None:
        super().__init__(message)
        self.done = done
        self.total = total


class NetworkError(DownloadError):
    """网络层失败（超时、连接中断、代理错误）。可自动重试或换源。"""


class RateLimited(DownloadError):
    """源限流（HTTP 429）。应退避后重试，不要立刻重发放大请求。"""

    def __init__(self, message: str, retry_after: float = 0.0) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class RangeNotSupported(DownloadError):
    """源忽略了 Range 请求（返回 200 整文件）。这不是失败，调用方应退回单连接。"""


class AuthRequired(DownloadError):
    """源要求授权（HTTP 401/403）。自动重试无意义，需要用户补凭据。"""

    def __init__(self, message: str, status_code: int = 0) -> None:
        super().__init__(message)
        self.status_code = status_code


class SourceUnavailable(DownloadError):
    """当前源不可用（HTTP 4xx/5xx，或地址不合法）。应换下一个候选源。"""

    def __init__(self, message: str, status_code: int = 0) -> None:
        super().__init__(message)
        self.status_code = status_code


class IntegrityError(DownloadError):
    """大小或摘要校验不通过。文件不可信，必须丢弃重下，不能续传。"""


class InsufficientSpace(DownloadError):
    """磁盘空间放不下这个文件。

    与「网络失败」严格区分：换源、重试都毫无意义，必须让用户腾出空间。
    携带 ``required`` / ``available`` 是为了让界面能直接告诉用户「还差多少」，
    而不是丢一句「下载失败」让人自己猜。

    为什么不放在传输层而放在异常层：预分配整文件发生在 `fetch_segmented`，
    而判断「够不够放」需要知道目标目录 —— 这是编排层的职责。
    """

    def __init__(self, message: str, required: int = 0, available: int = 0) -> None:
        super().__init__(message)
        self.required = required
        self.available = available


def is_retryable(error: BaseException) -> bool:
    """判断异常是否值得在同一个源上自动重试。

    放在这里而不是引擎里，是为了让队列层将来能复用同一套判断，
    避免「引擎觉得能重试、队列觉得不能」这种分裂。
    """
    return isinstance(error, (NetworkError, RateLimited, IncompleteDownload))


def is_source_fatal(error: BaseException) -> bool:
    """判断异常是否意味着「这个源不行，换下一个」。

    与 `is_retryable` 刻意分开：一个源限流时换源通常更有效，
    而授权失败换源也没用，得先问用户。
    """
    return isinstance(error, (SourceUnavailable, AuthRequired))


def is_unrecoverable(error: BaseException) -> bool:
    """判断异常是否「做什么都没用，必须立刻告诉用户」。

    校验失败与空间不足都属于这一类：换源只会拿到同一个坏文件 / 再撞一次满盘，
    白白再下几百 MB 甚至几小时。引擎遇到它们必须立刻抛，不进入换源循环。
    """
    return isinstance(error, (IntegrityError, InsufficientSpace))


def describe_for_user(error: BaseException) -> str:
    """把异常翻译成给用户看的一句话。

    界面不该出现「HTTPError 429」这种字样 —— 用户要知道的是
    「被限流了，等一下再试」还是「要先去授权」。
    """
    if isinstance(error, RateLimited):
        return "下载源限流（共享出口请求过多），请稍后重试或切换下载源"
    if isinstance(error, AuthRequired):
        return "该资源需要授权访问，请先在源站完成授权后重试"
    if isinstance(error, NetworkError):
        return "网络连接失败，请检查网络或代理设置后重试"
    if isinstance(error, IntegrityError):
        return "文件校验失败，下载内容与预期不符，已丢弃"
    if isinstance(error, InsufficientSpace):
        return f"磁盘空间不足：需要 {_format_gb(error.required)}，可用 {_format_gb(error.available)}"
    if isinstance(error, DownloadCancelled):
        return "下载已取消"
    if isinstance(error, IncompleteDownload):
        return "下载中断，已保留进度，可继续下载"
    if isinstance(error, SourceUnavailable):
        return f"下载源不可用：{error}"
    return f"下载失败：{error}"


def retry_delay(error: BaseException, attempt: int) -> float:
    """计算重试前该等多久（秒）。

    429 尊重服务端的 ``Retry-After``；其余按尝试次数线性退避并封顶，
    避免把一个已经失败的源打得更狠。
    """
    if isinstance(error, RateLimited) and error.retry_after > 0:
        return min(error.retry_after, 30.0)
    return min(1.0 * max(attempt, 1), 5.0)


def status_code_of(error: BaseException) -> Optional[int]:
    """取出异常携带的 HTTP 状态码（没有则返回 None），供日志与界面使用。"""
    return getattr(error, "status_code", None)


def _format_gb(byte_count: int) -> str:
    """把字节数格式化成用户看得懂的单位。

    空间不足要报得具体 —— 「需要 100 GB，可用 80 GB」远比
    「需要 107374182400 字节」有用。
    """
    size = float(byte_count)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(size) < 1024.0 or unit == "TB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{size:.1f} TB"
