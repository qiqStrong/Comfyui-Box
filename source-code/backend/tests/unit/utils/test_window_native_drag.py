"""原生窗口拖动/缩放（WM_NCLBUTTONDOWN 模态循环）相关测试。

背景：pywebview 的 .pywebview-drag-region 每个 mousemove 都要经 WebView2
WebMessage 回调 Python 再 SetWindowPos，拖动卡顿且松手后还会漂移。现在改为
向前端触发一次 beginWindowDrag / beginWindowResize，由 Windows 接管系统级
移动/缩放循环。
"""

import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pytest  # noqa: E402

from backend.src.utils import window_bounds  # noqa: E402


class TestComputeRestoreRectForDrag:
    def test_按光标在最大化窗口中的相对位置还原(self):
        # 工作区 2560x1040，光标在正中，还原尺寸 1680x1080 被限高到 1040
        x, y = window_bounds.compute_restore_rect_for_drag(
            cursor_x=1280,
            cursor_y=520,
            window_width=1680,
            window_height=1080,
            work_rect=(0, 0, 2560, 1040),
        )
        assert (x, y) == (1280 - 840, 520 - 520)

    def test_光标在左上角时还原窗口贴住工作区左上角(self):
        x, y = window_bounds.compute_restore_rect_for_drag(
            cursor_x=0,
            cursor_y=0,
            window_width=1680,
            window_height=1080,
            work_rect=(0, 0, 2560, 1040),
        )
        assert (x, y) == (0, 0)

    def test_光标在右下角时还原窗口不超出工作区(self):
        x, y = window_bounds.compute_restore_rect_for_drag(
            cursor_x=2560,
            cursor_y=1040,
            window_width=1680,
            window_height=1080,
            work_rect=(0, 0, 2560, 1040),
        )
        assert (x, y) == (2560 - 1680, 0)

    def test_支持带偏移的多显示器工作区(self):
        # 副屏位于主屏右侧，工作区从 x=2560 开始
        x, y = window_bounds.compute_restore_rect_for_drag(
            cursor_x=2560 + 960,
            cursor_y=540,
            window_width=1680,
            window_height=1080,
            work_rect=(2560, 0, 4480, 1080),
        )
        assert x == 2560 + 960 - 840
        assert y == 0

    def test_窗口尺寸大于工作区时被裁剪(self):
        x, y = window_bounds.compute_restore_rect_for_drag(
            cursor_x=400,
            cursor_y=300,
            window_width=3000,
            window_height=2000,
            work_rect=(0, 0, 1920, 1080),
        )
        assert (x, y) == (0, 0)


class TestResizeHitTests:
    def test_四角手柄映射到系统命中测试码(self):
        assert window_bounds.WINDOW_RESIZE_HIT_TESTS == {
            "top-left": window_bounds.HTTOPLEFT,
            "top-right": window_bounds.HTTOPRIGHT,
            "bottom-left": window_bounds.HTBOTTOMLEFT,
            "bottom-right": window_bounds.HTBOTTOMRIGHT,
        }
        assert window_bounds.HTCAPTION == 2
        assert window_bounds.WM_NCLBUTTONDOWN == 0x00A1


class _FakeUser32:
    def __init__(self):
        self.sent = []
        self.events = []
        self.release_event = threading.Event()

    def ReleaseCapture(self):
        self.events.append("release")

    def SendMessageW(self, hwnd, msg, wparam, lparam):
        self.events.append("send")
        self.sent.append((hwnd, msg, wparam, lparam))
        self.release_event.set()
        return 0


def test_原生循环先释放鼠标捕获再发送WM_NCLBUTTONDOWN并执行收尾回调(monkeypatch):
    fake = _FakeUser32()
    monkeypatch.setattr(window_bounds, "_user32", fake)
    finished = threading.Event()

    window_bounds.enter_native_window_loop(1234, window_bounds.HTCAPTION, on_finished=finished.set)

    assert fake.release_event.wait(timeout=2), "SendMessageW 未被调用"
    assert finished.wait(timeout=2), "收尾回调未执行"
    assert fake.events == ["release", "send"], "必须先 ReleaseCapture 再发送 WM_NCLBUTTONDOWN"
    assert fake.sent == [(1234, window_bounds.WM_NCLBUTTONDOWN, window_bounds.HTCAPTION, 0)]


