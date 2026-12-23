"""更新器 js_api 暴露面回归测试。

背景：pywebview 的 `inject_pywebview` 会递归扫描 `js_api` 对象的所有公开属性生成 JS 函数表。
`UpdaterAPI` 之前把 `window`（pywebview Window -> WinForms/WebView2 的 .NET 对象图）和
`zip_path` / `target_dir` / `main_exe`（Path 对象）作为公开属性，导致扫描时进入
`window.native.AccessibilityObject.Bounds.Empty.Empty...` 无限递归
（`maximum recursion depth exceeded`）并访问 UI 线程 COM 对象；更新器可能因此卡在
初始 HTML 界面（“准备更新...” / 按钮禁用），表现为无响应。

修复要求：window 与路径只保存在下划线私有属性里，公开成员只允许方法或标量。
"""

import importlib.util
import inspect
import sys
import types
from pathlib import Path

import pytest

_BACKEND_DIR = Path(__file__).resolve().parents[4]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

UPDATER_PATH = _BACKEND_DIR / "updater" / "updater.py"


@pytest.fixture(scope="module")
def updater():
    """以桩依赖加载 updater.py，避免真的去初始化 .NET / WebView。"""
    stubs = {}
    if "pythonnet" not in sys.modules:
        pythonnet_stub = types.ModuleType("pythonnet")
        pythonnet_stub._LOADED = True
        pythonnet_stub.load = lambda *a, **k: None
        stubs["pythonnet"] = pythonnet_stub

    if "clr" not in sys.modules:
        clr_stub = types.ModuleType("clr")
        clr_stub.AddReference = lambda *a, **k: None
        stubs["clr"] = clr_stub

    if "webview" not in sys.modules:
        stubs["webview"] = types.ModuleType("webview")

    sys.modules.update(stubs)
    try:
        spec = importlib.util.spec_from_file_location("comfyui-box_updater_api_under_test", UPDATER_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        yield module
    finally:
        for name in stubs:
            sys.modules.pop(name, None)


class _DummyWindow:
    """模拟 pywebview Window；记录 destroy/move/resize。"""

    x = 10
    y = 20
    width = 480
    height = 600

    def __init__(self):
        self.destroyed = False
        self.moved = None
        self.resized = None

    def destroy(self):
        self.destroyed = True

    def move(self, x, y):
        self.moved = (x, y)

    def resize(self, width, height):
        self.resized = (width, height)


def _collect_exposed(func_api):
    """复刻 pywebview.util.inject_pywebview.get_functions 的公开属性递归扫描。"""
    exposed = {}
    seen = set()

    def walk(obj, base_name=""):
        if id(obj) in seen:
            return
        seen.add(id(obj))
        for name in dir(obj):
            if name.startswith("_"):
                continue
            full_name = f"{base_name}.{name}" if base_name else name
            try:
                attr = getattr(obj, name)
                if not getattr(attr, "_serializable", True):
                    continue
                if inspect.ismethod(attr) or inspect.isfunction(attr):
                    exposed[full_name] = attr
                elif inspect.isclass(attr) or (
                    isinstance(attr, object) and not callable(attr) and hasattr(attr, "__module__")
                ):
                    walk(attr, full_name)
            except Exception:
                continue

    walk(func_api)
    return exposed


def test_updater_api_does_not_expose_window_or_paths(updater):
    api = updater.UpdaterAPI()
    public = {name for name in dir(api) if not name.startswith("_")}

    for forbidden in ("window", "zip_path", "target_dir", "main_exe", "backup_dir"):
        assert forbidden not in public, f"{forbidden} 不应作为公开属性暴露给 js_api"


def test_pywebview_scan_never_enters_window_or_path_objects(updater):
    api = updater.UpdaterAPI()
    api._set_window(_DummyWindow())
    api._set_paths(
        r"F:\comfyUI\Comfyui-Box\Comfyui-Box\cache\updates\Comfyui-Box-v1.0.29-win64.zip",
        r"F:\comfyUI\Comfyui-Box\Comfyui-Box",
        r"F:\comfyUI\Comfyui-Box\Comfyui-Box\Comfyui-Box.exe",
    )

    exposed = _collect_exposed(api)

    # 不应出现 window / 路径对象属性名（旧实现的递归源头）
    assert not any(
        part in {"window", "zip_path", "target_dir", "main_exe", "backup_dir"}
        for name in exposed
        for part in name.split(".")
    ), f"不应扫描到 window/路径成员: {sorted(exposed)}"

    # 只应暴露真正的 API 方法，且不包含 Path 等对象的方法
    assert "get_status" in exposed
    assert "start_update" in exposed
    assert "get_window" in exposed
    assert "set_window_bounds" in exposed
    assert not any(name.startswith("zip_path.") or name.startswith("window.") for name in exposed)


def test_updater_api_public_members_are_methods_or_scalars(updater):
    api = updater.UpdaterAPI()
    api._set_window(_DummyWindow())
    api._set_paths("a.zip", "target", "main.exe")

    for name in dir(api):
        if name.startswith("_"):
            continue
        value = getattr(api, name)
        assert callable(value) or isinstance(value, (str, int, float, bool, type(None))), (
            f"公开成员 {name} 类型 {type(value)} 会被 js_api 递归扫描"
        )


def test_window_operations_still_work_with_private_reference(updater):
    api = updater.UpdaterAPI()
    window = _DummyWindow()
    api._set_window(window)

    assert api.get_window() == {"x": 10, "y": 20, "width": 480, "height": 600}

    api.set_window_bounds(5, 6, 100, 100)
    assert window.moved == (5, 6)
    assert window.resized == (350, 400)

    api.close()
    assert window.destroyed is True


def test_start_update_validates_paths_without_spawning_update(updater, tmp_path):
    api = updater.UpdaterAPI()
    assert api.start_update() == {"success": False, "error": "更新包路径未设置"}

    api._set_paths(tmp_path / "missing.zip", tmp_path, tmp_path / "Comfyui-Box.exe")
    result = api.start_update()
    assert result["success"] is False
    assert "不存在" in result["error"]
    assert api.is_updating is False
