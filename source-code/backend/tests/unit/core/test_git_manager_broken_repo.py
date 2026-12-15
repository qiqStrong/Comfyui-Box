"""损坏仓库的识别与自愈测试

覆盖 2026-12-14 定位到的缺陷（用户报「1.0.13 还是不能更新」）：

1. `.git/refs/heads/main` 内容为空时，git 对所有 fetch 直接 fatal:
   `bad object refs/heads/main`，但界面报的是「网络连接失败」，用户
   一直在查网络和代理。
2. `_is_mirror_failure` 把 'fatal:' 当镜像失败，任何真实错误都会把每个
   镜像完整跑一遍，最后返回最后一个镜像的报错。
3. `get_current_version` 失败时伪造 id="unknown" 的"版本"，界面把它
   显示成一个正常的开发版。
4. 每次中断的 fetch 都在 objects/pack 留下 tmp_pack_*，永不回收。

全部 monkeypatch / tmp_path 隔离，不访问网络、不动真实仓库。
"""

import os
import sys
import time
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.core import git_manager as gm_module  # noqa: E402
from backend.src.core.git_manager import GitManager  # noqa: E402

_VALID_SHA = "423cbd20511becb1f16122ab518e92e58bfa03d9"
_EMPTY_REF_ERROR = "fatal: bad object refs/heads/main"


def _make_manager(tmp_path, monkeypatch) -> GitManager:
    monkeypatch.setattr(GitManager, "_find_git_executable", lambda self: "git")
    monkeypatch.setattr(
        GitManager, "_get_proxy_config", lambda self: {"HTTP_PROXY": "", "HTTPS_PROXY": ""}
    )
    return GitManager(str(tmp_path))


