"""统一插件操作任务池测试：同插件串行、跨类型协作、取消与共享 pip 锁。"""

import threading
import time
from pathlib import Path

import pytest

from backend.src.core.marketplace.installation_engine import InstallationEngine
from backend.src.core.plugin.plugin_controller import PluginController
from backend.src.core.plugin.plugin_locks import PIP_INSTALL_LOCK
from backend.src.core.plugin.plugin_task_pool import (
    CANCELLED_MESSAGE,
    PluginTaskPool,
)
from backend.src.core.plugin.task_models import InstallStatus, PluginOperation


def _wait_until(predicate, timeout=4.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("等待条件超时")


@pytest.fixture
def pool():
    p = PluginTaskPool(max_workers=2)
    yield p
    p.shutdown(wait=False)


@pytest.fixture
def controller(tmp_path, pool, monkeypatch):
    ctrl = PluginController(
        cache_dir=tmp_path / "cache",
        git_path="git",
        python_path=tmp_path / "python.exe",
        task_pool=pool,
    )
    ctrl.current_env_id = "env-test"
    custom_nodes = tmp_path / "comfyui" / "custom_nodes"
    custom_nodes.mkdir(parents=True)
    ctrl.custom_nodes_paths = [custom_nodes]
    ctrl.primary_custom_nodes_path = custom_nodes

    # 打桩内部执行体，专注验证统一调度、串行、取消与结果映射
    monkeypatch.setattr(
        ctrl,
        "_update_plugin_unlocked",
        lambda name, **kwargs: {"success": True, "message": "更新成功", "plugin": {"name": name}},
    )
    monkeypatch.setattr(
        ctrl,
        "_uninstall_plugin_unlocked",
        lambda name: {"success": True, "message": "卸载成功", "removed": True, "plugin_name": name},
    )
    monkeypatch.setattr(
        ctrl,
        "_toggle_plugin_enabled_unlocked",
        lambda name, enabled: {"success": True, "message": "插件已启用" if enabled else "插件已禁用", "plugin": {"name": name}},
    )
    monkeypatch.setattr(
        ctrl,
        "_switch_branch_unlocked",
        lambda name, branch, commit_hash=None, commit_date=None: {"success": True, "message": "切换成功", "plugin": {"name": name}},
    )
    monkeypatch.setattr(
        ctrl,
        "_switch_plugin_version_unlocked",
        lambda name, commit_hash, **kwargs: {"success": True, "message": "切换成功", "plugin": {"name": name}},
    )
    monkeypatch.setattr(
        ctrl,
        "_install_dependency_unlocked",
        lambda plugin_name, package, version="", python_path=None, pip_options=None: {
            "success": True, "message": "安装成功", "installed": True, "installed_version": version, "log_file": None,
        },
    )
    return ctrl


class TestSamePluginSerialization:
    def test_update_then_uninstall_same_plugin_runs_fifo(self, controller, monkeypatch):
        events = []
        release = threading.Event()

        def slow_update(name, **kwargs):
            events.append("update_start")
            release.wait(3.0)
            events.append("update_end")
            return {"success": True, "message": "更新成功", "plugin": {"name": name}}

        monkeypatch.setattr(controller, "_update_plugin_unlocked", slow_update)
        uninstall_events = []

        def fake_uninstall(name):
            uninstall_events.append("uninstall_start")
            return {"success": True, "message": "卸载成功", "removed": True, "plugin_name": name}

        monkeypatch.setattr(controller, "_uninstall_plugin_unlocked", fake_uninstall)

        first = controller.submit_update_plugin("PluginA")
        assert first["success"] is True
        assert first["status"] == "pending"
        _wait_until(lambda: events == ["update_start"])

        duplicate = controller.submit_update_plugin("PluginA")
        assert duplicate["success"] is False
        assert duplicate["existing_task_id"] == first["task_id"]

        queued = controller.submit_uninstall_plugin("PluginA")
        assert queued["success"] is True
        assert queued["status"] == "pending"
        # 同插件卸载必须等待更新结束
        time.sleep(0.15)
        assert uninstall_events == []
        snapshot = controller.get_plugin_tasks()
        assert snapshot["running"] == 1
        assert snapshot["queued"] == 1
        assert snapshot["tasks"][0]["operation"] == "update"
        assert snapshot["tasks"][1]["operation"] == "uninstall"

        release.set()
        _wait_until(lambda: len(events) == 2 and uninstall_events == ["uninstall_start"])
        task_update = controller.task_pool.wait_for_task(first["task_id"])
        task_uninstall = controller.task_pool.wait_for_task(queued["task_id"])
        assert events == ["update_start", "update_end"]
        assert task_update is not None and task_update.status == InstallStatus.SUCCESS
        assert task_uninstall is not None and task_uninstall.status == InstallStatus.SUCCESS
        assert task_uninstall.result["removed"] is True

    def test_different_plugins_can_run_in_parallel(self, controller, monkeypatch):
        started = []
        release = threading.Event()

        def fake_update(name, **kwargs):
            started.append(name)
            release.wait(3.0)
            return {"success": True, "message": "更新成功", "plugin": {"name": name}}

        monkeypatch.setattr(controller, "_update_plugin_unlocked", fake_update)

        first = controller.submit_update_plugin("PluginA")
        second = controller.submit_update_plugin("PluginB")
        assert first["success"] and second["success"]
        _wait_until(lambda: len(started) == 2)
        snapshot = controller.get_plugin_tasks()
        assert snapshot["running"] == 2
        release.set()
        assert controller.task_pool.wait_for_task(first["task_id"]).status == InstallStatus.SUCCESS
        assert controller.task_pool.wait_for_task(second["task_id"]).status == InstallStatus.SUCCESS

    def test_toggle_and_switch_use_same_plugin_queue(self, controller, monkeypatch):
        events = []
        release = threading.Event()

        def slow_toggle(name, enabled):
            events.append(("toggle", enabled))
            release.wait(3.0)
            return {"success": True, "message": "ok", "plugin": {"name": name}}

        monkeypatch.setattr(controller, "_toggle_plugin_enabled_unlocked", slow_toggle)

        first = controller.submit_toggle_plugin_enabled("PluginToggle", False)
        second = controller.submit_toggle_plugin_enabled("PluginToggle.disabled", True)
        assert first["success"] is True
        assert second["success"] is False  # 同操作进行中，拒绝重复提交

        release.set()
        controller.task_pool.wait_for_task(first["task_id"])
        assert events == [("toggle", False)]

        switch = controller.submit_switch_branch("PluginToggle", "main")
        assert switch["success"] is True
        assert controller.task_pool.wait_for_task(switch["task_id"]).status == InstallStatus.SUCCESS


class TestCancellation:
    def test_cancel_queued_different_operation(self, controller, monkeypatch):
        release = threading.Event()
        executed = []

        def slow_update(name, **kwargs):
            release.wait(3.0)
            return {"success": True, "message": "更新成功"}

        def fake_uninstall(name):
            executed.append(name)
            return {"success": True, "message": "卸载成功", "removed": True}

        monkeypatch.setattr(controller, "_update_plugin_unlocked", slow_update)
        monkeypatch.setattr(controller, "_uninstall_plugin_unlocked", fake_uninstall)

        update_res = controller.submit_update_plugin("PluginX")
        _wait_until(lambda: controller.task_pool.get_task(update_res["task_id"]).status == InstallStatus.RUNNING)
        uninstall_res = controller.submit_uninstall_plugin("PluginX")
        cancelled = controller.cancel_plugin_task(uninstall_res["task_id"])
        assert cancelled["success"] is True
        task = controller.task_pool.get_task(uninstall_res["task_id"])
        assert task.status == InstallStatus.FAILED
        assert task.error_message == CANCELLED_MESSAGE

        release.set()
        assert controller.task_pool.wait_for_task(update_res["task_id"]).status == InstallStatus.SUCCESS
        time.sleep(0.1)
        assert executed == []

    def test_running_non_install_task_cannot_be_cancelled(self, controller, monkeypatch):
        release = threading.Event()

        def slow_update(name, **kwargs):
            release.wait(3.0)
            return {"success": True, "message": "更新成功"}

        monkeypatch.setattr(controller, "_update_plugin_unlocked", slow_update)
        res = controller.submit_update_plugin("PluginY")
        _wait_until(lambda: controller.task_pool.get_task(res["task_id"]).status == InstallStatus.RUNNING)

        cancelled = controller.cancel_plugin_task(res["task_id"])
        assert cancelled["success"] is False
        assert "无法取消" in cancelled["error"]
        release.set()
        assert controller.task_pool.wait_for_task(res["task_id"]).status == InstallStatus.SUCCESS


class TestResultMapping:
    def test_sync_update_returns_original_result_dict(self, controller):
        result = controller.update_plugin("PluginSync")
        assert result["success"] is True
        assert result["message"] == "更新成功"
        assert result["plugin"] == {"name": "PluginSync"}

    def test_failed_operation_marks_task_failed_and_returns_error(self, controller, monkeypatch):
        monkeypatch.setattr(
            controller,
            "_update_plugin_unlocked",
            lambda name, **kwargs: {"success": False, "error": "本地修改冲突", "message": "更新失败"},
        )
        submitted = controller.submit_update_plugin("PluginFail")
        task = controller.task_pool.wait_for_task(submitted["task_id"])
        assert task.status == InstallStatus.FAILED
        assert "本地修改冲突" in task.error_message
        assert task.result["success"] is False

        sync_result = controller.update_plugin("PluginFail2")
        assert sync_result["success"] is False
        assert "本地修改冲突" in sync_result["error"]

    def test_async_methods_return_pending_task_and_metadata(self, controller):
        for submitted, operation in [
            (controller.submit_update_plugin("PluginMetaA"), PluginOperation.UPDATE),
            (controller.submit_uninstall_plugin("PluginMetaB"), PluginOperation.UNINSTALL),
            (controller.submit_toggle_plugin_enabled("PluginMetaC", False), PluginOperation.TOGGLE),
            (controller.submit_switch_branch("PluginMetaD", "main"), PluginOperation.SWITCH_BRANCH),
            (controller.submit_switch_plugin_version("PluginMetaE", "abc123"), PluginOperation.SWITCH_VERSION),
            (controller.submit_install_dependency("PluginMetaF", "numpy"), PluginOperation.INSTALL_DEPENDENCY),
        ]:
            assert submitted["success"] is True
            task = controller.task_pool.wait_for_task(submitted["task_id"])
            assert task is not None and task.operation == operation
            assert task.status == InstallStatus.SUCCESS
            assert task.to_dict()["operation"] == operation.value

    def test_batch_update_submits_individual_tasks_and_summary(self, controller, tmp_path):
        # 写入带更新的缓存
        from backend.src.core.plugin.models import PluginInfo

        plugin = PluginInfo(name="PluginBatch", path=tmp_path / "custom_nodes" / "PluginBatch", is_git_repo=True, has_update=True)
        controller.cache.save_plugins_cache("env-test", [plugin])
        submitted = controller.submit_update_all_plugins()
        assert submitted["success"] is True
        assert submitted["total"] == 1
        assert len(submitted["task_ids"]) == 1
        task = controller.task_pool.wait_for_task(submitted["task_ids"][0])
        assert task.status == InstallStatus.SUCCESS

        # 等任务清理后再走一次同步批量更新，验证旧接口返回结构
        assert controller.task_pool.wait_for_task(submitted["task_ids"][0]).status == InstallStatus.SUCCESS
        sync_result = controller.update_all_plugins()
        assert sync_result["success"] is True
        assert sync_result["summary"]["total"] == 1
        assert sync_result["results"][0]["plugin_name"] == "PluginBatch"


class TestCrossSubsystemCoordination:
    def test_install_and_update_same_plugin_are_serialized(self, tmp_path, pool, controller, monkeypatch):
        engine = InstallationEngine(task_pool=pool)
        target_dir = tmp_path / "custom_nodes"
        target_dir.mkdir()
        clone_started = threading.Event()
        release_clone = threading.Event()
        events = []

        def fake_clone(github_url, target, log_file, task_id, progress_callback):
            events.append("clone_start")
            clone_started.set()
            release_clone.wait(3.0)
            events.append("clone_end")
            progress_callback(100.0)
            return True

        def fake_update(name, **kwargs):
            events.append("update_start")
            return {"success": True, "message": "更新成功", "plugin": {"name": name}}

        monkeypatch.setattr(engine, "_clone_repository", fake_clone)
        monkeypatch.setattr(controller, "_update_plugin_unlocked", fake_update)

        installed = engine.get_task_pool().submit(
            github_url="https://github.com/test/CrossPlugin",
            target_dir=target_dir,
            python_path=tmp_path / "python.exe",
            auto_install_deps=False,
        )
        assert installed["success"] is True
        assert clone_started.wait(3.0)

        # 安装尚未结束时对同插件提交更新：应进入排队而不是并发执行
        update_res = controller.submit_update_plugin("CrossPlugin")
        assert update_res["success"] is True
        time.sleep(0.15)
        assert events == ["clone_start"]

        snapshot = engine.get_tasks()
        assert snapshot["running"] == 1 and snapshot["queued"] == 1
        operations = {task["operation"] for task in snapshot["tasks"]}
        assert operations == {"install", "update"}

        release_clone.set()
        assert pool.wait_for_task(installed["task_id"]).status == InstallStatus.SUCCESS
        assert pool.wait_for_task(update_res["task_id"]).status == InstallStatus.SUCCESS
        assert events == ["clone_start", "clone_end", "update_start"]

    def test_shared_pip_lock_is_used_by_dependency_manager_and_engine(self, tmp_path, pool):
        from backend.src.core.plugin import dependency_manager

        engine = InstallationEngine(task_pool=pool)
        assert dependency_manager._install_lock is PIP_INSTALL_LOCK
        assert engine.pip_lock is PIP_INSTALL_LOCK
        assert pool.pip_lock is PIP_INSTALL_LOCK
