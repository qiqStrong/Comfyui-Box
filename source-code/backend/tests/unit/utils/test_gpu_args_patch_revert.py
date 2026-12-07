"""_patch_gpu_args 的可逆性测试。

背景：该函数直接改写 site-packages 里的 edgechromium.py，改动会永久留在磁盘上。
只删安全模式标记并不撤销补丁，导致「开过一次安全模式」变成「永久禁用 GPU」，
表现为 WebView2 渲染进程起不来、窗口白屏，而且 git status 看不到。
"""

from pathlib import Path

import pytest

from backend.src.utils import dotnet_runtime
from backend.src.utils.dotnet_runtime import (
    _GPU_ORIGINAL_ARGS,
    _GPU_PATCH_MARKER,
    _patch_gpu_args,
    _revert_gpu_args_patch,
)

ORIGINAL_SOURCE = (
    "class EdgeChrome:\n"
    "    def __init__(self):\n"
    "        props.AdditionalBrowserArguments = '--disable-features=ElasticOverscroll'\n"
)

PATCHED_SOURCE = (
    "class EdgeChrome:\n"
    "    def __init__(self):\n"
    "        props.AdditionalBrowserArguments = "
    "'--disable-features=ElasticOverscroll --disable-gpu --disable-gpu-compositing'  "
    + _GPU_PATCH_MARKER
    + "\n"
)


def _make_fake_webview(tmp_path: Path, content: str) -> Path:
    """造一个假的 webview 包，返回其 __init__.py 路径（供注入用）。"""
    pkg = tmp_path / "fake_webview"
    platforms = pkg / "platforms"
    platforms.mkdir(parents=True)
    init_file = pkg / "__init__.py"
    init_file.write_text("", encoding="utf-8")
    (platforms / "edgechromium.py").write_text(content, encoding="utf-8")
    return init_file


def _edgechromium_of(init_file: Path) -> Path:
    return init_file.parent / "platforms" / "edgechromium.py"


def test_revert_removes_disable_gpu_from_source(tmp_path):
    """源码里带 GPU_PATCHED 标记时，回滚应恢复成原始参数。"""
    init_file = _make_fake_webview(tmp_path, PATCHED_SOURCE)

    _revert_gpu_args_patch(webview_file=str(init_file))

    result = _edgechromium_of(init_file).read_text(encoding="utf-8")
    assert "--disable-gpu" not in result
    assert _GPU_PATCH_MARKER not in result
    assert result == ORIGINAL_SOURCE


def test_revert_is_noop_when_not_patched(tmp_path):
    """没打过补丁时不该改动文件。"""
    init_file = _make_fake_webview(tmp_path, ORIGINAL_SOURCE)
    target = _edgechromium_of(init_file)

    before = target.stat().st_mtime_ns
    _revert_gpu_args_patch(webview_file=str(init_file))
    after = target.stat().st_mtime_ns

    assert target.read_text(encoding="utf-8") == ORIGINAL_SOURCE
    assert before == after, "无补丁时不应重写文件"


def test_revert_survives_missing_edgechromium(tmp_path):
    """webview 包存在但 edgechromium.py 缺失时不应抛异常。"""
    pkg = tmp_path / "fake_webview"
    pkg.mkdir()
    init_file = pkg / "__init__.py"
    init_file.write_text("", encoding="utf-8")

    _revert_gpu_args_patch(webview_file=str(init_file))  # 不抛异常即通过


def test_revert_survives_unimportable_webview(monkeypatch):
    """webview 不可导入时不应抛异常。"""
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "webview":
            raise ImportError("boom")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    _revert_gpu_args_patch()  # 不抛异常即通过


def test_revert_clears_stale_pyc(tmp_path):
    """回滚后必须删掉旧 .pyc，否则下次 import 仍读禁用 GPU 的字节码。"""
    init_file = _make_fake_webview(tmp_path, PATCHED_SOURCE)
    pycache = _edgechromium_of(init_file).parent / "__pycache__"
    pycache.mkdir()
    stale = pycache / "edgechromium.cpython-312.pyc"
    stale.write_bytes(b"stale")
    keep = pycache / "other.cpython-312.pyc"
    keep.write_bytes(b"keep")

    _revert_gpu_args_patch(webview_file=str(init_file))

    assert not stale.exists(), "旧 pyc 必须被删除"
    assert keep.exists(), "其他模块的 pyc 不应被误删"


def test_patch_gpu_args_reverts_when_hardware_acceleration_on(tmp_path, monkeypatch):
    """硬件加速开启时，_patch_gpu_args 应回滚历史补丁而不是直接 return。"""
    init_file = _make_fake_webview(tmp_path, PATCHED_SOURCE)
    monkeypatch.setattr(
        "backend.src.ui.webview2_diagnostic.is_safe_mode", lambda: False, raising=True
    )

    _patch_gpu_args(hardware_acceleration=True, webview_file=str(init_file))

    result = _edgechromium_of(init_file).read_text(encoding="utf-8")
    assert "--disable-gpu" not in result
    assert _GPU_ORIGINAL_ARGS in result


def test_patch_gpu_args_applies_when_hardware_acceleration_off(tmp_path, monkeypatch):
    """硬件加速关闭时应写入补丁，且补丁带可识别标记。"""
    init_file = _make_fake_webview(tmp_path, ORIGINAL_SOURCE)
    monkeypatch.setattr(
        "backend.src.ui.webview2_diagnostic.is_safe_mode", lambda: False, raising=True
    )

    _patch_gpu_args(hardware_acceleration=False, webview_file=str(init_file))

    result = _edgechromium_of(init_file).read_text(encoding="utf-8")
    assert "--disable-gpu" in result
    assert _GPU_PATCH_MARKER in result


def test_patch_then_revert_roundtrip(tmp_path, monkeypatch):
    """打补丁再回滚，应回到原始内容。"""
    init_file = _make_fake_webview(tmp_path, ORIGINAL_SOURCE)
    monkeypatch.setattr(
        "backend.src.ui.webview2_diagnostic.is_safe_mode", lambda: False, raising=True
    )

    _patch_gpu_args(hardware_acceleration=False, webview_file=str(init_file))
    assert "--disable-gpu" in _edgechromium_of(init_file).read_text(encoding="utf-8")

    _patch_gpu_args(hardware_acceleration=True, webview_file=str(init_file))
    assert (
        _edgechromium_of(init_file).read_text(encoding="utf-8") == ORIGINAL_SOURCE
    ), "回滚后应与原始内容完全一致"


@pytest.mark.parametrize("has_marker", [True, False])
def test_revert_idempotent(tmp_path, has_marker):
    """重复回滚不应破坏内容。"""
    content = PATCHED_SOURCE if has_marker else ORIGINAL_SOURCE
    init_file = _make_fake_webview(tmp_path, content)

    _revert_gpu_args_patch(webview_file=str(init_file))
    first = _edgechromium_of(init_file).read_text(encoding="utf-8")
    _revert_gpu_args_patch(webview_file=str(init_file))
    second = _edgechromium_of(init_file).read_text(encoding="utf-8")

    assert first == second
    assert "--disable-gpu" not in second
