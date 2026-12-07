"""main.py 里 webview.start 启动配置的回归测试。

背景：pywebview 6.x 不读 ``WEBVIEW2_USER_DATA_FOLDER`` 环境变量，只认
``webview.start(storage_path=...)``。main.py 曾经只设了环境变量，
导致 ``private_mode=False`` 时回退到 ``%APPDATA%\\pywebview`` 这个固定路径，
发布版与 dev/test 实例抢同一个 WebView2 UserDataFolder，后起的实例
CoreWebView2 初始化失败 —— 窗口只剩背景色、前端拿不到注入、心跳永远不来。
"""

import re
from pathlib import Path

import pytest

_MAIN_PY = Path(__file__).resolve().parents[2] / "main.py"


@pytest.fixture(scope="module")
def main_source() -> str:
    return _MAIN_PY.read_text(encoding="utf-8")


def _webview_start_offset(source: str) -> int:
    """定位真实的 webview.start( 调用，跳过注释里的提及。"""
    match = re.search(r"\n    webview\.start\(", source)
    assert match, "main.py 里找不到真实的 webview.start( 调用"
    return match.start() + 1


def _webview_start_block(source: str) -> str:
    start = _webview_start_offset(source)
    depth = 0
    for offset, char in enumerate(source[start:]):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return source[start : start + offset + 1]
    raise AssertionError("webview.start( 调用没有闭合")


def test_webview_start_passes_storage_path(main_source):
    """必须显式传 storage_path，否则多实例会抢同一个 WebView2 数据目录。"""
    block = _webview_start_block(main_source)
    assert "storage_path=" in block, (
        "webview.start 必须传 storage_path：pywebview 6.x 不读 "
        "WEBVIEW2_USER_DATA_FOLDER 环境变量"
    )


def test_storage_path_uses_webview2_dir(main_source):
    """storage_path 必须绑定 get_webview2_dir() 算出的环境隔离目录。"""
    block = _webview_start_block(main_source)
    assert "storage_path=str(user_data_dir)" in block


def test_user_data_dir_defined_before_start(main_source):
    """user_data_dir 必须在 webview.start 之前定义，否则运行时 NameError。"""
    define_at = main_source.find("user_data_dir = get_webview2_dir()")
    start_at = _webview_start_offset(main_source)
    assert define_at != -1, "找不到 user_data_dir = get_webview2_dir()"
    assert define_at < start_at, "user_data_dir 必须在 webview.start 之前定义"


def test_private_mode_false_still_set(main_source):
    """private_mode=False 时 storage_path 是必需的（临时目录分支只对 private_mode=True 生效）。"""
    block = _webview_start_block(main_source)
    assert "private_mode=False" in block
