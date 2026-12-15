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


def test_no_index_url_keeps_default_pip_behaviour(tmp_path):
    cmd = _builder(tmp_path).pip_install_requirements(tmp_path / "requirements.txt")

    assert "--index-url" not in cmd
    assert "--extra-index-url" not in cmd


def test_extra_args_still_appended(tmp_path):
    cmd = _builder(tmp_path).pip_install_requirements(
        tmp_path / "requirements.txt", index_url=_TUNA, extra_args=["--no-cache-dir"]
    )

    assert cmd[-1] == "--no-cache-dir"