def test_原生循环通过UI线程调度器执行(monkeypatch):
    """ReleaseCapture + SendMessage 必须经 ui_dispatch 封送到窗口 UI 线程执行。"""
    fake = _FakeUser32()
    monkeypatch.setattr(window_bounds, "_user32", fake)
    dispatched = []

    def _dispatch(callback):
        dispatched.append(True)
        callback()

    window_bounds.enter_native_window_loop(1234, window_bounds.HTCAPTION, ui_dispatch=_dispatch)

    assert fake.release_event.wait(timeout=2)
    assert dispatched == [True], "回调应在 ui_dispatch 内执行"


def test_原生循环异常时仍执行收尾回调(monkeypatch):
    class _BrokenUser32:
        def ReleaseCapture(self):
            pass

        def SendMessageW(self, *args):
            raise OSError("boom")

    monkeypatch.setattr(window_bounds, "_user32", _BrokenUser32())
    finished = threading.Event()

    window_bounds.enter_native_window_loop(1, window_bounds.HTCAPTION, on_finished=finished.set)

    assert finished.wait(timeout=2)


def test_enter_native_window_loop不阻塞调用方(monkeypatch):
    gate = threading.Event()
    started = threading.Event()

    class _BlockingUser32:
        def ReleaseCapture(self):
            pass

        def SendMessageW(self, *args):
            started.set()
            gate.wait(timeout=2)
            return 0

    monkeypatch.setattr(window_bounds, "_user32", _BlockingUser32())

    t0 = time.perf_counter()
    window_bounds.enter_native_window_loop(1, window_bounds.HTCAPTION)
    elapsed = time.perf_counter() - t0

    assert started.wait(timeout=2)
    assert elapsed < 0.5, "调用方不应被系统移动循环阻塞"
    gate.set()


def _make_fake_api():
    from backend.src.bridge.domains.window_domain import WindowDomain

    class _FakeApi:
        beginWindowDrag = WindowDomain.beginWindowDrag
        beginWindowResize = WindowDomain.beginWindowResize
        _persist_window_size_after_resize = WindowDomain._persist_window_size_after_resize
        _native_window_ui_dispatch = WindowDomain._native_window_ui_dispatch

        def __init__(self):
            self._window = object()
            self._is_maximized = False
            self._is_fullscreen = False
            self._window_state = {"x": 1, "y": 2, "width": 3, "height": 4}
            self._dpi_scale = 1.0
            self._hwnd = 4321
            self._settings_saved = []
            self._settings_manager = SimpleNamespace(
                update_settings=self._record_settings
            )

        def _record_settings(self, updates):
            self._settings_saved.append(updates)
            return {"success": True}

        def _get_window_hwnd(self):
            return self._hwnd

        def _get_settings_window_size(self):
            return 1680, 1080

    return _FakeApi()


