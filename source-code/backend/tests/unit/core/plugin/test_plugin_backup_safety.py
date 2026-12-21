"""插件备份/恢复与更新互斥安全性回归测试

覆盖 2026-12-21 事故：
- backup_plugin 的排除规则只比较文件名，.git/objects 子文件被逐个复制并报权限错误
- restore_plugin 先删除整个插件目录再复制，失败或并发时把目录删空只剩 .git
- 多线程同时更新同一插件会并发备份/回滚
"""

import sys
import threading
import time
from pathlib import Path

import pytest

_BACKEND_DIR = Path(__file__).resolve().parents[4]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import backend.src.core.plugin.plugin_backup as plugin_backup  # noqa: E402


def _make_plugin(tmp_path: Path) -> Path:
    plugin = tmp_path / "ComfyUI-KJNodes"
    plugin.mkdir()
    (plugin / "__init__.py").write_text("NODE_CLASS_MAPPINGS = {}\n", encoding="utf-8")
    (plugin / "nodes.py").write_text("print('kjnodes')\n", encoding="utf-8")
    (plugin / ".git" / "objects" / "pack").mkdir(parents=True)
    (plugin / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (plugin / ".git" / "objects" / "pack" / "x.pack").write_bytes(b"packdata")
    (plugin / "__pycache__").mkdir()
    (plugin / "__pycache__" / "nodes.cpython-312.pyc").write_bytes(b"pyc")
    return plugin


def test_备份跳过git与缓存目录(tmp_path, monkeypatch):
    monkeypatch.setattr(plugin_backup, "_get_backup_base_dir", lambda: tmp_path / "backups")
    plugin = _make_plugin(tmp_path)

    backup_dir = plugin_backup.backup_plugin(plugin)

    assert backup_dir is not None and backup_dir.exists()
    copied = {p.relative_to(backup_dir).as_posix() for p in backup_dir.rglob("*") if p.is_file()}
    assert copied == {"__init__.py", "nodes.py"}
    plugin_backup.cleanup_backup(backup_dir)


def test_恢复保留git并还原文件(tmp_path, monkeypatch):
    monkeypatch.setattr(plugin_backup, "_get_backup_base_dir", lambda: tmp_path / "backups")
    plugin = _make_plugin(tmp_path)
    backup_dir = plugin_backup.backup_plugin(plugin)
    assert backup_dir is not None

    # 模拟失败的更新改乱工作树：删文件、改文件、加新文件
    (plugin / "__init__.py").unlink()
    (plugin / "nodes.py").write_text("broken\n", encoding="utf-8")
    (plugin / "new_file.py").write_text("new\n", encoding="utf-8")

    assert plugin_backup.restore_plugin(backup_dir, plugin) is True

    assert (plugin / "__init__.py").read_text(encoding="utf-8") == "NODE_CLASS_MAPPINGS = {}\n"
    assert (plugin / "nodes.py").read_text(encoding="utf-8") == "print('kjnodes')\n"
    assert not (plugin / "new_file.py").exists()
    # .git 必须完整保留
    assert (plugin / ".git" / "HEAD").read_text(encoding="utf-8") == "ref: refs/heads/main\n"
    assert (plugin / ".git" / "objects" / "pack" / "x.pack").exists()
    assert not list(tmp_path.glob(".ComfyUI-KJNodes.old-*"))
    assert not list(tmp_path.glob(".ComfyUI-KJNodes.restore-*"))
    plugin_backup.cleanup_backup(backup_dir)


def test_空备份不会清空原目录(tmp_path, monkeypatch):
    monkeypatch.setattr(plugin_backup, "_get_backup_base_dir", lambda: tmp_path / "backups")
    plugin = _make_plugin(tmp_path)
    empty_backup = tmp_path / "backups" / "backup_1_ComfyUI-KJNodes"
    empty_backup.mkdir(parents=True)

    assert plugin_backup.restore_plugin(empty_backup, plugin) is False

    # 原目录原封不动
    assert (plugin / "__init__.py").exists()
    assert (plugin / "nodes.py").exists()
    assert (plugin / ".git" / "HEAD").exists()


def test_备份目录名并发唯一(tmp_path, monkeypatch):
    monkeypatch.setattr(plugin_backup, "_get_backup_base_dir", lambda: tmp_path / "backups")
    plugin = _make_plugin(tmp_path)

    results = []
    errors = []

    def worker():
        try:
            results.append(plugin_backup.backup_plugin(plugin))
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    paths = [p for p in results if p is not None]
    assert len(paths) == 4
    assert len({str(p) for p in paths}) == 4
    for p in paths:
        plugin_backup.cleanup_backup(p)


def test_清理旧备份不删除活跃备份(tmp_path, monkeypatch):
    monkeypatch.setattr(plugin_backup, "_get_backup_base_dir", lambda: tmp_path / "backups")
    base = tmp_path / "backups"
    base.mkdir()
    active = base / "backup_9999999999999999999_ActivePlugin"
    active.mkdir()
    (active / "a.py").write_text("active", encoding="utf-8")
    plugin_backup._mark_backup_active(active)
    try:
        for i in range(15):
            d = base / f"backup_{i}_OldPlugin"
            d.mkdir()
            (d / "a.py").write_text("old", encoding="utf-8")
            time.sleep(0.001)

        plugin_backup.cleanup_old_backups(max_count=5)

        assert active.exists()
    finally:
        plugin_backup._mark_backup_inactive(active)


class _FakeGitUtils:
    def __init__(self):
        self.active = 0
        self.max_active = 0
        self.lock = threading.Lock()

    def is_git_repo(self, path):
        return True

    def pull(self, repo_path, branch, force=False, backup=True, progress_callback=None):
        with self.lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        time.sleep(0.05)
        with self.lock:
            self.active -= 1
        return True, "更新成功"


class _FakeScanner:
    def parse_dependencies(self, path):
        return []


def test_同一插件并发更新被串行化(tmp_path):
    from backend.src.core.plugin.plugin_manager import PluginManager

    manager = object.__new__(PluginManager)
    manager.git_utils = _FakeGitUtils()
    manager.scanner = _FakeScanner()
    manager._plugin_locks = {}
    manager._plugin_locks_guard = threading.Lock()

    plugin_path = tmp_path / "ComfyUI-KJNodes"
    plugin_path.mkdir()
    results = []

    def worker():
        results.append(manager.update_plugin(plugin_path, backup=True))

    threads = [threading.Thread(target=worker) for _ in range(3)]
    start = time.time()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    elapsed = time.time() - start

    assert len(results) == 3 and all(r.success for r in results)
    # 三次耗时 0.05s 的更新必须串行，最大并发只能是 1
    assert manager.git_utils.max_active == 1
    assert elapsed >= 0.12


def test_控制器拒绝同一插件的重复操作():
    from backend.src.core.plugin.plugin_controller import PluginController

    controller = object.__new__(PluginController)
    controller._plugin_op_locks = {}
    controller._plugin_op_locks_guard = threading.Lock()

    lock = controller._try_lock_plugin_operation("ComfyUI-KJNodes")
    assert lock is not None
    assert controller._try_lock_plugin_operation("ComfyUI-KJNodes") is None
    assert controller._try_lock_plugin_operation("comfyui-kjnodes") is None
    lock.release()
    again = controller._try_lock_plugin_operation("comfyui-kjnodes")
    assert again is not None
    again.release()
