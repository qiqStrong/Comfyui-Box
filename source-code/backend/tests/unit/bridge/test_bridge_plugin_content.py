"""Comfyui-Box Bridge 插件内容测试。

覆盖工作台跨域 iframe 场景的降级实现：
- Chromium 禁止跨源 iframe 调用 showOpenFilePicker / showSaveFilePicker（1.5.8 降级）；
- 无参 window.open() 在 pywebview 中会被交给外部浏览器打开 about:blank（1.5.9 降级，
  内容转交主窗口 open_html_preview 打开）。
"""

import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def test_bridge_plugin_version_bumped():
    from backend.src.bridge.plugins import get_bridge_plugin_version

    assert get_bridge_plugin_version() == "1.5.9"


def test_generated_content_contains_file_picker_polyfill():
    from backend.src.bridge.plugins import get_plugin_content

    init_py, bridge_js = get_plugin_content()
    assert "window.showOpenFilePicker = async function" in bridge_js
    assert "window.showSaveFilePicker = async function" in bridge_js
    assert "Cross origin sub frames" in bridge_js
    assert "__comfyuiBoxPolyfill" in bridge_js
    # 仅在嵌入式 iframe 生效，顶层浏览器保持原生实现
    assert "window.parent !== window" in bridge_js
    # 占位符必须已被版本号替换
    assert "__BRIDGE_PLUGIN_VERSION__" not in bridge_js
    assert "__BRIDGE_PLUGIN_VERSION__" not in init_py
    assert "1.5.9" in bridge_js
    assert "1.5.9" in init_py


def test_polyfill_declared_before_electron_polyfill():
    from backend.src.bridge.plugins import get_plugin_content

    _, bridge_js = get_plugin_content()
    picker_idx = bridge_js.index("File System Access API Polyfill")
    electron_idx = bridge_js.index("Electron API Polyfill")
    assert picker_idx < electron_idx


def test_generated_content_contains_blank_popup_polyfill():
    from backend.src.bridge.plugins import get_plugin_content

    _, bridge_js = get_plugin_content()
    assert "Blank Popup Polyfill" in bridge_js
    assert "window.__comfyuiBoxOpenPatched" in bridge_js
    assert "comfyui-box:open_html" in bridge_js
    assert "createBlankPopup" in bridge_js
    # 仅嵌入式 iframe 拦截，顶层浏览器保持原生 window.open
    assert "window.parent && window.parent !== window" in bridge_js
    assert "nativeOpen(url, target, features)" in bridge_js


def test_polyfill_order_file_picker_before_popup_before_electron():
    from backend.src.bridge.plugins import get_plugin_content

    _, bridge_js = get_plugin_content()
    picker_idx = bridge_js.index("File System Access API Polyfill")
    popup_idx = bridge_js.index("Blank Popup Polyfill")
    electron_idx = bridge_js.index("Electron API Polyfill")
    assert picker_idx < popup_idx < electron_idx
