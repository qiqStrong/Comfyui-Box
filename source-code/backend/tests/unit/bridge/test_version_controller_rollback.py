"""版本切换后依赖安装失败的回退逻辑测试

对应缺陷（2026-12-15 用户报「更新没成功却显示到了新版，页面还有报错」）：
旧版流程里 originalCommit 由前端保管，一旦后端取不到（仓库引用损坏时
rev-parse HEAD 直接失败），依赖安装失败后既没有回退，环境配置里又已经
写成了新版本号，界面就显示成"新版已生效但一堆报错"。

现在切换现场由后端记录，依赖安装失败时后端自己回退并同步环境版本信息。
"""

import sys
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.bridge.controllers.version_controller import VersionController  # noqa: E402

_ORIGINAL = "1" * 40
_TARGET = "2" * 40


class _FakeGitManager:
    def __init__(self, switch_success=True, head=_ORIGINAL):
        self.switch_success = switch_success
        self.head = head
        self.rollbacks = []

    def get_current_commit(self):
        return self.head

    def switch_version(self, version_id, force=False):
        if not self.switch_success:
            return {"success": False, "message": "切换失败"}
        self.head = _TARGET
        return {"success": True, "message": "版本切换成功"}

    def resolve_commit(self, ref):
        return _TARGET

    def rollback_to_commit(self, commit_hash):
        self.rollbacks.append(commit_hash)
        self.head = commit_hash
        return {"success": True, "message": "回退成功"}


class _FakeDependencyManager:
    def __init__(self, need_update=True, update_result=None):
        self.need_update = need_update
        self.update_result = update_result or {"success": True, "message": "ok"}
        self.update_calls = 0

    def check_dependency_changes(self):
        return self.need_update

    def update_dependencies(self):
        self.update_calls += 1
        if isinstance(self.update_result, Exception):
            raise self.update_result
        return dict(self.update_result)


@pytest.fixture
def controller(monkeypatch):
    monkeypatch.setattr("backend.src.utils.test_isolation.guard_write", lambda action: None)
    ctrl = VersionController()
    ctrl._init_managers = lambda: None  # 不读真实环境配置
    ctrl._refresh_environment_version_info = MagicMock()
    ctrl._git_manager = _FakeGitManager()
    ctrl._dependency_manager = _FakeDependencyManager()
    return ctrl


def _switch(ctrl):
    return ctrl.switch_version("v0.49.0", "stable")


def test_switch_with_dependency_update_records_original_commit(controller):
    result = _switch(controller)

    assert result["success"] is True
    assert result["needDependencyUpdate"] is True
    assert result["originalCommit"] == _ORIGINAL
    assert controller._pending_switch["original_commit"] == _ORIGINAL
    assert controller._pending_switch["target_commit"] == _TARGET


def test_dependency_failure_rolls_back_and_reports_it(controller):
    controller._dependency_manager.update_result = {"success": False, "message": "依赖更新失败，返回码: 1"}
    _switch(controller)

    result = controller.update_dependencies()

    assert result["success"] is False
    assert result["rolled_back"] is True
    assert result["rollback_commit"] == _ORIGINAL
    assert controller._git_manager.rollbacks == [_ORIGINAL]
    # 切换成功后刷新一次，回退后再刷新一次，环境版本号才不会被写成新版
    assert controller._refresh_environment_version_info.call_count == 2
    assert controller._pending_switch is None


def test_dependency_exception_also_rolls_back(controller):
    controller._dependency_manager.update_result = RuntimeError("pip 崩了")
    _switch(controller)

    result = controller.update_dependencies()

    assert result["success"] is False
    assert result["rolled_back"] is True
    assert controller._git_manager.rollbacks == [_ORIGINAL]


def test_standalone_dependency_failure_does_not_roll_back(controller):
    controller._dependency_manager.update_result = {"success": False, "message": "失败"}

    result = controller.update_dependencies()

    assert result["success"] is False
    assert "rolled_back" not in result
    assert controller._git_manager.rollbacks == []


def test_successful_dependency_update_clears_pending_switch(controller):
    _switch(controller)

    assert controller.update_dependencies()["success"] is True
    assert controller._pending_switch is None

    controller._dependency_manager.update_result = {"success": False, "message": "失败"}
    result = controller.update_dependencies()
    assert "rolled_back" not in result
    assert controller._git_manager.rollbacks == []


def test_expired_pending_switch_is_ignored(controller):
    _switch(controller)
    controller._pending_switch["created_at"] = time.time() - VersionController.PENDING_SWITCH_TTL - 1
    controller._dependency_manager.update_result = {"success": False, "message": "失败"}

    result = controller.update_dependencies()

    assert "rolled_back" not in result
    assert controller._git_manager.rollbacks == []


def test_pending_switch_ignored_when_head_moved_on(controller):
    _switch(controller)
    controller._git_manager.head = "3" * 40  # 用户之后又切了别的版本
    controller._dependency_manager.update_result = {"success": False, "message": "失败"}

    result = controller.update_dependencies()

    assert "rolled_back" not in result
    assert controller._git_manager.rollbacks == []


def test_no_dependency_update_needed_leaves_no_pending_switch(controller):
    controller._dependency_manager.need_update = False

    result = _switch(controller)

    assert result["needDependencyUpdate"] is False
    assert controller._pending_switch is None


def test_failed_git_switch_leaves_no_pending_switch(controller):
    controller._git_manager.switch_success = False

    result = _switch(controller)

    assert result["success"] is False
    assert controller._pending_switch is None


def test_explicit_rollback_clears_pending_switch(controller):
    _switch(controller)

    assert controller.rollback_version(_ORIGINAL)["success"] is True
    assert controller._pending_switch is None

    controller._dependency_manager.update_result = {"success": False, "message": "失败"}
    result = controller.update_dependencies()
    assert "rolled_back" not in result


def test_missing_original_commit_does_not_roll_back(controller):
    controller._git_manager.head = None  # 切换前取不到 HEAD
    _switch(controller)
    controller._git_manager.head = _TARGET
    controller._dependency_manager.update_result = {"success": False, "message": "失败"}

    result = controller.update_dependencies()

    assert "rolled_back" not in result
    assert controller._git_manager.rollbacks == []
