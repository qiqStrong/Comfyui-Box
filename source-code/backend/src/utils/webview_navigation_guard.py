"""
WebView2 导航结果记录

为什么需要这个模块：
健康检查只能看到「10 秒内没有收到前端心跳」这一条现象，看不到原因。
2026-12-08 排查一次白屏，现象是窗口存在、端口在听、日志无异常，
但任何文档（包括 data: URL）的 NavigationCompleted 都是
``WebErrorStatus=ConnectionAborted`` —— 渲染进程根本没起来。
这条信息当时只存在于 pywebview 内部，日志里一个字都没有，
导致整条排查路线在「dist 有问题」「GPU 补丁没回滚」「运行时版本不对」
之间反复绕。

本模块把 pywebview 的 ``NavigationCompleted`` 事件接到日志上，并把最近一次
失败原因留在进程内，供健康检查写进日志和诊断窗口。

约束：
- 只依赖 ``window.native`` 这一层 pywebview 内部结构，且全部用 try/except 兜住。
  拿不到就静默跳过——诊断信息缺失不能反过来把启动搞崩。
- 不改变任何启动行为，纯观测。
"""

from typing import Any, Dict, List, Optional

# 最近一次导航失败信息；健康检查失败时读它写日志/诊断窗口
_last_failure: Optional[Dict[str, Any]] = None


def get_last_navigation_failure() -> Optional[Dict[str, Any]]:
    """返回最近一次导航失败的记录，没有失败则返回 None。"""
    return _last_failure


def reset_navigation_failure() -> None:
    """清空记录（测试用，也供重启流程复位）。"""
    global _last_failure
    _last_failure = None


def _describe_failure(source: str, error_status: str) -> str:
    """
    把 WebErrorStatus 翻成用户能看懂的一句话。

    只覆盖已知有明确处置方向的几种；其余原样带出错误码，
    避免编造不存在的原因。
    """
    mapping = {
        "ConnectionAborted": "浏览器渲染进程被中止（常见于安全软件拦截或进程沙箱限制）",
        "ConnectionReset": "连接被重置（安全软件或代理中断了本地连接）",
        "ConnectionRefused": "本地服务端口拒绝连接",
        "ConnectionClosed": "连接被提前关闭",
        "Timeout": "请求超时",
        "Unknown": "未知错误",
    }
    hint = mapping.get(error_status)
    if hint:
        return f"{error_status}: {hint}（{source}）"
    return f"{error_status}（{source}）"


def attach_navigation_logger(window: Any, logger: Any) -> bool:
    """
    给主窗口订阅 NavigationCompleted，把失败原因写进日志。

    Args:
        window: pywebview 的 Window 对象
        logger: 日志器

    Returns:
        bool: 订阅成功返回 True；拿不到原生控件或订阅抛异常返回 False
    """
    global _last_failure

    try:
        native = getattr(window, "native", None)
        control = getattr(native, "webview", None)
        if control is None:
            logger.debug("[导航诊断] 未取得 WebView2 原生控件，跳过导航日志订阅")
            return False

        def on_completed(sender: Any, args: Any) -> None:
            global _last_failure
            try:
                is_success = bool(getattr(args, "IsSuccess", True))
                if is_success:
                    return
                source = ""
                try:
                    source = str(sender.Source)
                except Exception:
                    source = "<unknown>"
                error_status = str(getattr(args, "WebErrorStatus", "Unknown"))
                detail = _describe_failure(source, error_status)
                _last_failure = {
                    "source": source,
                    "error_status": error_status,
                    "detail": detail,
                }
                logger.error(f"[导航诊断] WebView2 导航失败: {detail}")
            except Exception as exc:  # 事件处理器里绝不能抛
                logger.debug(f"[导航诊断] 记录导航失败时出错: {exc}")

        control.NavigationCompleted += on_completed
        logger.debug("[导航诊断] 已订阅 NavigationCompleted")
        return True
    except Exception as exc:
        logger.debug(f"[导航诊断] 订阅 NavigationCompleted 失败: {exc}")
        return False


def build_health_failure_message() -> str:
    """
    生成健康检查失败时用的原因描述。

    有导航失败记录时给出具体错误码，没有时说明「未收到导航事件」，
    便于区分「页面加载失败」和「前端 JS 没跑起来」两类问题。
    """
    failure = get_last_navigation_failure()
    if failure:
        return f"导航失败：{failure['detail']}"
    return "未捕获到导航失败事件，可能是前端脚本未执行或注入失败"
