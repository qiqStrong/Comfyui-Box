"""版本切换弹窗日志：读取已有依赖安装日志文件

需求（2026-12-16）：版本切换弹窗展示依赖安装日志。
日志内容沿用依赖管理器已有的 requirements_log_*.log，不新建额外日志文件。
"""

import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.core.dependency_manager import DependencyManager  # noqa: E402
from backend.src.bridge.controllers.version_controller import VersionController  # noqa: E402


def test_no_log_file_returns_failure():
    dm = DependencyManager()
    result = dm.get_current_update_log()
    assert result["success"] is False
    assert result["content"] == ""


def test_reads_existing_log_file_content(tmp_path):
    log_file = tmp_path / "requirements_log_2026_12_16_17_00_00.log"
    log_file.write_text("=== ComfyUI 依赖更新日志 ===\nCollecting torch\n", encoding="utf-8")

    dm = DependencyManager()
    dm._current_update_log_file = log_file

    result = dm.get_current_update_log()
    assert result["success"] is True
    assert "Collecting torch" in result["content"]
    assert result["log_file"] == str(log_file)
    # 不额外创建文件
    assert sorted(p.name for p in tmp_path.iterdir()) == [log_file.name]


def test_missing_log_file_returns_failure(tmp_path):
    dm = DependencyManager()
    dm._current_update_log_file = tmp_path / "not_exists.log"
    result = dm.get_current_update_log()
    assert result["success"] is False


def test_controller_delegates_to_dependency_manager():
    ctrl = VersionController()
    ctrl._init_managers = lambda: None
    fake_dm = DependencyManager()
    fake_dm.get_current_update_log = lambda: {
        "success": True,
        "content": "line1\n",
        "log_file": "x.log",
    }
    ctrl._dependency_manager = fake_dm

    result = ctrl.get_dependency_update_log()
    assert result["success"] is True
    assert result["content"] == "line1\n"


def test_controller_without_dependency_manager():
    ctrl = VersionController()
    ctrl._init_managers = lambda: None
    ctrl._dependency_manager = None
    result = ctrl.get_dependency_update_log()
    assert result["success"] is False
