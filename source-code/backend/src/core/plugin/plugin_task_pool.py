"""统一插件管理任务池

所有会修改插件目录/依赖环境的操作统一在这里排队与调度：
- 安装 / 更新 / 切换分支 / 切换版本 / 卸载 / 启用禁用 / 安装依赖
- 同一插件的操作严格按提交顺序串行执行（FIFO），不同插件最多并行 max_workers 个
- 全局共享 pip 锁，避免多个 pip 进程同时写同一个 Python 环境
- 支持取消排队中的任务；运行中的任务仅在提供取消钩子（如安装）时可取消
- 统一提供任务快照查询，供前端统一队列面板展示
"""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
import threading
import time
import uuid
from typing import Any, Callable, Deque, Dict, List, Optional

from .plugin_locks import PIP_INSTALL_LOCK
from .task_models import (
    InstallStage,
    InstallStatus,
    InstallTask,
    PluginOperation,
    get_operation_label,
)

DEFAULT_MAX_WORKERS = 3
MAX_COMPLETED_TASKS = 50
CANCELLED_MESSAGE = "操作已被用户取消"

ProgressCallback = Callable[[Dict[str, Any]], None]
CancelHook = Callable[[InstallTask], Dict[str, Any]]
TaskWorker = Callable[[InstallTask, "PluginTaskPool"], Optional[Dict[str, Any]]]


@dataclass
class _TaskEntry:
    task: InstallTask
    plugin_key: str
    worker: TaskWorker
    progress_callback: Optional[ProgressCallback] = None
    on_cancel: Optional[CancelHook] = None
    cancel_requested: bool = False


