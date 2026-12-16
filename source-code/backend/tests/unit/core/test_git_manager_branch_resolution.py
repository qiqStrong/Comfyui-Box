"""核心管理（版本管理）分支解析与并发 fetch 修复测试

覆盖 2026-12-16 定位到的缺陷（用户报「核心管理还是有问题」）：

1. 本地仓库分支是 main、远端默认分支是 master 时，开发版列表用
   `origin/main` 永远解析失败，页面顶部一直显示「远程分支 'origin/main' 不存在」。
2. 页面加载同时触发 stable / dev 后台更新，多个 `git fetch` 并发更新
   refs/remotes/origin/* 撞锁，报 `cannot lock ref ... is at X but expected Y`。
3. `rev-parse origin/main` 的正常 "unknown revision" 被误判为仓库损坏并触发引用清理。
"""

import sys
import threading
import time
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.core import git_manager as gm_module  # noqa: E402
from backend.src.core.git_manager import (  # noqa: E402
    GitManager,
    _is_ref_lock_conflict_error,
)

_LOCK_CONFLICT_ERROR = (
    "error: cannot lock ref 'refs/remotes/origin/master': is at "
    "d01a94788a03b30ee1772a764e438686dcdc0408 but expected "
    "ab484cc136acd2a30cac1dfee1e4face3729f859\n"
    " ! ab484cc13..d01a94788  master -> origin/master  (unable to update local ref)"
)


def _make_manager(tmp_path, monkeypatch) -> GitManager:
    monkeypatch.setattr(GitManager, "_find_git_executable", lambda self: "git")
    monkeypatch.setattr(
        GitManager, "_get_proxy_config", lambda self: {"HTTP_PROXY": "", "HTTPS_PROXY": ""}
    )
    return GitManager(str(tmp_path))


# ------------------------------------------------------------ 错误识别


def test_ref_lock_conflict_error_is_recognized():
    assert _is_ref_lock_conflict_error(_LOCK_CONFLICT_ERROR) is True
    assert _is_ref_lock_conflict_error("fatal: unable to update local ref") is True
    assert _is_ref_lock_conflict_error("fatal: could not resolve host: github.com") is False
    assert _is_ref_lock_conflict_error("") is False


def test_fetch_ref_error_includes_lock_conflict():
    manager = GitManager()
    assert manager._is_fetch_ref_error(_LOCK_CONFLICT_ERROR) is True
    assert manager._is_fetch_ref_error("incorrect old value provided") is True
    assert manager._is_fetch_ref_error("fatal: unable to access: connection timed out") is False


def test_missing_remote_branch_is_not_broken_repo():
    """rev-parse origin/main 的 unknown revision 是正常缺失分支，不是仓库损坏。"""
    manager = GitManager()
    error = (
        "fatal: ambiguous argument 'origin/main': unknown revision or path not in "
        "the working tree."
    )
    assert manager._is_broken_repo_error(error) is False
    assert manager._is_broken_repo_error("fatal: bad object refs/heads/main") is True


# ------------------------------------------------------------ 分支解析


def test_resolve_remote_branch_falls_back_to_origin_head(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(manager, "_current_branch_name", lambda: "main")
    monkeypatch.setattr(manager, "_remote_branch_exists", lambda name: name == "master")
    monkeypatch.setattr(
        manager,
        "_run_git_command",
        lambda args, **kwargs: {
            "success": True,
            "output": "origin/master",
            "error": "",
        }
        if args[:2] == ["symbolic-ref", "--short"]
        else {"success": False, "output": "", "error": ""},
    )

    assert manager._resolve_remote_branch("main") == "master"
    assert manager._resolve_remote_branch(None) == "master"


def test_resolve_remote_branch_prefers_upstream(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(manager, "_current_branch_name", lambda: "main")
    monkeypatch.setattr(
        manager, "_remote_branch_exists", lambda name: name in ("release/v0.49", "master")
    )
    monkeypatch.setattr(
        manager,
        "_run_git_command",
        lambda args, **kwargs: {
            "success": True,
            "output": "origin/release/v0.49",
            "error": "",
        }
        if args[:2] == ["rev-parse", "--abbrev-ref"]
        else {"success": False, "output": "", "error": ""},
    )

    assert manager._resolve_remote_branch("main") == "release/v0.49"


def test_resolve_remote_branch_keeps_explicit_missing_branch(tmp_path, monkeypatch):
    """用户显式指定别的分支且远端不存在时，必须保留 branch_not_found。"""
    manager = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(manager, "_current_branch_name", lambda: "main")
    monkeypatch.setattr(manager, "_remote_branch_exists", lambda name: name == "master")
    monkeypatch.setattr(
        manager,
        "_run_git_command",
        lambda args, **kwargs: {"success": False, "output": "", "error": ""},
    )

    assert manager._resolve_remote_branch("no-such-branch") == "no-such-branch"


# ------------------------------------------------------------ fetch 串行与重试


def test_concurrent_fetch_is_serialized(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, monkeypatch)
    active = 0
    max_active = 0
    guard = threading.Lock()

    def fake_inner(args, cwd=None, retry_on_ownership_error=True, timeout=None):
        nonlocal active, max_active
        with guard:
            active += 1
            max_active = max(max_active, active)
        time.sleep(0.05)
        with guard:
            active -= 1
        return {"success": True, "output": "", "error": ""}

    monkeypatch.setattr(manager, "_run_git_command_inner", fake_inner)

    threads = [
        threading.Thread(target=manager._run_git_command, args=(['fetch', 'origin', '--prune'],))
        for _ in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert max_active == 1, "同一仓库的 fetch 必须串行执行"


def test_fetch_retries_once_on_ref_lock_conflict(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, monkeypatch)
    calls = []

    def fake_inner(args, cwd=None, retry_on_ownership_error=True, timeout=None):
        calls.append(list(args))
        if len(calls) == 1:
            return {"success": False, "output": "", "error": _LOCK_CONFLICT_ERROR}
        return {"success": True, "output": "", "error": ""}

    monkeypatch.setattr(manager, "_run_git_command_inner", fake_inner)
    monkeypatch.setattr(gm_module.time, "sleep", lambda _: None)

    result = manager._run_git_command(['fetch', 'origin', '--prune'])

    assert result["success"] is True
    assert len(calls) == 2


def test_non_fetch_command_is_not_serialized(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, monkeypatch)
    called = []

    def fake_inner(args, cwd=None, retry_on_ownership_error=True, timeout=None):
        called.append(list(args))
        return {"success": True, "output": "ok", "error": ""}

    monkeypatch.setattr(manager, "_run_git_command_inner", fake_inner)

    result = manager._run_git_command(['rev-parse', 'HEAD'])
    assert result["success"] is True
    assert called == [['rev-parse', 'HEAD']]


def test_background_update_skips_when_already_running(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, monkeypatch)
    manager._background_running['stable'] = True
    called = []

    monkeypatch.setattr(
        gm_module.threading,
        "Thread",
        lambda *a, **k: type("T", (), {"start": lambda self: called.append(1)})(),
    )

    manager._trigger_background_stable_update(None, 1, 20)
    assert called == []
