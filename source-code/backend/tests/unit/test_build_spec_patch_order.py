"""build_exe.spec 的 .NET 8 winforms 补丁必须在 Analysis 之前执行。

V1.0.17 事故背景：
CI 用全新 venv 构建，pywebview 的 winforms.py 是 PyPI 原版（未打补丁）。
旧 spec 在 ``a = Analysis(...)`` 之后才 patch 源文件，而 PyInstaller 在
Analysis 阶段会导入 backend 模块并触发 ``init_dotnet()`` —— 它先一步把
winforms.py 改写并打上 PATCHED_FOR_DOTNET8 标记，spec 到 patch 段时看到
"already patched" 直接跳过，但此时 winforms 字节码早已被收集，产物里
留下未打补丁的版本（OpenFolderDialog 用 FileDialogNative 反射，.NET 8 下
不存在），启动时 ``webview.start()`` 抛异常、进程 5 秒后退出。

因此 spec 必须：
1. 在 ``a = Analysis(`` 之前完成 winforms.py 补丁；
2. 在 Analysis 之后校验补丁确实生效，未生效直接中止构建；
3. OpenFolderDialog 替换实现与 dotnet_runtime 保持一致（Invoke 封送到 UI 线程）。
"""

from pathlib import Path

SPEC = Path(__file__).resolve().parents[3] / "build_exe.spec"


def _spec_text() -> str:
    return SPEC.read_text(encoding="utf-8")


def test_winforms_patch_runs_before_analysis():
    """补丁段必须出现在 a = Analysis( 之前，否则字节码收集早于补丁。"""
    text = _spec_text()
    patch_idx = text.index("PATCHED_FOR_DOTNET8")
    analysis_idx = text.index("a = Analysis(")
    assert patch_idx < analysis_idx, "winforms.py 补丁必须在 Analysis 之前执行"


def test_spec_validates_winforms_patched():
    """构建期必须校验 winforms.py 已打补丁，防止产物回归。"""
    text = _spec_text()
    assert "winforms.py 未应用 .NET 8 补丁" in text
    assert "FileDialogNative" in text
    assert "winforms.py 补丁校验通过" in text


def test_spec_open_folder_dialog_uses_invoke():
    """OpenFolderDialog 替换实现必须与 dotnet_runtime 一致（Invoke 封送到 UI 线程）。"""
    text = _spec_text()
    assert "InvokeRequired" in text
    assert "FolderBrowserDialog" in text


def test_spec_does_not_filter_a_attributes_before_analysis():
    """依赖 Analysis 结果的 a.binaries/a.datas 赋值必须留在 Analysis 之后。"""
    text = _spec_text()
    analysis_idx = text.index("a = Analysis(")
    for line in (
        "a.binaries = [item for item in a.binaries if not item[0].endswith('.bak')]",
        "a.datas = [item for item in a.datas if not item[0].endswith('.bak')]",
    ):
        assert line in text
        assert text.index(line) > analysis_idx
