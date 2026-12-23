"""安装任务池单元测试：排队、并发上限、pip 串行、取消与队列查询。"""

import threading
import time
from pathlib import Path

import pytest

from backend.src.core.marketplace.installation_engine import InstallationEngine
from backend.src.core.marketplace.install_task_pool import (
    CANCELLED_MESSAGE,
    WAITING_DEPS_MESSAGE,
    InstallTaskPool,
)
from backend.src.core.marketplace.logger import MarketplaceLogger
from backend.src.core.marketplace.models import InstallStage, InstallStatus


def _wait_until(predicate, timeout: float = 5.0) -> None:
    """轮询等待条件成立，超时则让测试失败而不是空等。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("等待任务状态超时")


@pytest.fixture
def engine(tmp_path, monkeypatch):
    """构造隔离的安装引擎：安装日志写入临时目录，不触碰真实用户数据。"""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    monkeypatch.setattr(
        MarketplaceLogger,
        "create_install_log_file",
        staticmethod(lambda plugin_name: log_dir / f"{plugin_name}.log"),
    )
    monkeypatch.setattr(MarketplaceLogger, "write_to_install_log", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(MarketplaceLogger, "write_exception", staticmethod(lambda *a, **k: None))

    install_engine = InstallationEngine()
    yield install_engine
    if install_engine._task_pool is not None:
        install_engine._task_pool.shutdown(wait=False)


def _patch_clone(install_engine: InstallationEngine, behavior=None) -> None:
    """替换 git 克隆：创建插件目录，按需写 requirements.txt。"""

    def fake_clone(github_url, target_dir, log_file, task_id, progress_callback):
        if behavior is not None:
            return behavior(github_url, target_dir, progress_callback)
        plugin_name = github_url.rstrip("/").split("/")[-1].replace(".git", "")
        plugin_dir = Path(target_dir) / plugin_name
        plugin_dir.mkdir(parents=True, exist_ok=True)
        progress_callback(100.0)
        return True

    install_engine._clone_repository = fake_clone


def _patch_deps_install(install_engine: InstallationEngine, behavior=None) -> None:
    def fake_install(plugin_dir, python_path, log_file, task_id, progress_callback):
        if behavior is not None:
            return behavior(plugin_dir, progress_callback)
        progress_callback("numpy", 100.0)
        return True

    install_engine._install_dependencies = fake_install


class TestQueueBasics:
    def test_submit_returns_pending_and_runs_to_success(self, engine, tmp_path):
        _patch_clone(engine)
        _patch_deps_install(engine)
        target = tmp_path / "custom_nodes"
        target.mkdir()
        # 写入 requirements.txt，覆盖依赖安装阶段
        plugin_dir = target / "PluginA"
        plugin_dir.mkdir()
        (plugin_dir / "requirements.txt").write_text("numpy", encoding="utf-8")

        result = engine.get_task_pool().submit(
            github_url="https://github.com/test/PluginA",
            target_dir=target,
            python_path=tmp_path / "python.exe",
            auto_install_deps=True,
        )

        assert result["success"] is True
        task_id = result["task_id"]
        assert result["status"] == InstallStatus.PENDING.value

        _wait_until(lambda: engine.get_progress(task_id)["status"] == InstallStatus.SUCCESS.value)
        snapshot = engine.get_tasks()
        assert snapshot["running"] == 0
        assert snapshot["queued"] == 0
        assert snapshot["max_workers"] == 3
        assert snapshot["tasks"][0]["plugin_name"] == "PluginA"
        assert snapshot["tasks"][0]["progress"] == 100.0

    def test_duplicate_active_plugin_is_rejected(self, engine, tmp_path):
        release = threading.Event()
        _patch_clone(engine, lambda url, target, cb: release.wait(3.0) or True)
        target = tmp_path / "custom_nodes"
        target.mkdir()

        first = engine.get_task_pool().submit(
            github_url="https://github.com/test/PluginDup",
            target_dir=target,
            python_path=tmp_path / "python.exe",
            auto_install_deps=False,
        )
        second = engine.get_task_pool().submit(
            github_url="https://github.com/test/PluginDup.git",
            target_dir=target,
            python_path=tmp_path / "python.exe",
            auto_install_deps=False,
        )
        release.set()

        assert first["success"] is True
        assert second["success"] is False
        assert second["existing_task_id"] == first["task_id"]
        _wait_until(lambda: engine.get_progress(first["task_id"])["status"] == InstallStatus.SUCCESS.value)

    def test_auto_install_deps_false_finishes_after_clone(self, engine, tmp_path):
        _patch_clone(engine)
        target = tmp_path / "custom_nodes"
        target.mkdir()

        result = engine.get_task_pool().submit(
            github_url="https://github.com/test/PluginNoDeps",
            target_dir=target,
            python_path=tmp_path / "python.exe",
            auto_install_deps=False,
        )

        _wait_until(lambda: engine.get_progress(result["task_id"])["status"] == InstallStatus.SUCCESS.value)
        assert engine.get_progress(result["task_id"])["stage"] == InstallStage.SUCCESS.value

    def test_clone_failure_marks_failed(self, engine, tmp_path):
        _patch_clone(engine, lambda url, target, cb: False)
        target = tmp_path / "custom_nodes"
        target.mkdir()

        result = engine.get_task_pool().submit(
            github_url="https://github.com/test/PluginFail",
            target_dir=target,
            python_path=tmp_path / "python.exe",
            auto_install_deps=True,
        )

        _wait_until(lambda: engine.get_progress(result["task_id"])["status"] == InstallStatus.FAILED.value)
        assert engine.get_progress(result["task_id"])["error_message"] == "Git 克隆失败"

    def test_extract_plugin_name_handles_git_suffix_and_slash(self):
        from backend.src.core.marketplace.install_task_pool import extract_plugin_name

        assert extract_plugin_name("https://github.com/owner/Repo/") == "Repo"
        assert extract_plugin_name("https://github.com/owner/Repo.git") == "Repo"


class TestQueueConcurrency:
    def test_max_workers_limits_parallel_tasks(self, engine, tmp_path):
        release = threading.Event()
        running = []
        running_lock = threading.Lock()

        def blocking_clone(url, target, cb):
            with running_lock:
                running.append(url)
            release.wait(3.0)
            return True

        _patch_clone(engine, blocking_clone)
        pool = InstallTaskPool(engine, max_workers=2)
        engine._task_pool = pool
        target = tmp_path / "custom_nodes"
        target.mkdir()

        task_ids = []
        for index in range(4):
            result = pool.submit(
                github_url=f"https://github.com/test/Plugin{index}",
                target_dir=target,
                python_path=tmp_path / "python.exe",
                auto_install_deps=False,
            )
            task_ids.append(result["task_id"])

        _wait_until(lambda: engine.get_tasks()["running"] == 2)
        snapshot = engine.get_tasks()
        assert snapshot["queued"] == 2
        assert len(running) == 2

        release.set()
        _wait_until(lambda: all(engine.get_progress(tid)["status"] == InstallStatus.SUCCESS.value for tid in task_ids))
        pool.shutdown(wait=True)

    def test_dependency_install_is_serialized_by_pip_lock(self, engine, tmp_path):
        active_deps = 0
        max_active = 0
        guard = threading.Lock()
        first_started = threading.Event()
        release_first = threading.Event()

        _patch_clone(engine)
        order = {"count": 0}

        def fake_deps(plugin_dir, callback):
            nonlocal active_deps, max_active
            with guard:
                active_deps += 1
                max_active = max(max_active, active_deps)
                order["count"] += 1
                current = order["count"]
            if current == 1:
                first_started.set()
                release_first.wait(3.0)
            with guard:
                active_deps -= 1
            return True

        _patch_deps_install(engine, fake_deps)
        target = tmp_path / "custom_nodes"
        target.mkdir()
        for name in ("PluginOne", "PluginTwo"):
            (target / name).mkdir()
            (target / name / "requirements.txt").write_text("numpy", encoding="utf-8")

        pool = InstallTaskPool(engine, max_workers=2)
        engine._task_pool = pool
        first = pool.submit("https://github.com/test/PluginOne", target, tmp_path / "python.exe", True)
        second = pool.submit("https://github.com/test/PluginTwo", target, tmp_path / "python.exe", True)

        assert first_started.wait(3.0)
        # 未拿到 pip 锁的任务应停在锁外等待，并向前端推送等待提示
        _wait_until(
            lambda: any(
                engine.get_progress(tid)["current_package"] == WAITING_DEPS_MESSAGE
                for tid in (first["task_id"], second["task_id"])
            )
        )
        waiting_id = first["task_id"] if engine.get_progress(first["task_id"])["current_package"] == WAITING_DEPS_MESSAGE else second["task_id"]
        assert engine.get_progress(waiting_id)["status"] == InstallStatus.RUNNING.value
        release_first.set()

        _wait_until(lambda: all(engine.get_progress(tid)["status"] == InstallStatus.SUCCESS.value for tid in (first["task_id"], second["task_id"])))
        assert max_active == 1
        pool.shutdown(wait=True)


class TestQueueCancel:
    def test_cancel_queued_task_skips_execution(self, engine, tmp_path):
        release = threading.Event()
        executed = []

        def blocking_clone(url, target, cb):
            release.wait(3.0)
            return True

        _patch_clone(engine, blocking_clone)
        pool = InstallTaskPool(engine, max_workers=1)
        engine._task_pool = pool
        target = tmp_path / "custom_nodes"
        target.mkdir()

        running = pool.submit("https://github.com/test/PluginBusy", target, tmp_path / "python.exe", False)
        queued = pool.submit("https://github.com/test/PluginWait", target, tmp_path / "python.exe", False)

        # 排队中的任务可直接取消，不进入执行
        result = engine.cancel_installation(queued["task_id"])
        assert result["success"] is True
        snapshot = engine.get_progress(queued["task_id"])
        assert snapshot["status"] == InstallStatus.FAILED.value
        assert snapshot["error_message"] == CANCELLED_MESSAGE

        release.set()
        _wait_until(lambda: engine.get_progress(running["task_id"])["status"] == InstallStatus.SUCCESS.value)
        time.sleep(0.2)
        assert engine.get_progress(queued["task_id"])["error_message"] == CANCELLED_MESSAGE
        assert executed == []
        pool.shutdown(wait=True)

    def test_cancel_missing_task_returns_error(self, engine):
        result = engine.cancel_installation("not-exist")
        assert result["success"] is False
        assert "任务不存在" in result["error"]


class TestTasksSnapshot:
    def test_get_tasks_orders_running_before_finished(self, engine, tmp_path):
        release = threading.Event()
        _patch_clone(engine, lambda url, target, cb: release.wait(3.0) or True)
        pool = InstallTaskPool(engine, max_workers=1)
        engine._task_pool = pool
        target = tmp_path / "custom_nodes"
        target.mkdir()

        active = pool.submit(
            "https://github.com/test/PluginActive",
            target,
            tmp_path / "python.exe",
            False,
        )
        _wait_until(lambda: engine.get_progress(active["task_id"])["status"] == InstallStatus.RUNNING.value)

        queued = pool.submit(
            "https://github.com/test/PluginQueued",
            target,
            tmp_path / "python.exe",
            False,
        )
        engine.cancel_installation(queued["task_id"])

        snapshot = engine.get_tasks()
        assert snapshot["running"] == 1
        assert snapshot["queued"] == 0
        assert snapshot["tasks"][0]["task_id"] == active["task_id"]
        assert snapshot["tasks"][1]["task_id"] == queued["task_id"]
        release.set()
        _wait_until(lambda: engine.get_progress(active["task_id"])["status"] == InstallStatus.SUCCESS.value)
        pool.shutdown(wait=True)

    def test_has_active_installation_includes_pending(self, engine, tmp_path):
        release = threading.Event()
        _patch_clone(engine, lambda url, target, cb: release.wait(3.0) or True)
        target = tmp_path / "custom_nodes"
        target.mkdir()

        assert engine.has_active_installation() is False
        result = engine.get_task_pool().submit(
            "https://github.com/test/PluginPending",
            target,
            tmp_path / "python.exe",
            False,
        )
        assert engine.has_active_installation() is True
        assert engine.get_active_task_id() == result["task_id"]
        release.set()
        _wait_until(lambda: engine.has_active_installation() is False)

    def test_completed_tasks_are_pruned_to_limit(self, engine, tmp_path, monkeypatch):
        from backend.src.core.plugin import plugin_task_pool as pool_module

        monkeypatch.setattr(pool_module, "MAX_COMPLETED_TASKS", 2)
        _patch_clone(engine)
        target = tmp_path / "custom_nodes"
        target.mkdir()

        for index in range(4):
            result = engine.get_task_pool().submit(
                f"https://github.com/test/PluginPrune{index}",
                target,
                tmp_path / "python.exe",
                False,
            )
            _wait_until(lambda tid=result["task_id"]: engine.get_progress(tid)["status"] == InstallStatus.SUCCESS.value)

        snapshot = engine.get_tasks()
        assert len(snapshot["tasks"]) == 2
        assert {task["plugin_name"] for task in snapshot["tasks"]} == {"PluginPrune2", "PluginPrune3"}