class TestBeginWindowDrag:
    def test_非最大化时直接进入原生拖动循环(self, monkeypatch):
        api = _make_fake_api()
        calls = []
        monkeypatch.setattr(window_bounds, "is_window_zoomed", lambda hwnd: False)
        monkeypatch.setattr(
            window_bounds,
            "enter_native_window_loop",
            lambda hwnd, hit_test, on_finished=None, ui_dispatch=None: calls.append((hwnd, hit_test)),
        )

        result = api.beginWindowDrag()

        assert result["success"] is True
        assert calls == [(4321, window_bounds.HTCAPTION)]

    def test_最大化时先还原再进入拖动循环(self, monkeypatch):
        api = _make_fake_api()
        api._is_maximized = True
        restored_calls = []
        loop_calls = []
        monkeypatch.setattr(window_bounds, "is_window_zoomed", lambda hwnd: True)
        monkeypatch.setattr(
            window_bounds,
            "restore_window_for_drag",
            lambda hwnd, w, h: restored_calls.append((hwnd, w, h)) or (10, 20, 1680, 1080),
        )
        monkeypatch.setattr(
            window_bounds,
            "enter_native_window_loop",
            lambda hwnd, hit_test, on_finished=None, ui_dispatch=None: loop_calls.append((hwnd, hit_test)),
        )

        result = api.beginWindowDrag()

        assert result["success"] is True
        assert restored_calls == [(4321, 1680, 1080)]
        assert api._is_maximized is False
        assert api._window_state is None
        assert loop_calls == [(4321, window_bounds.HTCAPTION)]

    def test_无法还原最大化窗口时返回失败(self, monkeypatch):
        api = _make_fake_api()
        api._is_maximized = True
        loop_calls = []
        monkeypatch.setattr(window_bounds, "is_window_zoomed", lambda hwnd: True)
        monkeypatch.setattr(window_bounds, "restore_window_for_drag", lambda hwnd, w, h: None)
        monkeypatch.setattr(
            window_bounds,
            "enter_native_window_loop",
            lambda *args, **kwargs: loop_calls.append(args),
        )

        result = api.beginWindowDrag()

        assert result["success"] is False
        assert loop_calls == []

    def test_无窗口句柄时返回失败(self, monkeypatch):
        api = _make_fake_api()
        api._hwnd = 0
        monkeypatch.setattr(window_bounds, "is_window_zoomed", lambda hwnd: False)

        result = api.beginWindowDrag()

        assert result["success"] is False

    def test_全屏状态下不启动拖动(self, monkeypatch):
        api = _make_fake_api()
        api._is_fullscreen = True
        calls = []
        monkeypatch.setattr(
            window_bounds,
            "enter_native_window_loop",
            lambda *args, **kwargs: calls.append(args),
        )

        result = api.beginWindowDrag()

        assert result["success"] is False
        assert calls == []


class TestBeginWindowResize:
    def test_合法手柄进入原生缩放循环(self, monkeypatch):
        api = _make_fake_api()
        calls = []
        monkeypatch.setattr(window_bounds, "is_window_zoomed", lambda hwnd: False)
        monkeypatch.setattr(
            window_bounds,
            "enter_native_window_loop",
            lambda hwnd, hit_test, on_finished=None, ui_dispatch=None: calls.append((hwnd, hit_test, on_finished)),
        )

        result = api.beginWindowResize("bottom-right")

        assert result["success"] is True
        assert calls[0][0] == 4321
        assert calls[0][1] == window_bounds.HTBOTTOMRIGHT
        assert callable(calls[0][2])

    def test_未知手柄返回失败(self, monkeypatch):
        api = _make_fake_api()
        monkeypatch.setattr(window_bounds, "is_window_zoomed", lambda hwnd: False)

        result = api.beginWindowResize("middle")

        assert result["success"] is False

    def test_最大化状态下拒绝缩放(self, monkeypatch):
        api = _make_fake_api()
        api._is_maximized = True
        calls = []
        monkeypatch.setattr(window_bounds, "is_window_zoomed", lambda hwnd: False)
        monkeypatch.setattr(
            window_bounds,
            "enter_native_window_loop",
            lambda *args, **kwargs: calls.append(args),
        )

        result = api.beginWindowResize("top-left")

        assert result["success"] is False
        assert calls == []


def test_缩放结束后把逻辑像素尺寸写回设置(monkeypatch):
    api = _make_fake_api()
    api._dpi_scale = 1.5
    monkeypatch.setattr(window_bounds, "get_window_rect", lambda hwnd: (100, 100, 2620, 1720))

    api._persist_window_size_after_resize(4321)

    assert api._settings_saved == [{"appearance": {"windowSize": "1680x1080"}}]


def test_缩放后获取窗口矩形失败时不写设置(monkeypatch):
    api = _make_fake_api()
    monkeypatch.setattr(window_bounds, "get_window_rect", lambda hwnd: None)

    api._persist_window_size_after_resize(4321)

    assert api._settings_saved == []
