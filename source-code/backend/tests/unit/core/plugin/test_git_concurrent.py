"""GitConcurrent 批量 Git 信息获取回归测试

覆盖问题：
- 旧实现按“任务提交时间”计时，队列尾部插件尚未执行就被判“获取超时”
- 新实现：滑动窗口调度 + worker 内记录真实开始时间 + 自动重试一次 + 真实超时原因
"""

import json
import sys
import time
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[4]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import backend.src.core.plugin.git_concurrent as git_concurrent_module  # noqa: E402
from backend.src.core.plugin.git_concurrent import GitConcurrent  # noqa: E402
from backend.src.core.plugin.models import PluginInfo  # noqa: E402


class FakeGitUtils:
    """可控延迟/可控失败的 GitUtils 替身"""

    def __init__(self, delay: float = 0.0, fail_network_times: int = 0):
        self.delay = delay
        self.fail_network_times = fail_network_times
        self.fast_timeouts = []
        self.fetch_timeouts = []
        self.remote_url_calls = 0

    def check_safe_directory_issue(self, repo_path):
        if self.delay:
            time.sleep(self.delay)
        return False, ''

    def get_remote_url(self, repo_path):
        self.remote_url_calls += 1
        if self.delay:
            time.sleep(self.delay)
        if self.fail_network_times > 0:
            self.fail_network_times -= 1
            raise Exception('Could not resolve host: github.com')
        return 'https://github.com/demo/plugin.git'

    def get_current_branch(self, repo_path):
        if self.delay:
            time.sleep(self.delay)
        return 'main'

    def get_default_branch(self, repo_path):
        if self.delay:
            time.sleep(self.delay)
        return 'main'

    def get_commit_hash(self, repo_path, short=True):
        if self.delay:
            time.sleep(self.delay)
        return 'abc1234'

    def get_commit_date(self, repo_path):
        if self.delay:
            time.sleep(self.delay)
        return '2026-12-01T00:00:00+00:00'

    def check_update_available_fast(self, repo_path, timeout=15, branch=None):
        self.fast_timeouts.append(timeout)
        return False, 'abc1234', 'abc1234', None

    def fetch(self, repo_path, timeout=None):
        self.fetch_timeouts.append(timeout)
        return True


def make_plugins(count: int):
    return [
        PluginInfo(name=f'plugin-{i}', path=Path(f'/tmp/plugin-{i}'), is_git_repo=True)
        for i in range(count)
    ]


def test_sliding_window_never_counts_queue_time_as_timeout(monkeypatch):
    """队列尾部的插件不应因为排队时间被判超时（旧实现会大量误报）"""
    monkeypatch.setattr(git_concurrent_module, 'RETRY_BACKOFF_SECONDS', 0)
    # 每个插件约 5 次本地调用 * 0.03s = 0.15s；24 个 / 4 并发 = 6 波 ≈ 0.9s
    # 预算 0.5s：若按提交时间计时，尾部任务会在排队中就被判超时
    git_utils = FakeGitUtils(delay=0.03)
    manager = GitConcurrent(git_utils=git_utils, max_workers=4)
    plugins = make_plugins(24)

    progress_events = []
    manager.update_git_info_concurrent(
        plugins,
        progress_callback=lambda current, total: progress_events.append((current, total)),
        timeout_per_plugin=0.5,
    )

    assert all(p.git_fetch_error == '' for p in plugins), [
        (p.name, p.git_fetch_error) for p in plugins if p.git_fetch_error
    ]
    assert all(p.commit_hash == 'abc1234' for p in plugins)
    assert progress_events[-1] == (24, 24)
    assert len(progress_events) == 24


def test_network_failure_retried_once_and_recovers(monkeypatch):
    """一次性网络失败会自动重试一次，重试成功则清除错误"""
    monkeypatch.setattr(git_concurrent_module, 'RETRY_BACKOFF_SECONDS', 0)
    git_utils = FakeGitUtils(fail_network_times=1)
    manager = GitConcurrent(git_utils=git_utils, max_workers=2)
    plugins = make_plugins(1)

    manager.update_git_info_concurrent(plugins, timeout_per_plugin=5)

    plugin = plugins[0]
    assert plugin.git_fetch_error == ''
    assert plugin.commit_hash == 'abc1234'
    assert git_utils.remote_url_calls == 2  # 首次失败 + 重试成功


def test_retry_circuit_breaker_stops_retrying_on_batch_network_outage():
    """一整波并发任务都失败时熔断，不再逐个重试"""
    manager = GitConcurrent(git_utils=FakeGitUtils(), max_workers=2)
    state = {'consecutive_failures': 0, 'lock': git_concurrent_module.Lock()}
    deadline = time.monotonic() + 100

    failed = PluginInfo(name='p', path=Path('/tmp/p'), is_git_repo=True)
    failed.git_fetch_error = '网络连接失败'
    failed.git_fetch_error_type = 'network'

    decisions = [manager._should_retry(failed, state, deadline) for _ in range(4)]
    assert decisions[:2] == [True, True]
    assert decisions[2:] == [False, False]

    # 成功结果会重置熔断计数
    ok = PluginInfo(name='p2', path=Path('/tmp/p2'), is_git_repo=True)
    assert manager._should_retry(ok, state, deadline) is False
    assert state['consecutive_failures'] == 0


def test_timeout_budget_measured_from_task_start_with_honest_reason():
    """单插件时间预算耗尽时给出真实原因，不再归咎于网络不稳定"""
    git_utils = FakeGitUtils(delay=0.25)
    manager = GitConcurrent(git_utils=git_utils, max_workers=1)
    plugin = make_plugins(1)[0]

    deadline = time.monotonic() + 0.1
    result = manager._update_single_git_info(plugin, deadline=deadline, budget_seconds=12)

    assert result is not None
    assert result.git_fetch_error == '获取超时'
    assert result.git_fetch_error_type == 'timeout'
    assert '处理预算' in result.git_fetch_error_detail
    causes = json.loads(result.git_fetch_error_causes)
    assert any('处理耗时超过' in cause for cause in causes)
    assert not any('网络不稳定' in cause for cause in causes)


def test_fast_check_timeout_is_bounded_by_remaining_budget():
    """ls-remote 的超时受剩余预算约束，不超过默认上限"""
    git_utils = FakeGitUtils()
    manager = GitConcurrent(git_utils=git_utils, max_workers=1)
    plugin = make_plugins(1)[0]

    manager._update_single_git_info(plugin, deadline=time.monotonic() + 3, budget_seconds=30)

    assert git_utils.fast_timeouts
    assert 1 <= git_utils.fast_timeouts[0] <= 3


def test_single_plugin_retry_api_still_works_without_deadline():
    """单插件手动重试入口保持兼容（不传 deadline 也能正常获取）"""
    git_utils = FakeGitUtils()
    manager = GitConcurrent(git_utils=git_utils, max_workers=2)
    plugin = make_plugins(1)[0]

    result = manager.update_single_plugin_git_info(plugin)

    assert result is not None
    assert result.git_fetch_error == ''
    assert result.branch == 'main'
    assert result.commit_hash == 'abc1234'