def _init_git_dir(repo: Path) -> Path:
    git_dir = repo / ".git"
    (git_dir / "refs" / "heads").mkdir(parents=True, exist_ok=True)
    (git_dir / "refs" / "tags").mkdir(parents=True, exist_ok=True)
    (git_dir / "objects" / "pack").mkdir(parents=True, exist_ok=True)
    (git_dir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    return git_dir


# ------------------------------------------------------------ 错误分类


def test_broken_repo_error_is_recognized():
    manager = GitManager()
    assert manager._is_broken_repo_error(_EMPTY_REF_ERROR) is True
    assert manager._is_broken_repo_error("fatal: not a git repository (or any of the parent directories)") is True
    assert manager._is_broken_repo_error("fatal: Needed a single revision") is True
    assert manager._is_broken_repo_error("error: refs/heads/main: badRefContent: ") is True
    assert manager._is_broken_repo_error("fatal: could not resolve host: github.com") is False
    assert manager._is_broken_repo_error("") is False


def test_broken_repo_error_is_not_treated_as_mirror_failure():
    """引用损坏不是镜像问题，换镜像重试只会拖慢并把真因盖掉。"""
    manager = GitManager()
    assert manager._is_mirror_failure(_EMPTY_REF_ERROR) is False
    assert manager._is_mirror_failure("fatal: not a git repository") is False
    assert manager._is_mirror_failure("fatal: unable to access 'https://github.com/x/y': could not resolve host: github.com") is True
    assert manager._is_mirror_failure("fatal: connection timed out") is True


def test_classify_fetch_error_orders_ownership_first():
    manager = GitManager()
    assert manager._classify_fetch_error("fatal: detected dubious ownership in repository") == "ownership"
    assert manager._classify_fetch_error(_EMPTY_REF_ERROR) == "repo_broken"
    assert manager._classify_fetch_error("fatal: unable to access: connection timed out") == "fetch_failed"


# -------------------------------------------------------- 引用清理与重试


def test_sanitize_refs_removes_empty_ref_only(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, monkeypatch)
    git_dir = _init_git_dir(tmp_path)

    (git_dir / "refs" / "heads" / "main").write_text("", encoding="utf-8")
    (git_dir / "refs" / "tags" / "v0.44.0").write_text(_VALID_SHA + "\n", encoding="utf-8")
    (git_dir / "refs" / "heads" / "half").write_text(_VALID_SHA[:7], encoding="utf-8")

    removed = manager._sanitize_refs()

    assert removed == 2, "空引用和半截哈希都应被清理"
    assert not (git_dir / "refs" / "heads" / "main").exists()
    assert not (git_dir / "refs" / "heads" / "half").exists()
    assert (git_dir / "refs" / "tags" / "v0.44.0").exists(), "合法引用不得被删"


def test_sanitize_refs_keeps_symbolic_ref(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, monkeypatch)
    git_dir = _init_git_dir(tmp_path)
    (git_dir / "refs" / "heads" / "alias").write_text("ref: refs/heads/main\n", encoding="utf-8")

    assert manager._sanitize_refs() == 0
    assert (git_dir / "refs" / "heads" / "alias").exists()


def test_run_git_command_repairs_broken_ref_and_retries(tmp_path, monkeypatch):
    """真实场景：命令因空引用失败 -> 清理引用 -> 自动重试成功。"""
    manager = _make_manager(tmp_path, monkeypatch)
    git_dir = _init_git_dir(tmp_path)
    (git_dir / "refs" / "heads" / "main").write_text("", encoding="utf-8")

    attempts = []

    def fake_run(cmd, **kwargs):
        attempts.append(list(cmd))
        if len(attempts) == 1:
            return gm_module.subprocess.CompletedProcess(cmd, 128, stdout="", stderr=_EMPTY_REF_ERROR)
        return gm_module.subprocess.CompletedProcess(cmd, 0, stdout="423cbd2", stderr="")

    monkeypatch.setattr(gm_module.subprocess, "run", fake_run)
    monkeypatch.setattr(manager, "_get_git_mirror_priority_list", lambda: [None])

    result = manager._run_git_command(["rev-parse", "--short", "HEAD"])

    assert result["success"] is True
    assert len(attempts) == 2, "清理引用后必须重试一次"
    assert not (git_dir / "refs" / "heads" / "main").exists()


def test_run_git_command_does_not_loop_forever_on_broken_ref(tmp_path, monkeypatch):
    """清理后仍然失败时必须返回错误，不能无限重试。"""
    manager = _make_manager(tmp_path, monkeypatch)
    git_dir = _init_git_dir(tmp_path)
    (git_dir / "refs" / "heads" / "main").write_text("", encoding="utf-8")

    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(1)
        return gm_module.subprocess.CompletedProcess(cmd, 128, stdout="", stderr=_EMPTY_REF_ERROR)

    monkeypatch.setattr(gm_module.subprocess, "run", fake_run)
    monkeypatch.setattr(manager, "_get_git_mirror_priority_list", lambda: [None])

    result = manager._run_git_command(["rev-parse", "HEAD"])

    assert result["success"] is False
    assert _EMPTY_REF_ERROR in result["error"]
    assert len(calls) == 2, "最多重试一次"


def test_fetch_sanitizes_refs_before_downloading(tmp_path, monkeypatch):
    """fetch 前先清引用，避免下完几百 MB 才在更新引用阶段失败。"""
    manager = _make_manager(tmp_path, monkeypatch)
    git_dir = _init_git_dir(tmp_path)
    (git_dir / "refs" / "heads" / "main").write_text("", encoding="utf-8")

    seen_empty_ref = []

    def fake_run(cmd, **kwargs):
        seen_empty_ref.append((git_dir / "refs" / "heads" / "main").exists())
        return gm_module.subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(gm_module.subprocess, "run", fake_run)
    monkeypatch.setattr(manager, "_get_git_mirror_priority_list", lambda: [None])

    manager._run_git_command(["fetch", "origin", "--prune"])

    assert seen_empty_ref == [False], "执行 fetch 时坏引用必须已经被清理"


# ------------------------------------------------------- 临时包清理


def test_cleanup_temp_packs_removes_only_stale_files(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, monkeypatch)
    git_dir = _init_git_dir(tmp_path)
    pack_dir = git_dir / "objects" / "pack"

    stale = pack_dir / "tmp_pack_stale"
    stale.write_bytes(b"x" * 16)
    old = time.time() - (gm_module.TMP_PACK_MAX_AGE + 60)
    os.utime(stale, (old, old))

    fresh = pack_dir / "tmp_pack_fresh"
    fresh.write_bytes(b"x" * 16)

    valid_pack = pack_dir / "pack-abc.pack"
    valid_pack.write_bytes(b"x" * 16)
    os.utime(valid_pack, (old, old))

    assert manager._cleanup_temp_packs() == 1
    assert not stale.exists()
    assert fresh.exists(), "正在写的临时包不能删"
    assert valid_pack.exists(), "正式 pack 不能删"


# ------------------------------------------- 当前版本失败不再伪造数据


def test_get_current_version_reports_broken_repo(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(
        manager,
        "_run_git_command",
        lambda args, **kwargs: {"success": False, "output": "", "error": _EMPTY_REF_ERROR},
    )

    result = manager.get_current_version()

    assert result["success"] is False
    assert result["error_type"] == "repo_broken"
    assert "id" not in result, "失败时不得伪造 id"
    assert "损坏" in result["error"]


def test_get_current_version_without_repo_path():
    result = GitManager(None).get_current_version()

    assert result["success"] is False
    assert result["error_type"] == "no_repository"


def test_get_current_version_success_shape(tmp_path, monkeypatch):
    """成功时仍需返回前端依赖的字段，并显式标记 success。"""
    manager = _make_manager(tmp_path, monkeypatch)

    def fake_run(args, **kwargs):
        if args[0] == "rev-parse" and "--short" in args:
            return {"success": True, "output": "423cbd2", "error": ""}
        if args[0] == "rev-parse":
            return {"success": True, "output": _VALID_SHA, "error": ""}
        if args[0] == "log":
            return {"success": True, "output": "2026-12-01 10:00:00 +0800|qiq|msg", "error": ""}
        return {"success": False, "output": "", "error": "no tags"}

    monkeypatch.setattr(manager, "_run_git_command", fake_run)

    result = manager.get_current_version()

    assert result["success"] is True
    assert result["id"] == "423cbd2"
    assert result["type"] == "dev"
    assert result["message"] == "msg"


# ------------------------------------------- 版本列表错误类型区分


def test_get_versions_reports_repo_broken_instead_of_network(tmp_path, monkeypatch):
    """用户实际遇到的场景：坏引用必须报 repo_broken，不是 fetch_failed。"""
    manager = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(manager, "_get_version_cache", lambda: _EmptyCache())
    monkeypatch.setattr(
        manager,
        "_run_git_command",
        lambda args, **kwargs: {"success": False, "output": "", "error": _EMPTY_REF_ERROR},
    )

    result = manager.get_versions("stable", force_refresh=True)

    assert result["error_type"] == "repo_broken"
    assert "损坏" in result["error"]
    assert result["versions"] == []


def test_get_versions_still_reports_fetch_failed_for_network(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(manager, "_get_version_cache", lambda: _EmptyCache())
    monkeypatch.setattr(
        manager,
        "_run_git_command",
        lambda args, **kwargs: {
            "success": False,
            "output": "",
            "error": "fatal: unable to access 'https://github.com/x/y/': Could not resolve host: github.com",
        },
    )

    result = manager.get_versions("stable", force_refresh=True)

    assert result["error_type"] == "fetch_failed"


def test_get_versions_no_tags_but_unborn_head_is_repo_broken(tmp_path, monkeypatch):
    """fetch 通了但一个 tag 都没有，且 HEAD 未出生 —— 这是坏仓库，不是"没打标签"。"""
    manager = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(manager, "_get_version_cache", lambda: _EmptyCache())

    def fake_run(args, **kwargs):
        if args[0] == "fetch":
            return {"success": True, "output": "", "error": ""}
        if args[0] == "tag":
            return {"success": True, "output": "", "error": ""}
        return {"success": False, "output": "", "error": "fatal: Needed a single revision"}

    monkeypatch.setattr(manager, "_run_git_command", fake_run)

    result = manager.get_versions("stable", force_refresh=True)

    assert result["error_type"] == "repo_broken"


class _EmptyCache:
    def get_all_cached_tags(self, repo_path):
        return {}

    def get_all_known_tags(self, repo_path):
        return set()

    def clear_cache(self, repo_path, version_type=None):
        return True


# ------------------------------------------------------------ 切换前取 HEAD


def test_get_current_commit_falls_back_to_reflog_when_head_unreadable(tmp_path, monkeypatch):
    """refs/heads/main 损坏时 rev-parse HEAD 失败，但 reflog 还留着上次的 commit。

    取不到 originalCommit 就没有回退能力，依赖安装失败后界面会停在"新版已生效"
    的假状态，所以必须能从 reflog 兜底。
    """
    manager = _make_manager(tmp_path, monkeypatch)
    git_dir = _init_git_dir(tmp_path)
    (git_dir / "logs").mkdir(parents=True, exist_ok=True)
    (git_dir / "logs" / "HEAD").write_text(
        f"{'0' * 40} {_VALID_SHA} A <a@b.c> 1700000000 +0800\tclone: from x\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        manager,
        "_run_git_command",
        lambda args, **kwargs: {"success": False, "output": "", "error": "fatal: Needed a single revision"},
    )

    assert manager.get_current_commit() == _VALID_SHA


def test_get_current_commit_retries_after_sanitizing_broken_ref(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, monkeypatch)
    git_dir = _init_git_dir(tmp_path)
    broken_ref = git_dir / "refs" / "heads" / "main"
    broken_ref.write_text("", encoding="utf-8")

    calls = []

    def fake_run(args, **kwargs):
        calls.append(args)
        if len(calls) == 1:
            return {"success": False, "output": "", "error": "fatal: Needed a single revision"}
        return {"success": True, "output": _VALID_SHA, "error": ""}

    monkeypatch.setattr(manager, "_run_git_command", fake_run)

    assert manager.get_current_commit() == _VALID_SHA
    assert len(calls) == 2
    assert not broken_ref.exists()


def test_get_current_commit_returns_none_without_reflog(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, monkeypatch)
    _init_git_dir(tmp_path)
    monkeypatch.setattr(
        manager,
        "_run_git_command",
        lambda args, **kwargs: {"success": False, "output": "", "error": "fatal: Needed a single revision"},
    )

    assert manager.get_current_commit() is None


def test_get_current_commit_skips_all_zero_reflog_entry(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, monkeypatch)
    git_dir = _init_git_dir(tmp_path)
    (git_dir / "logs").mkdir(parents=True, exist_ok=True)
    (git_dir / "logs" / "HEAD").write_text(
        f"{'0' * 40} {'0' * 40} A <a@b.c> 1700000000 +0800\tbranch: Created from HEAD\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        manager,
        "_run_git_command",
        lambda args, **kwargs: {"success": False, "output": "", "error": "fatal: Needed a single revision"},
    )

    assert manager.get_current_commit() is None


def test_resolve_commit_returns_hash_or_none(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(
        manager,
        "_run_git_command",
        lambda args, **kwargs: {"success": True, "output": _VALID_SHA, "error": ""},
    )
    assert manager.resolve_commit("v0.49.0") == _VALID_SHA

    monkeypatch.setattr(
        manager,
        "_run_git_command",
        lambda args, **kwargs: {"success": False, "output": "", "error": "fatal: bad revision"},
    )
    assert manager.resolve_commit("v0.49.0") is None
    assert manager.resolve_commit("") is None
