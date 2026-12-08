"""版本列表刷新链路的回归测试

覆盖 2026-12-08 定位到的三个缺陷：
1. fetch 与本地命令共用 30 秒超时，拉长期未同步的仓库必然超时
2. fetch 超时直接跳出镜像循环，直连没有机会尝试
3. fetch 失败被静默吞掉，还顺手刷新缓存时间戳，导致版本列表永久卡在旧版本

全部 monkeypatch 隔离，不访问网络、不依赖本机 Git 仓库。
"""

import subprocess
import sys
import threading
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.core import git_manager as gm_module  # noqa: E402
from backend.src.core.git_manager import (  # noqa: E402
    DEFAULT_GIT_TIMEOUT,
    FETCH_GIT_TIMEOUT,
    GitManager,
    _is_fetch_command,
)


class _SyncThread:
    """把后台线程改成同步执行，让断言不受调度影响。"""

    def __init__(self, target=None, daemon=None, **kwargs):
        self._target = target

    def start(self):
        self._target()


class _RecordingCache:
    """记录缓存写入调用，用于断言"没有偷偷刷新时间戳"。"""

    def __init__(self, known_tags=None):
        self.touched = []
        self.details_written = []
        self._known_tags = set(known_tags or ())

    def get_all_known_tags(self, repo_path):
        return set(self._known_tags)

    def touch_cache_timestamp(self, repo_path, version_type):
        self.touched.append(version_type)
        return True

    def set_tag_details(self, repo_path, details, all_tags=None):
        self.details_written.append(details)
        return True

    def get_all_cached_tags(self, repo_path):
        return {}

    def clear_cache(self, repo_path, version_type=None):
        return True


def _make_manager(tmp_path, monkeypatch) -> GitManager:
    monkeypatch.setattr(GitManager, "_find_git_executable", lambda self: "git")
    monkeypatch.setattr(
        GitManager, "_get_proxy_config", lambda self: {"HTTP_PROXY": "", "HTTPS_PROXY": ""}
    )
    return GitManager(str(tmp_path))


# ---------------------------------------------------------------- 超时策略


def test_fetch_command_is_recognized():
    assert _is_fetch_command(["fetch", "origin", "--prune"]) is True
    assert _is_fetch_command(["tag", "-l"]) is False
    assert _is_fetch_command([]) is False


def test_fetch_timeout_is_much_longer_than_default():
    """fetch 要下载远端对象，必须比本地命令给更多时间。"""
    assert FETCH_GIT_TIMEOUT > DEFAULT_GIT_TIMEOUT * 3


# ------------------------------------------------------- 超时后仍尝试下一个镜像


def test_timeout_falls_back_to_next_mirror(tmp_path, monkeypatch):
    """第一个镜像超时不应终止整条命令，直连必须还有机会。"""
    manager = _make_manager(tmp_path, monkeypatch)
    attempts = []

    def fake_run(cmd, **kwargs):
        attempts.append(kwargs.get("timeout"))
        if len(attempts) == 1:
            raise subprocess.TimeoutExpired(cmd, kwargs.get("timeout"))
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    monkeypatch.setattr(gm_module.subprocess, "run", fake_run)
    monkeypatch.setattr(
        manager, "_get_git_mirror_priority_list", lambda: ["mirror.example.com", None]
    )

    result = manager._run_git_command(["fetch", "origin", "--prune"])

    assert result["success"] is True
    assert len(attempts) == 2, "超时后应换下一个镜像重试"
    assert attempts[0] == FETCH_GIT_TIMEOUT, "fetch 必须用长超时"


def test_local_command_keeps_short_timeout(tmp_path, monkeypatch):
    """tag -l 这类本地命令不该被拉长到 fetch 的级别。"""
    manager = _make_manager(tmp_path, monkeypatch)
    seen = []

    def fake_run(cmd, **kwargs):
        seen.append(kwargs.get("timeout"))
        return subprocess.CompletedProcess(cmd, 0, stdout="v0.47.4", stderr="")

    monkeypatch.setattr(gm_module.subprocess, "run", fake_run)
    monkeypatch.setattr(manager, "_get_git_mirror_priority_list", lambda: [None])

    manager._run_git_command(["tag", "-l"])

    assert seen == [DEFAULT_GIT_TIMEOUT]


# --------------------------------------------- fetch 失败不能被当成"没有新版本"


def test_background_update_keeps_timestamp_when_fetch_fails(tmp_path, monkeypatch):
    """fetch 失败必须直接返回，不能刷新缓存时间戳。

    旧实现会继续执行 git tag -l 拿到本地旧 tag，new_tags 为空，
    然后 touch_cache_timestamp 把缓存标记成刚同步过 —— 之后整个
    缓存有效期都不再尝试 fetch，版本列表永久停在旧版本。
    """
    manager = _make_manager(tmp_path, monkeypatch)
    cache = _RecordingCache()

    def fake_run(args, **kwargs):
        if args and args[0] == "fetch":
            return {"success": False, "output": "", "error": "Git 命令执行超时（180 秒）"}
        return {"success": True, "output": "v0.30.1\n", "error": ""}

    monkeypatch.setattr(manager, "_run_git_command", fake_run)
    monkeypatch.setattr(gm_module.threading, "Thread", _SyncThread)

    manager._trigger_background_stable_update(cache, page=1, page_size=20)

    assert cache.touched == [], "fetch 失败时不得刷新缓存时间戳"
    assert cache.details_written == [], "fetch 失败时不得写入标签详情"


def test_background_update_still_refreshes_when_fetch_succeeds(tmp_path, monkeypatch):
    """fetch 成功但确实没有新标签时，仍应刷新时间戳避免重复拉取。"""
    manager = _make_manager(tmp_path, monkeypatch)
    cache = _RecordingCache(known_tags={"v0.30.1"})

    def fake_run(args, **kwargs):
        if args and args[0] == "fetch":
            return {"success": True, "output": "", "error": ""}
        return {"success": True, "output": "v0.30.1\n", "error": ""}

    monkeypatch.setattr(manager, "_run_git_command", fake_run)
    monkeypatch.setattr(gm_module.threading, "Thread", _SyncThread)

    manager._trigger_background_stable_update(cache, page=1, page_size=20)

    assert cache.touched == ["stable"]


def test_force_refresh_reports_fetch_failure(tmp_path, monkeypatch):
    """强制刷新拿不到远端时必须报错，不能返回本地旧 tag 冒充最新列表。"""
    manager = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(manager, "_get_version_cache", lambda: _RecordingCache())
    monkeypatch.setattr(
        manager,
        "_run_git_command",
        lambda args, **kwargs: {"success": False, "output": "", "error": "网络不可达"},
    )

    result = manager.get_versions("stable", force_refresh=True)

    assert result["error_type"] == "fetch_failed"
    assert result["versions"] == []
    assert "网络不可达" in result["error"]


def test_dev_force_refresh_reports_fetch_failure(tmp_path, monkeypatch):
    """dev 版本列表走同一套 fetch 逻辑，失败同样要报错。"""
    manager = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(manager, "_get_version_cache", lambda: _RecordingCache())
    monkeypatch.setattr(
        manager,
        "_run_git_command",
        lambda args, **kwargs: {"success": False, "output": "", "error": "连接被重置"},
    )

    result = manager.get_versions("dev", force_refresh=True, branch="master")

    assert result["error_type"] == "fetch_failed"
    assert result["versions"] == []
