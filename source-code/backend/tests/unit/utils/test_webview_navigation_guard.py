"""
WebView2 导航诊断的单元测试

对应缺陷：白屏时日志只有「10 秒内未收到前端心跳」，没有任何错误码，
排查只能靠猜。本模块负责把 NavigationCompleted 的失败原因记下来。

测试不依赖 pythonnet / WebView2，全部用假对象模拟。
"""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from backend.src.utils.webview_navigation_guard import (  # noqa: E402
    attach_navigation_logger,
    build_health_failure_message,
    get_last_navigation_failure,
    reset_navigation_failure,
)


class _FakeLogger:
    def __init__(self) -> None:
        self.records = []

    def _record(self, level: str, message: str) -> None:
        self.records.append((level, message))

    def debug(self, message: str) -> None:
        self._record("debug", message)

    def warning(self, message: str) -> None:
        self._record("warning", message)

    def error(self, message: str) -> None:
        self._record("error", message)

    def messages(self, level: str) -> list:
        return [m for lvl, m in self.records if lvl == level]


class _FakeNavigationCompleted:
    """模拟 .NET 事件：+= 注册，触发时调用已注册的处理器。"""

    def __init__(self) -> None:
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def raise_event(self, sender, args) -> None:
        for handler in self.handlers:
            handler(sender, args)


class _FakeWebView2Control:
    def __init__(self) -> None:
        self.NavigationCompleted = _FakeNavigationCompleted()


def _make_window(control) -> SimpleNamespace:
    return SimpleNamespace(native=SimpleNamespace(webview=control))


@pytest.fixture(autouse=True)
def _clean_state():
    reset_navigation_failure()
    yield
    reset_navigation_failure()


def test_attach_returns_true_and_subscribes():
    control = _FakeWebView2Control()
    logger = _FakeLogger()

    assert attach_navigation_logger(_make_window(control), logger) is True
    assert len(control.NavigationCompleted.handlers) == 1


def test_successful_navigation_keeps_no_failure():
    control = _FakeWebView2Control()
    logger = _FakeLogger()
    attach_navigation_logger(_make_window(control), logger)

    control.NavigationCompleted.raise_event(
        SimpleNamespace(Source="http://127.0.0.1:5002/"),
        SimpleNamespace(IsSuccess=True, WebErrorStatus="Unknown"),
    )

    assert get_last_navigation_failure() is None
    assert build_health_failure_message().startswith("未捕获到导航失败事件")


def test_failed_navigation_records_error_status():
    control = _FakeWebView2Control()
    logger = _FakeLogger()
    attach_navigation_logger(_make_window(control), logger)

    control.NavigationCompleted.raise_event(
        SimpleNamespace(Source="http://127.0.0.1:5002/"),
        SimpleNamespace(IsSuccess=False, WebErrorStatus="ConnectionAborted"),
    )

    failure = get_last_navigation_failure()
    assert failure is not None
    assert failure["error_status"] == "ConnectionAborted"
    assert failure["source"] == "http://127.0.0.1:5002/"
    assert "渲染进程被中止" in failure["detail"]

    # 必须落进日志，否则又回到「只有心跳失败」的老问题
    errors = logger.messages("error")
    assert any("ConnectionAborted" in message for message in errors)


def test_unknown_error_status_still_reported():
    control = _FakeWebView2Control()
    logger = _FakeLogger()
    attach_navigation_logger(_make_window(control), logger)

    control.NavigationCompleted.raise_event(
        SimpleNamespace(Source="data:text/html,x"),
        SimpleNamespace(IsSuccess=False, WebErrorStatus="SomeWeirdStatus"),
    )

    failure = get_last_navigation_failure()
    assert failure is not None
    assert "SomeWeirdStatus" in failure["detail"]


def test_health_message_includes_error_status():
    control = _FakeWebView2Control()
    attach_navigation_logger(_make_window(control), _FakeLogger())
    control.NavigationCompleted.raise_event(
        SimpleNamespace(Source="http://127.0.0.1:5002/"),
        SimpleNamespace(IsSuccess=False, WebErrorStatus="Timeout"),
    )

    message = build_health_failure_message()
    assert "Timeout" in message
    assert "导航失败" in message


def test_missing_native_control_is_not_fatal():
    logger = _FakeLogger()
    window = SimpleNamespace(native=None)

    assert attach_navigation_logger(window, logger) is False
    assert logger.messages("debug")


def test_native_without_webview_is_not_fatal():
    logger = _FakeLogger()
    window = SimpleNamespace(native=SimpleNamespace())

    assert attach_navigation_logger(window, logger) is False


def test_subscription_exception_is_swallowed():
    """控件订阅抛异常时只能降级，不能把启动流程搞崩。"""

    class _BoomControl:
        @property
        def NavigationCompleted(self):
            raise RuntimeError("boom")

    logger = _FakeLogger()
    assert attach_navigation_logger(_make_window(_BoomControl()), logger) is False
    assert any("boom" in message for message in logger.messages("debug"))


def test_handler_never_raises_when_sender_broken():
    """事件处理器内部异常不能冒泡回 .NET 事件循环。"""

    class _BrokenSender:
        @property
        def Source(self):
            raise RuntimeError("no source")

    control = _FakeWebView2Control()
    logger = _FakeLogger()
    attach_navigation_logger(_make_window(control), logger)

    control.NavigationCompleted.raise_event(
        _BrokenSender(), SimpleNamespace(IsSuccess=False, WebErrorStatus="ConnectionReset")
    )

    failure = get_last_navigation_failure()
    assert failure is not None
    assert failure["source"] == "<unknown>"
