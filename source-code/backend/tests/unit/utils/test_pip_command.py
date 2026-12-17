"""pip install -r 命令构造测试

覆盖 2026-12-15 定位到的问题：用 PyPI 镜像装 ComfyUI 依赖时只给 --index-url，
镜像还没同步新包（实测 comfyui-workflow-templates-media-assets-02==0.1.36
在清华源 404、官方源正常）就直接 No matching distribution 失败，
导致版本切到 v0.49.0 但依赖停在旧版、ComfyUI 跑不起来。
"""

import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.utils.python_command import PythonCommandBuilder  # noqa: E402

_OFFICIAL = "https://pypi.org/simple"
_TUNA = "https://pypi.tuna.tsinghua.edu.cn/simple"


def _builder(tmp_path) -> PythonCommandBuilder:
    python_exe = tmp_path / "python.exe"
    python_exe.write_bytes(b"")
    return PythonCommandBuilder(python_exe)


def test_mirror_gets_official_extra_index(tmp_path):
    """用镜像时必须补官方源兜底，镜像没收录的包才能自动回官方取。"""
    cmd = _builder(tmp_path).pip_install_requirements(tmp_path / "requirements.txt", index_url=_TUNA)

    assert "--index-url" in cmd
    assert cmd[cmd.index("--index-url") + 1] == _TUNA
    assert "--extra-index-url" in cmd
    assert cmd[cmd.index("--extra-index-url") + 1] == _OFFICIAL


def test_official_index_does_not_duplicate_itself(tmp_path):
    cmd = _builder(tmp_path).pip_install_requirements(tmp_path / "requirements.txt", index_url=_OFFICIAL)

    assert "--index-url" in cmd
    assert "--extra-index-url" not in cmd


def test_no_index_url_pins_official_index(tmp_path):
    """不传 index_url 也必须显式指定官方源。

    2026-12-17 实测：本机 %APPDATA%/pip/pip.ini 配了清华源，官方源模式下不传
    --index-url 时 pip 会读全局配置走镜像，日志写着「官方源 (pypi.org)」实际
    走清华源；清华未同步 comfyui-workflow-templates-media-assets-03==0.1.19
    直接 404 失败。
    """
    cmd = _builder(tmp_path).pip_install_requirements(tmp_path / "requirements.txt")

    assert "--index-url" in cmd
    assert cmd[cmd.index("--index-url") + 1] == _OFFICIAL
    assert "--extra-index-url" not in cmd


def test_extra_args_still_appended(tmp_path):
    cmd = _builder(tmp_path).pip_install_requirements(
        tmp_path / "requirements.txt", index_url=_TUNA, extra_args=["--no-cache-dir"]
    )

    assert cmd[-1] == "--no-cache-dir"


def test_pip_install_mirror_gets_official_extra_index(tmp_path):
    """单包安装走镜像时同样补官方源兜底。"""
    cmd = _builder(tmp_path).pip_install("numpy", index_url=_TUNA)

    assert cmd[cmd.index("--index-url") + 1] == _TUNA
    assert cmd[cmd.index("--extra-index-url") + 1] == _OFFICIAL


def test_pip_install_official_index_does_not_duplicate(tmp_path):
    cmd = _builder(tmp_path).pip_install("numpy", index_url=_OFFICIAL)

    assert cmd[cmd.index("--index-url") + 1] == _OFFICIAL
    assert "--extra-index-url" not in cmd
