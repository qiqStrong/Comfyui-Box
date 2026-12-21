"""
并发 Git 操作

使用线程池并发执行 Git 操作，提升性能。
"""

from concurrent.futures import ThreadPoolExecutor, as_completed, wait, FIRST_COMPLETED
from collections import deque
from pathlib import Path
from typing import List, Dict, Optional
from threading import Lock
import logging
import time

from .models import PluginInfo, UpdateInfo, BranchInfo, CommitInfo
from .git_utils import GitUtils
from .git_error_mapper import GitError

from ...utils.logger import app_logger as logger
import json


# 单插件信息获取的默认时间预算（秒），从任务真正开始执行时计时
DEFAULT_PLUGIN_TIMEOUT = 30
# 单次 Git 远程命令（ls-remote / fetch）的超时上限
REMOTE_COMMAND_TIMEOUT = 15
# 可重试失败后的退避时间（秒）
RETRY_BACKOFF_SECONDS = 0.4
# 触发重试所需的最小剩余预算（秒）
MIN_RETRY_REMAINING_SECONDS = 5.0
# 墙钟兜底：任务超过预算后额外等待的宽限（秒），用于处理卡在子进程里的极端情况
WALL_CLOCK_GRACE_SECONDS = 10.0


class PluginGitTimeoutError(Exception):
    """单插件 Git 信息获取超出时间预算"""