class PluginTaskPool:
    """统一插件操作任务池：按插件串行、跨插件有界并发。"""

    def __init__(self, max_workers: int = DEFAULT_MAX_WORKERS, pip_lock: Optional[Any] = None):
        self.max_workers = max(1, int(max_workers))
        self.pip_lock = pip_lock or PIP_INSTALL_LOCK
        self.tasks: Dict[str, InstallTask] = {}
        self._entries: Dict[str, _TaskEntry] = {}
        self._pending: Deque[str] = deque()
        self._active_keys: set = set()
        self._running_ids: set = set()
        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)
        self._closed = False
        self._executor = ThreadPoolExecutor(
            max_workers=self.max_workers,
            thread_name_prefix="PluginTask",
        )

    # ==================== 提交与调度 ====================

    def submit(
        self,
        operation: PluginOperation,
        plugin_name: str,
        worker: TaskWorker,
        *,
        plugin_key: Optional[str] = None,
        github_url: str = "",
        log_path: str = "",
        initial_stage: Optional[str] = None,
        progress_callback: Optional[ProgressCallback] = None,
        on_cancel: Optional[CancelHook] = None,
    ) -> Dict[str, Any]:
        """提交操作任务，立即返回 task_id（不等待执行完成）。"""
        try:
            op = operation if isinstance(operation, PluginOperation) else PluginOperation(operation)
        except ValueError:
            return {'success': False, 'error': f'不支持的插件操作: {operation}'}

        name = (plugin_name or '').strip()
        if not name:
            return {'success': False, 'error': '插件名称不能为空'}

        key = (plugin_key or name).strip().lower()
        if key.endswith('.disabled'):
            key = key[: -len('.disabled')]
        label = get_operation_label(op)

        with self._lock:
            if self._closed:
                return {'success': False, 'error': '插件任务池已关闭'}
            existing = self._find_active_by_plugin_locked(key)
            if existing is not None and existing.operation == op:
                if op == PluginOperation.INSTALL:
                    error = f'插件 {name} 已在安装队列中，请勿重复提交'
                else:
                    error = f'插件 {name} 正在执行{label}任务，请勿重复提交，请稍候'
                return {
                    'success': False,
                    'error': error,
                    'existing_task_id': existing.task_id,
                }

            task_id = str(uuid.uuid4())
            task = InstallTask(
                task_id=task_id,
                plugin_name=name,
                github_url=github_url,
                stage=initial_stage or InstallStage.PREPARING.value,
                progress=0.0,
                log_path=log_path,
                started_at=datetime.now(),
                operation=op,
            )
            self.tasks[task_id] = task
            self._entries[task_id] = _TaskEntry(
                task=task,
                plugin_key=key,
                worker=worker,
                progress_callback=progress_callback,
                on_cancel=on_cancel,
            )
            self._pending.append(task_id)
            self._prune_completed_locked()
            self._dispatch_locked()

        return {
            'success': True,
            'task_id': task_id,
            'operation': op.value,
            'status': InstallStatus.PENDING.value,
            'message': f'{label}任务已加入队列: {name}',
            'log_path': log_path,
        }

    def _dispatch_locked(self) -> None:
        """在锁内把可执行的任务提交到线程池：同插件 key 互斥，总并发不超过上限。"""
        if self._closed:
            return
        while len(self._running_ids) < self.max_workers:
            picked_id: Optional[str] = None
            for task_id in self._pending:
                entry = self._entries.get(task_id)
                if entry is None:
                    picked_id = task_id
                    break
                if entry.plugin_key not in self._active_keys:
                    picked_id = task_id
                    break
            if picked_id is None:
                break
            try:
                self._pending.remove(picked_id)
            except ValueError:
                continue
            entry = self._entries.get(picked_id)
            if entry is None:
                continue
            self._active_keys.add(entry.plugin_key)
            self._running_ids.add(picked_id)
            self._executor.submit(self._run_entry, entry)

    def _run_entry(self, entry: _TaskEntry) -> None:
        task = entry.task
        with self._lock:
            if task.status != InstallStatus.PENDING or entry.cancel_requested:
                self._finish_entry_locked(task.task_id, entry.plugin_key)
                return
            task.update_progress(task.stage or InstallStage.PREPARING.value, task.progress, task.current_package)

        try:
            result = entry.worker(task, self)
        except Exception as exc:  # noqa: BLE001 - 任务异常必须被转换为任务失败状态
            result = {'success': False, 'error': str(exc)}
            with self._lock:
                if not entry.cancel_requested:
                    task.mark_failed(f'操作过程中发生异常: {exc}', result)

        with self._lock:
            if entry.cancel_requested:
                if task.status != InstallStatus.FAILED:
                    task.mark_failed(CANCELLED_MESSAGE, result if isinstance(result, dict) else None)
                elif not task.error_message:
                    task.error_message = CANCELLED_MESSAGE
                if isinstance(result, dict):
                    task.result = result
            elif task.status not in (InstallStatus.SUCCESS, InstallStatus.FAILED):
                if isinstance(result, dict) and result.get('success') is False:
                    error = result.get('error') or result.get('message') or '操作失败'
                    task.mark_failed(str(error), result)
                elif result is None:
                    task.mark_success()
                else:
                    task.mark_success(result if isinstance(result, dict) else {'success': True, 'value': result})
            if isinstance(result, dict) and task.result is None:
                task.result = result
            self._finish_entry_locked(task.task_id, entry.plugin_key)

    def _finish_entry_locked(self, task_id: str, plugin_key: str) -> None:
        self._running_ids.discard(task_id)
        self._active_keys.discard(plugin_key)
        self._entries.pop(task_id, None)
        self._prune_completed_locked()
        self._condition.notify_all()
        self._dispatch_locked()

    # ==================== 取消与等待 ====================

    def cancel_task(self, task_id: str) -> Dict[str, Any]:
        """取消排队中的任务；运行中任务仅在有关闭钩子时尝试取消。"""
        hook: Optional[CancelHook] = None
        task: Optional[InstallTask] = None
        entry: Optional[_TaskEntry] = None

        with self._lock:
            task = self.tasks.get(task_id)
            if task is None:
                return {'success': False, 'error': f'任务不存在: {task_id}'}
            if task.status in (InstallStatus.SUCCESS, InstallStatus.FAILED):
                return {
                    'success': False,
                    'error': f'任务未在运行中: {task_id}，当前状态: {task.status.value}',
                }
            entry = self._entries.get(task_id)
            if task.status == InstallStatus.PENDING or entry is None:
                try:
                    self._pending.remove(task_id)
                except ValueError:
                    pass
                self._entries.pop(task_id, None)
                task.mark_failed(CANCELLED_MESSAGE)
                self._condition.notify_all()
                return {'success': True, 'message': f'已从队列取消: {task.plugin_name}'}

            # 运行中任务
            if entry.on_cancel is None:
                return {
                    'success': False,
                    'error': f'{get_operation_label(task.operation)}任务已开始执行，无法取消: {task.plugin_name}',
                }
            entry.cancel_requested = True
            hook = entry.on_cancel

        try:
            hook_result = hook(task) if hook else {'success': True}
        except Exception as exc:  # noqa: BLE001
            with self._lock:
                entry.cancel_requested = False
                task.error_message = ''
            return {'success': False, 'error': f'取消任务失败: {exc}'}

        with self._lock:
            if task.status != InstallStatus.FAILED:
                task.mark_failed(CANCELLED_MESSAGE)
                self._condition.notify_all()
        return hook_result if isinstance(hook_result, dict) else {'success': True, 'message': '任务已取消'}

    def wait_for_task(self, task_id: str, timeout: Optional[float] = None) -> Optional[InstallTask]:
        """等待任务进入终态并返回任务对象（超时返回 None）。"""
        deadline = None if timeout is None else time.time() + timeout
        with self._condition:
            task = self.tasks.get(task_id)
            if task is None:
                return None
            while task.status in (InstallStatus.PENDING, InstallStatus.RUNNING):
                remaining = None if deadline is None else deadline - time.time()
                if remaining is not None and remaining <= 0:
                    return None
                self._condition.wait(timeout=remaining if remaining is not None else 5.0)
                task = self.tasks.get(task_id)
                if task is None:
                    return None
            return task

    def wait_for_task_result(self, task_id: str, timeout: Optional[float] = None) -> Dict[str, Any]:
        """等待任务完成并返回结果字典（保持旧同步 API 的返回结构）。"""
        task = self.wait_for_task(task_id, timeout=timeout)
        if task is None:
            return {'success': False, 'error': f'等待任务超时或任务不存在: {task_id}'}
        if isinstance(task.result, dict):
            result = dict(task.result)
            result['success'] = task.status == InstallStatus.SUCCESS and bool(result.get('success', True))
            if task.status == InstallStatus.FAILED:
                result['success'] = False
                result.setdefault('error', task.error_message)
                if not result.get('message'):
                    result['message'] = task.error_message
            return result
        if task.status == InstallStatus.SUCCESS:
            return {'success': True, 'message': '操作成功'}
        return {
            'success': False,
            'error': task.error_message or '操作失败',
            'message': task.error_message or '操作失败',
        }

    def wait_for_tasks(self, task_ids: List[str], timeout: Optional[float] = None) -> List[Optional[InstallTask]]:
        return [self.wait_for_task(task_id, timeout=timeout) for task_id in task_ids]

    # ==================== 查询与清理 ====================

    def get_task(self, task_id: str) -> Optional[InstallTask]:
        with self._lock:
            return self.tasks.get(task_id)

    def get_progress(self, task_id: str) -> Optional[Dict[str, Any]]:
        task = self.get_task(task_id)
        return task.to_dict() if task else None

    def list_tasks(self, operation: Optional[PluginOperation] = None) -> Dict[str, Any]:
        with self._lock:
            tasks = list(self.tasks.values())
        if operation is not None:
            try:
                op = operation if isinstance(operation, PluginOperation) else PluginOperation(operation)
                tasks = [task for task in tasks if task.operation == op]
            except ValueError:
                tasks = []

        active = sorted(
            (t for t in tasks if t.status in (InstallStatus.RUNNING, InstallStatus.PENDING)),
            key=lambda t: (0 if t.status == InstallStatus.RUNNING else 1, t.started_at or datetime.min),
        )
        finished = sorted(
            (t for t in tasks if t.status in (InstallStatus.SUCCESS, InstallStatus.FAILED)),
            key=lambda t: t.finished_at or t.started_at or datetime.min,
            reverse=True,
        )
        return {
            'tasks': [task.to_dict() for task in active + finished],
            'running': sum(1 for t in active if t.status == InstallStatus.RUNNING),
            'queued': sum(1 for t in active if t.status == InstallStatus.PENDING),
            'max_workers': self.max_workers,
        }

    def has_active_for_plugin(self, plugin_key: str) -> bool:
        key = (plugin_key or '').strip().lower()
        with self._lock:
            return self._find_active_by_plugin_locked(key) is not None

    def has_active(self, operation: Optional[PluginOperation] = None) -> bool:
        with self._lock:
            for task in self.tasks.values():
                if task.is_active():
                    if operation is None or task.operation == operation:
                        return True
            return False

    def get_active_task_id(self, operation: Optional[PluginOperation] = None) -> Optional[str]:
        with self._lock:
            for task in self.tasks.values():
                if task.is_active() and (operation is None or task.operation == operation):
                    return task.task_id
            return None

    def clear_completed(self) -> int:
        with self._lock:
            completed = [
                task_id for task_id, task in self.tasks.items()
                if task.status in (InstallStatus.SUCCESS, InstallStatus.FAILED)
            ]
            for task_id in completed:
                self.tasks.pop(task_id, None)
            return len(completed)

    def _find_active_by_plugin_locked(self, plugin_key: str) -> Optional[InstallTask]:
        for task in self.tasks.values():
            if task.is_active() and self._task_key(task) == plugin_key:
                return task
        return None

    @staticmethod
    def _task_key(task: InstallTask) -> str:
        key = (task.plugin_name or '').strip().lower()
        if key.endswith('.disabled'):
            key = key[: -len('.disabled')]
        return key

    def _prune_completed_locked(self) -> None:
        finished = [
            task for task in self.tasks.values()
            if task.status in (InstallStatus.SUCCESS, InstallStatus.FAILED)
        ]
        if len(finished) <= MAX_COMPLETED_TASKS:
            return
        finished.sort(key=lambda t: t.finished_at or t.started_at or datetime.min)
        for task in finished[: len(finished) - MAX_COMPLETED_TASKS]:
            self.tasks.pop(task.task_id, None)

    def shutdown(self, wait: bool = False) -> None:
        """关闭任务池（测试或应用退出时调用）。"""
        with self._lock:
            self._closed = True
            for task_id in list(self._pending):
                task = self.tasks.get(task_id)
                if task is not None and task.status == InstallStatus.PENDING:
                    task.mark_failed(CANCELLED_MESSAGE)
            self._pending.clear()
            self._condition.notify_all()
        self._executor.shutdown(wait=wait, cancel_futures=True)