class GitConcurrent:
    """并发 Git 操作管理器"""
    
    def __init__(self, git_utils: Optional[GitUtils] = None, max_workers: int = 10):
        """
        初始化并发 Git 操作管理器
        
        Args:
            git_utils: Git 工具类实例
            max_workers: 最大并发数
        """
        self.git_utils = git_utils or GitUtils()
        self.max_workers = max_workers
        self._lock = Lock()
    
    def fetch_git_info_concurrent(
        self,
        plugins: List[PluginInfo],
        progress_callback: Optional[callable] = None
    ) -> Dict[str, Dict]:
        """
        并发获取插件的 Git 信息
        
        Args:
            plugins: 插件列表
            progress_callback: 进度回调函数 (current, total)
            
        Returns:
            插件名 -> Git 信息字典
        """
        results = {}
        total = len(plugins)
        completed = 0
        
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # 提交任务
            future_to_plugin = {
                executor.submit(self._fetch_single_git_info, plugin): plugin
                for plugin in plugins
                if plugin.is_git_repo
            }
            
            # 收集结果
            for future in as_completed(future_to_plugin):
                plugin = future_to_plugin[future]
                
                try:
                    git_info = future.result()
                    if git_info:
                        with self._lock:
                            results[plugin.name] = git_info
                except Exception as e:
                    pass
                
                # 更新进度
                completed += 1
                if progress_callback:
                    try:
                        progress_callback(completed, total)
                    except (TypeError, AttributeError):
                        pass
        
        return results
    
    def _fetch_single_git_info(self, plugin: PluginInfo) -> Optional[Dict]:
        """
        获取单个插件的 Git 信息
        
        Args:
            plugin: 插件信息
            
        Returns:
            Git 信息字典
        """
        try:
            repo_path = plugin.path
            
            # 获取远端地址
            git_url = self.git_utils.get_remote_url(repo_path)
            
            # 获取当前分支
            branch = self.git_utils.get_current_branch(repo_path)
            
            # 获取默认分支
            default_branch = self.git_utils.get_default_branch(repo_path)
            
            # 获取提交 hash
            commit_hash = self.git_utils.get_commit_hash(repo_path, short=True)
            
            # 获取提交时间
            commit_date = self.git_utils.get_commit_date(repo_path)
            
            return {
                'git_url': git_url or '',
                'branch': branch or '',
                'default_branch': default_branch or '',
                'commit_hash': commit_hash or '',
                'commit_date': commit_date or ''
            }
        
        except Exception as e:
            return None
    
    def fetch_updates_concurrent(
        self,
        plugins: List[PluginInfo],
        progress_callback: Optional[callable] = None
    ) -> Dict[str, UpdateInfo]:
        """
        并发检测插件更新
        
        Args:
            plugins: 插件列表
            progress_callback: 进度回调函数 (current, total)
            
        Returns:
            插件名 -> 更新信息字典
        """
        results = {}
        total = len(plugins)
        completed = 0
        
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # 提交任务
            future_to_plugin = {
                executor.submit(self._check_single_update, plugin): plugin
                for plugin in plugins
                if plugin.is_git_repo
            }
            
            # 收集结果
            for future in as_completed(future_to_plugin):
                plugin = future_to_plugin[future]
                
                try:
                    update_info = future.result()
                    if update_info:
                        with self._lock:
                            results[plugin.name] = update_info
                except Exception as e:
                    pass
                
                # 更新进度
                completed += 1
                if progress_callback:
                    try:
                        progress_callback(completed, total)
                    except (TypeError, AttributeError):
                        pass
        
        return results
    
    def _check_single_update(self, plugin: PluginInfo) -> Optional[UpdateInfo]:
        """
        检测单个插件的更新
        
        Args:
            plugin: 插件信息
            
        Returns:
            更新信息
        """
        try:
            repo_path = plugin.path
            
            # 拉取远端更新
            self.git_utils.fetch(repo_path)
            
            # 获取落后的提交数
            behind_commits = self.git_utils.get_behind_commits(repo_path)
            
            if behind_commits == 0:
                return None
            
            # 获取当前 hash
            current_hash = self.git_utils.get_commit_hash(repo_path, short=True) or ''
            
            # 获取最新 hash
            branch = plugin.branch or self.git_utils.get_current_branch(repo_path)
            if not branch:
                return None
            
            success, latest_hash, _ = self.git_utils._run_command(
                ['rev-parse', '--short=7', f'origin/{branch}'],
                repo_path
            )
            latest_hash = latest_hash if success else ''
            
            # 获取提交日志
            commits = self.get_commit_logs(repo_path, 'HEAD', f'origin/{branch}')
            
            return UpdateInfo(
                plugin_name=plugin.name,
                current_hash=current_hash,
                latest_hash=latest_hash,
                commits=commits,
                behind_commits=behind_commits
            )
        
        except Exception as e:
            return None
    
    def get_commit_logs(
        self,
        repo_path: Path,
        from_ref: str = 'HEAD',
        to_ref: Optional[str] = None
    ) -> List[CommitInfo]:
        """
        获取提交日志列表
        
        Args:
            repo_path: 仓库路径
            from_ref: 起始引用
            to_ref: 结束引用
            
        Returns:
            提交日志列表
        """
        commits_data = self.git_utils.get_commit_logs(repo_path, from_ref, to_ref)
        
        return [
            CommitInfo(
                hash=c['hash'],
                message=c['message'],
                date=c['date']
            )
            for c in commits_data
        ]
    
    def get_all_commits(
        self,
        repo_path: Path,
        limit: int = 20,
        branch: Optional[str] = None
    ) -> List[CommitInfo]:
        """
        获取所有提交历史（不限于待更新的）
        
        Args:
            repo_path: 仓库路径
            limit: 限制数量
            branch: 指定的分支名，None 时使用 FETCH_HEAD
            
        Returns:
            提交日志列表
        """
        commits_data = self.git_utils.get_all_commits(repo_path, limit, branch=branch)
        
        return [
            CommitInfo(
                hash=c['hash'],
                message=c['message'],
                date=c['date']
            )
            for c in commits_data
        ]
    
    def update_git_info_concurrent(
        self,
        plugins: List[PluginInfo],
        progress_callback: Optional[callable] = None,
        timeout_per_plugin: int = DEFAULT_PLUGIN_TIMEOUT
    ) -> List[PluginInfo]:
        """
        并发更新插件的 Git 信息（有界滑动窗口 + 单插件时间预算）

        调度策略：
        - 线程池内同时只保留 max_workers 个在途任务；任意任务完成后立即补位下一个。
          这样不存在“排队等待被算进超时”的问题，队列尾部插件只有在真正开始执行后才计时。
        - 每个任务的超时预算从 worker 真正开始执行的时刻起算。
        - 可重试失败（网络/超时）在剩余预算足够时自动重试一次。
        - 墙钟兜底：极端情况下任务卡在子进程里超过“预算 + 宽限”，强制标记超时并放弃等待。

        Args:
            plugins: 插件列表
            progress_callback: 进度回调函数 (current, total)
            timeout_per_plugin: 单个插件的时间预算（秒），从任务真正开始执行时计时

        Returns:
            更新后的插件列表
        """
        started_at = time.monotonic()
        task_queue = deque(p for p in plugins if p.is_git_repo)
        total = len(task_queue)
        completed = 0
        failed_plugins = []  # 记录失败的插件
        timeout_plugins = []  # 记录超时的插件
        retry_state = {'consecutive_failures': 0, 'lock': Lock()}

        future_to_plugin = {}
        future_started = {}
        pending = set()

        # 不使用with语句，手动管理ThreadPoolExecutor
        # 这样可以在退出时使用shutdown(wait=False)避免等待未完成的任务
        executor = ThreadPoolExecutor(max_workers=self.max_workers)

        def report_progress() -> None:
            if not progress_callback:
                return
            try:
                progress_callback(completed, total)
            except (TypeError, AttributeError):
                pass

        def submit_available() -> None:
            """保持线程池满载：有空位就补位下一个任务"""
            while task_queue and len(pending) < self.max_workers:
                plugin = task_queue.popleft()
                state = {'started': None}
                future = executor.submit(
                    self._timed_update_git_info,
                    plugin,
                    state,
                    retry_state,
                    timeout_per_plugin
                )
                future_to_plugin[future] = plugin
                future_started[future] = state
                pending.add(future)

        try:
            submit_available()
            while pending:
                done, pending = wait(pending, timeout=0.5, return_when=FIRST_COMPLETED)

                for future in done:
                    plugin = future_to_plugin[future]
                    self._apply_update_result(
                        plugin, future, failed_plugins, timeout_plugins
                    )
                    completed += 1
                    report_progress()

                # 墙钟兜底：只有真正开始执行且超出“预算 + 宽限”的任务才会被判定超时
                now = time.monotonic()
                for future in list(pending):
                    task_started = future_started[future].get('started')
                    if task_started is None:
                        continue
                    if now - task_started <= timeout_per_plugin + WALL_CLOCK_GRACE_SECONDS:
                        continue
                    pending.discard(future)
                    future.cancel()
                    plugin = future_to_plugin[future]
                    timeout_plugins.append(plugin.name)
                    self._mark_timeout(plugin, timeout_per_plugin)
                    completed += 1
                    report_progress()

                submit_available()
        finally:
            executor.shutdown(wait=False)

        elapsed = time.monotonic() - started_at
        logger.info(
            f"[GitConcurrent] 批量获取 Git 信息完成: 共 {total} 个，"
            f"超时 {len(timeout_plugins)} 个，失败 {len(failed_plugins)} 个，耗时 {elapsed:.1f}s"
        )
        if timeout_plugins:
            logger.warning(f"以下插件更新超时: {', '.join(timeout_plugins)}")
        if failed_plugins:
            logger.warning(f"以下插件更新失败: {', '.join(failed_plugins)}")

        return plugins

    def _apply_update_result(
        self,
        plugin: PluginInfo,
        future,
        failed_plugins: List[str],
        timeout_plugins: List[str]
    ) -> None:
        """把单个任务的结果写回原插件对象，并记录失败/超时"""
        try:
            updated_plugin = future.result()
        except Exception as e:
            failed_plugins.append(plugin.name)
            self._mark_failed(plugin, str(e))
            return

        if not updated_plugin:
            failed_plugins.append(plugin.name)
            self._mark_failed(plugin, '未知错误')
            return

        self._copy_git_fields(plugin, updated_plugin)
        if updated_plugin.git_fetch_error:
            if updated_plugin.git_fetch_error_type == 'timeout':
                timeout_plugins.append(plugin.name)
            else:
                failed_plugins.append(plugin.name)

    @staticmethod
    def _copy_git_fields(target: PluginInfo, source: PluginInfo) -> None:
        """将一次获取任务产出的字段同步回目标插件"""
        target.git_url = source.git_url
        target.branch = source.branch
        target.default_branch = source.default_branch
        target.commit_hash = source.commit_hash
        target.commit_date = source.commit_date
        target.has_update = source.has_update
        target.behind_commits = source.behind_commits
        target.git_fetch_error = source.git_fetch_error
        target.git_fetch_error_detail = source.git_fetch_error_detail
        target.git_fetch_error_type = source.git_fetch_error_type
        target.git_fetch_error_causes = source.git_fetch_error_causes
        target.git_fetch_error_solutions = source.git_fetch_error_solutions

    def _mark_failed(self, plugin: PluginInfo, detail: str) -> None:
        """写入通用失败信息"""
        plugin.git_fetch_error = '获取失败'
        plugin.git_fetch_error_detail = detail
        plugin.git_fetch_error_type = 'unknown'
        plugin.git_fetch_error_causes = ''
        plugin.git_fetch_error_solutions = ''

    def _mark_timeout(self, plugin: PluginInfo, timeout_per_plugin: float) -> None:
        """写入超时信息（区分“处理预算耗尽”与“网络连接超时”）"""
        plugin.git_fetch_error = '获取超时'
        plugin.git_fetch_error_detail = (
            f'单插件 Git 信息获取超出 {int(timeout_per_plugin)} 秒处理预算（从任务实际开始执行计时）'
        )
        plugin.git_fetch_error_type = 'timeout'
        try:
            plugin.git_fetch_error_causes = json.dumps([
                f'单插件处理耗时超过 {int(timeout_per_plugin)} 秒（含本地 Git 命令与远程检测）',
                '远程仓库响应缓慢、代理/镜像连接卡住，或本机 Git 命令阻塞',
            ], ensure_ascii=False)
            plugin.git_fetch_error_solutions = json.dumps([
                '点击重试重新获取该插件的 Git 信息',
                '检查系统代理与 GitHub 镜像设置是否可用',
                '若大量插件同时超时，请先确认网络连通性后再刷新',
            ], ensure_ascii=False)
        except Exception:
            plugin.git_fetch_error_causes = ''
            plugin.git_fetch_error_solutions = ''

    def _timed_update_git_info(
        self,
        plugin: PluginInfo,
        state: Dict,
        retry_state: Dict,
        timeout_per_plugin: int
    ) -> Optional[PluginInfo]:
        """
        worker 入口：在这里记录真实开始时间，并从此刻起算时间预算。
        可重试失败在剩余预算足够且非批量网络故障时自动重试一次。
        """
        start = time.monotonic()
        state['started'] = start
        deadline = start + timeout_per_plugin

        result = self._update_single_git_info(
            plugin, deadline=deadline, budget_seconds=timeout_per_plugin
        )

        if self._should_retry(result, retry_state, deadline):
            logger.info(f"[GitConcurrent] {plugin.name} 获取失败（{result.git_fetch_error}），自动重试一次")
            time.sleep(RETRY_BACKOFF_SECONDS)
            if time.monotonic() < deadline:
                result = self._update_single_git_info(
                    plugin, deadline=deadline, budget_seconds=timeout_per_plugin
                )
        return result

    def _should_retry(self, result: Optional[PluginInfo], retry_state: Dict, deadline: float) -> bool:
        """判断是否需要自动重试；连续大面积网络失败时熔断，避免离线时拖慢整体刷新"""
        if not result or not result.git_fetch_error:
            with retry_state['lock']:
                retry_state['consecutive_failures'] = 0
            return False

        if result.git_fetch_error_type not in ('timeout', 'network'):
            return False

        if deadline - time.monotonic() < MIN_RETRY_REMAINING_SECONDS:
            return False

        with retry_state['lock']:
            retry_state['consecutive_failures'] += 1
            # 一整波并发任务都失败了，说明大概率是网络/代理不可用，不再逐个重试
            return retry_state['consecutive_failures'] <= self.max_workers

    @staticmethod
    def _remaining_seconds(deadline: Optional[float]) -> Optional[float]:
        """返回距离截止时间的剩余秒数；deadline 为空表示不限制"""
        if deadline is None:
            return None
        return deadline - time.monotonic()

    def _ensure_time_budget(self, deadline: Optional[float], step: str) -> None:
        """检查剩余预算，耗尽则抛出 PluginGitTimeoutError"""
        remaining = self._remaining_seconds(deadline)
        if remaining is not None and remaining <= 0:
            raise PluginGitTimeoutError(f'时间预算已耗尽（步骤：{step}）')

    def _command_timeout(self, deadline: Optional[float], default: int) -> int:
        """为单次 Git 命令计算可用超时（至少 1 秒，且不超过默认上限）"""
        remaining = self._remaining_seconds(deadline)
        if remaining is None:
            return default
        if remaining <= 0:
            raise PluginGitTimeoutError('时间预算已耗尽')
        return max(1, min(default, int(remaining)))

    @staticmethod
    def _build_timeout_plugin(plugin: PluginInfo, budget_seconds: float, detail: str) -> PluginInfo:
        """构造带超时错误信息的插件对象（保留已有 Git 字段）"""
        updated = PluginInfo(
            name=plugin.name,
            path=plugin.path,
            is_git_repo=plugin.is_git_repo,
            install_date=plugin.install_date
        )
        updated.git_url = plugin.git_url
        updated.branch = plugin.branch
        updated.default_branch = plugin.default_branch
        updated.commit_hash = plugin.commit_hash
        updated.commit_date = plugin.commit_date
        updated.has_update = plugin.has_update
        updated.behind_commits = plugin.behind_commits
        updated.dependency_updated = plugin.dependency_updated
        updated.dependency_viewed = plugin.dependency_viewed
        updated.git_fetch_error = '获取超时'
        updated.git_fetch_error_detail = detail
        updated.git_fetch_error_type = 'timeout'
        try:
            updated.git_fetch_error_causes = json.dumps([
                f'单插件处理耗时超过 {int(budget_seconds)} 秒（含本地 Git 命令与远程检测）',
                '远程仓库响应缓慢、代理/镜像连接卡住，或本机 Git 命令阻塞',
            ], ensure_ascii=False)
            updated.git_fetch_error_solutions = json.dumps([
                '点击重试重新获取该插件的 Git 信息',
                '检查系统代理与 GitHub 镜像设置是否可用',
                '若大量插件同时超时，请先确认网络连通性后再刷新',
            ], ensure_ascii=False)
        except Exception:
            updated.git_fetch_error_causes = ''
            updated.git_fetch_error_solutions = ''
        return updated

    def _update_single_git_info(
        self,
        plugin: PluginInfo,
        deadline: Optional[float] = None,
        budget_seconds: float = DEFAULT_PLUGIN_TIMEOUT
    ) -> Optional[PluginInfo]:
        """
        更新单个插件的Git信息
        
        Args:
            plugin: 插件信息
            
        Returns:
            更新后的插件信息，失败时返回带有错误信息的插件对象
        """
        import traceback
        
        try:
            if deadline is None:
                deadline = time.monotonic() + budget_seconds
            repo_path = plugin.path
            
            # 步骤 0: 预检查 - 使用 git status 快速检测权限问题
            # git status 是本地命令，执行速度快，可以提前发现权限问题
            self._ensure_time_budget(deadline, '权限预检查')
            has_permission_issue, permission_error = self.git_utils.check_safe_directory_issue(repo_path)
            if has_permission_issue:
                # 如果有权限问题，直接抛出异常，不继续执行后续命令
                raise Exception(f"Git 权限检查失败: {permission_error}")
            
            # 步骤 1: 获取远端地址（如果失败，立即抛出异常）
            self._ensure_time_budget(deadline, '读取远端地址')
            git_url = self.git_utils.get_remote_url(repo_path)
            if not git_url:
                raise Exception("无法获取远端地址 (git remote get-url origin 失败)")
            
            # 步骤 2: 获取当前分支（如果失败，立即抛出异常）
            self._ensure_time_budget(deadline, '读取当前分支')
            branch = self.git_utils.get_current_branch(repo_path)
            if not branch:
                raise Exception("无法获取当前分支 (git rev-parse --abbrev-ref HEAD 失败)")
            
            # 步骤 3: 获取默认分支（允许失败，使用空字符串）
            self._ensure_time_budget(deadline, '读取默认分支')
            default_branch = self.git_utils.get_default_branch(repo_path) or ''
            
            # 步骤 4: 获取提交 hash（如果失败，会抛出异常）
            self._ensure_time_budget(deadline, '读取提交 hash')
            commit_hash = self.git_utils.get_commit_hash(repo_path, short=True)
            if not commit_hash:
                raise Exception("无法获取提交 hash (git rev-parse HEAD 失败)")
            
            # 步骤 5: 获取提交时间（允许失败，使用空字符串）
            self._ensure_time_budget(deadline, '读取提交时间')
            commit_date = self.git_utils.get_commit_date(repo_path) or ''
            
            # 步骤 6: 极速检测更新（使用 ls-remote，无需 fetch）
            # 核心优化：使用 git ls-remote --symref origin HEAD 获取远程最新 hash
            # 只传输几个 hash 字符串，网络开销极小，可以瞬间完成检测
            logger.debug(f"[GitConcurrent] 开始极速检测 {plugin.name} 的更新状态")
            
            has_update = False
            behind_commits = 0
            
            # 远程命令的超时受单插件时间预算约束，避免“ls-remote 失败后又 fetch 30 秒”拖穿预算
            fast_timeout = self._command_timeout(deadline, REMOTE_COMMAND_TIMEOUT)
            fast_result = self.git_utils.check_update_available_fast(
                repo_path, timeout=fast_timeout, branch=branch
            )
            fast_success = bool(fast_result[2])  # remote_hash 非空表示成功
            
            logger.dev(f"[GitConcurrent] {plugin.name} 极速检测结果: has_update={fast_result[0]}, local={fast_result[1]}, remote={fast_result[2]}, fast_success={fast_success}")
            
            if fast_success and fast_result[2]:  # remote_hash 存在
                has_update = fast_result[0]
                # 如果极速检测成功且有更新，更新 default_branch（可能更准确）
                if fast_result[3]:  # default_branch
                    default_branch = fast_result[3]
                logger.dev(
                    f"[GitConcurrent] {plugin.name} 极速检测完成: "
                    f"本地={fast_result[1]}, 远程={fast_result[2]}, 有更新={has_update}"
                )
            else:
                # Fallback: 使用传统的 fetch 方式检测更新
                logger.dev(f"[GitConcurrent] {plugin.name} 极速检测失败，使用传统 fetch 方式")
                fetch_timeout = self._command_timeout(deadline, REMOTE_COMMAND_TIMEOUT)
                fetch_success = self.git_utils.fetch(repo_path, timeout=fetch_timeout)
                logger.dev(f"[GitConcurrent] {plugin.name} fetch 结果: {fetch_success}")
                
                if fetch_success:
                    behind_commits = self.git_utils.get_behind_commits(repo_path, branch)
                    has_update = behind_commits > 0
                    logger.dev(f"[GitConcurrent] {plugin.name} 落后 {behind_commits} 个提交, has_update={has_update}")
                else:
                    # fetch 失败时，保留之前的 behind_commits 和 has_update 值
                    behind_commits = plugin.behind_commits
                    has_update = plugin.has_update
                    logger.dev(f"[GitConcurrent] {plugin.name} fetch 失败，保留之前的状态: behind_commits={behind_commits}, has_update={has_update}")
            
            # 创建更新后的插件信息
            updated = PluginInfo(
                name=plugin.name,
                path=plugin.path,
                is_git_repo=plugin.is_git_repo,
                install_date=plugin.install_date  # 保留安装日期
            )
            updated.git_url = git_url
            updated.branch = branch
            updated.default_branch = default_branch
            updated.commit_hash = commit_hash
            updated.commit_date = commit_date
            updated.has_update = has_update
            updated.behind_commits = behind_commits
            updated.dependency_updated = plugin.dependency_updated
            updated.dependency_viewed = plugin.dependency_viewed
            
            return updated
        
        except PluginGitTimeoutError as e:
            logger.warning(
                f"[GitConcurrent] 获取插件 Git 信息超出时间预算: {plugin.name}, "
                f"路径: {plugin.path}, 预算: {budget_seconds}s, 阶段: {e}"
            )
            return self._build_timeout_plugin(
                plugin,
                budget_seconds,
                f'单插件 Git 信息获取超出 {int(budget_seconds)} 秒处理预算（{e}）'
            )

        except GitError as e:
            error_info = e.error_info
            
            logger.warning(
                f"[GitConcurrent] 获取插件 Git 信息失败 (GitError): {plugin.name}, "
                f"路径: {plugin.path}, 错误类型: {error_info.error_type}, "
                f"用户消息: {error_info.user_message}, 原始错误: {error_info.original_error}"
            )
            
            # 创建带有错误信息的插件对象
            updated = PluginInfo(
                name=plugin.name,
                path=plugin.path,
                is_git_repo=plugin.is_git_repo,
                install_date=plugin.install_date  # 保留安装日期
            )
            updated.git_url = plugin.git_url
            updated.branch = plugin.branch
            updated.default_branch = plugin.default_branch
            updated.commit_hash = plugin.commit_hash
            updated.commit_date = plugin.commit_date
            updated.has_update = plugin.has_update
            updated.behind_commits = plugin.behind_commits
            updated.dependency_updated = plugin.dependency_updated
            updated.dependency_viewed = plugin.dependency_viewed
            
            # 设置错误信息（从 ErrorInfo 提取）
            updated.git_fetch_error = error_info.user_message
            updated.git_fetch_error_detail = error_info.original_error
            updated.git_fetch_error_type = error_info.error_type
            
            # 将 causes 和 solutions 列表序列化为 JSON 字符串
            try:
                updated.git_fetch_error_causes = json.dumps(error_info.causes, ensure_ascii=False)
                updated.git_fetch_error_solutions = json.dumps(error_info.solutions, ensure_ascii=False)
            except Exception as json_error:
                # JSON 序列化失败时使用空列表
                logger.warning(f"[GitConcurrent] JSON 序列化失败: {json_error}")
                updated.git_fetch_error_causes = "[]"
                updated.git_fetch_error_solutions = "[]"
            
            # 调试日志：打印设置的错误信息
            logger.debug(
                f"[GitConcurrent] 为插件设置错误信息 (GitError): {plugin.name}, "
                f"user_message='{error_info.user_message}', error_type='{error_info.error_type}', "
                f"causes={error_info.causes}, solutions={error_info.solutions}"
            )
            
            return updated
        
        except Exception as e:
            # 处理其他异常（向后兼容）
            # 获取简短的错误消息
            error_message = str(e)
            
            # 尝试从 git_utils 的最后一次命令中获取 Git 错误输出
            git_error_detail = self._extract_git_error(error_message)
            
            # 识别错误类型
            error_type = self._identify_error_type(error_message, git_error_detail)
            
            error_summary = self._generate_error_summary(error_type, error_message)
            
            # 记录详细的警告日志
            logger.warning(
                f"[GitConcurrent] 获取插件 Git 信息失败 (Exception): {plugin.name}, "
                f"路径: {plugin.path}, 错误类型: {error_type}, 错误: {error_message}"
            )
            
            # 创建带有错误信息的插件对象
            updated = PluginInfo(
                name=plugin.name,
                path=plugin.path,
                is_git_repo=plugin.is_git_repo,
                install_date=plugin.install_date  # 保留安装日期
            )
            updated.git_url = plugin.git_url
            updated.branch = plugin.branch
            updated.default_branch = plugin.default_branch
            updated.commit_hash = plugin.commit_hash
            updated.commit_date = plugin.commit_date
            updated.has_update = plugin.has_update
            updated.behind_commits = plugin.behind_commits
            updated.dependency_updated = plugin.dependency_updated
            updated.dependency_viewed = plugin.dependency_viewed
            
            # 设置错误信息（向后兼容的方式）
            updated.git_fetch_error = error_summary
            updated.git_fetch_error_detail = git_error_detail  # 使用 Git 错误输出
            updated.git_fetch_error_type = error_type
            # 对于通用异常，causes 和 solutions 保持为空字符串（默认值）
            
            # 调试日志：打印设置的错误信息
            logger.debug(
                f"[GitConcurrent] 为插件设置错误信息 (Exception): {plugin.name}, "
                f"error_summary='{error_summary}', error_type='{error_type}', "
                f"error_message='{error_message[:100]}'"
            )
            
            return updated
    
    def update_single_plugin_git_info(self, plugin: PluginInfo) -> Optional[PluginInfo]:
        """
        更新单个插件的 Git 信息（公开接口）
        
        复用 _update_single_git_info 的完整逻辑，
        提供公开入口供 PluginController 调用。
        
        Args:
            plugin: 插件信息
            
        Returns:
            更新后的插件信息，失败时返回带有错误信息的插件对象
        """
        return self._update_single_git_info(plugin)

    def _extract_git_error(self, error_message: str) -> str:
        """
        从错误消息中提取 Git 命令的错误输出
        
        Args:
            error_message: 错误消息
            
        Returns:
            Git 错误输出（如果有），否则返回原始错误消息
        """
        # 如果错误消息中包含 "fatal:" 或 "error:"，说明是 Git 命令的输出
        if 'fatal:' in error_message or 'error:' in error_message:
            return error_message
        
        # 否则返回简化的错误消息（不包含 Python 堆栈）
        return error_message
    
    def _identify_error_type(self, error_message: str, error_detail: str) -> str:
        """
        识别错误类型
        
        Args:
            error_message: 错误消息
            error_detail: 错误详情
            
        Returns:
            错误类型: timeout/permission/network/repository/unknown
        """
        error_lower = error_message.lower()
        detail_lower = error_detail.lower()
        
        # 检查超时错误
        if 'timeout' in error_lower or 'timed out' in error_lower:
            return 'timeout'
        
        # 检查权限错误
        if any(keyword in error_lower for keyword in [
            'permission denied',
            'access denied',
            'fatal: detected dubious ownership',
            'safe.directory',
        ]):
            return 'permission'
        
        # 检查仓库损坏或不完整错误
        if any(keyword in error_lower or keyword in detail_lower for keyword in [
            'needed a single revision',
            'not a git repository',
            'not a valid object',
            'bad object',
            'corrupt',
            'unable to read',
        ]):
            return 'repository'
        
        # 检查网络错误
        if any(keyword in error_lower for keyword in [
            'network',
            'connection',
            'could not resolve host',
            'failed to connect',
            'unable to access',
            'ssl',
            'certificate'
        ]):
            return 'network'
        
        # 未知错误
        return 'unknown'
    
    def _generate_error_summary(self, error_type: str, error_message: str) -> str:
        """
        生成简短的错误描述
        
        Args:
            error_type: 错误类型
            error_message: 原始错误消息
            
        Returns:
            简短的错误描述
        """
        if error_type == 'timeout':
            return '获取超时'
        elif error_type == 'permission':
            return 'Git 权限不足'
        elif error_type == 'network':
            return '网络连接失败'
        else:
            # 截取前50个字符作为摘要
            return error_message[:50] + ('...' if len(error_message) > 50 else '')
    
    def get_branches_concurrent(
        self,
        plugins: List[PluginInfo],
        progress_callback: Optional[callable] = None
    ) -> Dict[str, List[BranchInfo]]:
        """
        并发获取插件的分支列表
        
        Args:
            plugins: 插件列表
            progress_callback: 进度回调函数 (current, total)
            
        Returns:
            插件名 -> 分支列表字典
        """
        results = {}
        total = len(plugins)
        completed = 0
        
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # 提交任务
            future_to_plugin = {
                executor.submit(self._get_single_branches, plugin): plugin
                for plugin in plugins
                if plugin.is_git_repo
            }
            
            # 收集结果
            for future in as_completed(future_to_plugin):
                plugin = future_to_plugin[future]
                
                try:
                    branches = future.result()
                    if branches:
                        with self._lock:
                            results[plugin.name] = branches
                except Exception as e:
                    pass
                
                # 更新进度
                completed += 1
                if progress_callback:
                    try:
                        progress_callback(completed, total)
                    except (TypeError, AttributeError):
                        pass
        
        return results
    
    def _get_single_branches(self, plugin: PluginInfo) -> List[BranchInfo]:
        """
        获取单个插件的分支列表
        
        Args:
            plugin: 插件信息
            
        Returns:
            分支列表
        """
        try:
            branches_data = self.git_utils.get_branches(plugin.path)
            
            return [
                BranchInfo(
                    name=b['name'],
                    is_default=b['is_default'],
                    is_current=b['is_current']
                )
                for b in branches_data
            ]
        
        except Exception as e:
            return []