_shared_pool: Optional[PluginTaskPool] = None
_shared_pool_lock = threading.Lock()


def get_shared_plugin_task_pool() -> PluginTaskPool:
    """获取应用运行期共享的插件任务池（安装与插件管理控制器共用）。"""
    global _shared_pool
    with _shared_pool_lock:
        if _shared_pool is None or _shared_pool._closed:
            _shared_pool = PluginTaskPool(max_workers=DEFAULT_MAX_WORKERS)
        return _shared_pool


def reset_shared_plugin_task_pool_for_testing() -> None:
    """仅供测试：关闭并丢弃共享任务池，避免用例间串扰。"""
    global _shared_pool
    with _shared_pool_lock:
        if _shared_pool is not None:
            _shared_pool.shutdown(wait=False)
        _shared_pool = None


def make_task_progress_callback(
    task: InstallTask,
    external_callback: Optional[ProgressCallback] = None,
) -> ProgressCallback:
    """把插件的 {stage, progress, message, detail} 进度回调桥接到统一任务对象。"""

    def callback(data: Dict[str, Any]) -> None:
        if isinstance(data, dict):
            stage = data.get('stage') or task.stage
            detail = data.get('detail') or data.get('message') or task.current_package
            progress_value = data.get('progress')
            if isinstance(progress_value, (int, float)) and progress_value >= 0:
                task.update_progress(stage, float(progress_value), str(detail or ''))
            else:
                task.current_package = str(detail or '')
            if task.status == InstallStatus.RUNNING:
                task.stage = str(stage.value if hasattr(stage, 'value') else stage)
        if external_callback is not None:
            try:
                external_callback(data)
            except Exception:  # noqa: BLE001 - 推送进度失败不影响任务执行
                pass

    return callback
