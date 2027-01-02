"""下载任务队列：持久化、并发调度、暂停/继续/取消/重试。

    一句话    让下载能跑几小时：持久化、并发上限、暂停/继续/取消/重试
    改这里    状态机流转、并发调度、持久化格式、重启恢复策略
    别在这    定义任务字段（entity/task.py）、实现传输细节、拼 URL、算哈希
    依赖      engine / entity.task / errors

为什么需要它：30GB 的下载要跑几小时，不能绑在一次同步调用上 ——
用户要能关掉窗口再回来、同时下几个模型、暂停让带宽给别的事。

照 llama-manager `DlManager` 的形态实现，几条关键设计：

1. **任务声明可序列化，请求不可序列化。** `DownloadRequest` 里有回调和代理，
   存不进 JSON；所以持久化的是 `TaskSpec`（纯数据），运行时才组装成请求。
2. **凭据绝不落盘。** 落盘前把 Authorization / Cookie 这类头抹掉，
   运行时由 `credentials_provider` 重新提供。token 写进 JSON 等于泄露。
3. **重启后未完成任务转 paused 而不是重下。** 半成品和区间状态都还在，
   用户点「继续」就接着下 —— 这正是分片进度实时落盘的价值所在。
4. **并发有上限。** 同时下 4 个 30GB 只会互相抢带宽，总耗时不会变短。
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Callable, Dict, List, Optional, Sequence

from backend.src.utils.logger import app_logger as logger

from ..entity.task import (
    INTERRUPTED_STATES,
    STATE_CANCELLED,
    STATE_DONE,
    STATE_DOWNLOADING,
    STATE_ERROR,
    STATE_PAUSED,
    STATE_QUEUED,
    TaskSpec,
    TaskState,
)
from ..errors import DownloadCancelled, DownloadError, describe_for_user
from .engine import discard_partial, download

DEFAULT_MAX_WORKERS = 2
PROGRESS_PERSIST_INTERVAL = 2.0


class DownloadQueue:
    """下载任务队列。

    Args:
        store_path: 任务记录文件路径。
        max_workers: 同时下载的任务数上限。
        credentials_provider: 按任务提供凭据（不落盘，运行时注入）。
    """

    def __init__(
        self,
        store_path: str,
        *,
        max_workers: int = DEFAULT_MAX_WORKERS,
        credentials_provider: Optional[Callable[[TaskSpec], Optional[Dict[str, str]]]] = None,
    ) -> None:
        self._store_path = store_path
        self._max_workers = max(1, max_workers)
        self._credentials_provider = credentials_provider
        self._lock = threading.RLock()
        self._specs: Dict[str, TaskSpec] = {}
        self._states: Dict[str, TaskState] = {}
        self._order: List[str] = []
        self._cancel_flags: Dict[str, threading.Event] = {}
        self._threads: Dict[str, threading.Thread] = {}
        self._sequence = 0
        self._load()

    # --------------------------------------------------------- 对外 API

    def add(self, specs: Sequence[TaskSpec]) -> List[str]:
        """加入队列并触发调度，返回任务 id 列表。"""
        added: List[str] = []
        with self._lock:
            for spec in specs:
                if spec.id in self._specs:
                    continue
                self._specs[spec.id] = spec
                self._states[spec.id] = TaskState(
                    total=spec.expected_size, created_at=time.time(), updated_at=time.time()
                )
                self._order.append(spec.id)
                self._cancel_flags[spec.id] = threading.Event()
                added.append(spec.id)
            self._persist()
        self._schedule()
        return added

    def next_id(self) -> str:
        """生成下一个任务 id。"""
        with self._lock:
            self._sequence += 1
            return f"dl-{self._sequence}"

    def list_tasks(self) -> List[Dict[str, object]]:
        """列出所有任务（按创建顺序）。"""
        with self._lock:
            return [self._view(task_id) for task_id in self._order]

    def get(self, task_id: str) -> Optional[Dict[str, object]]:
        with self._lock:
            return self._view(task_id) if task_id in self._specs else None

    def pause(self, task_id: str) -> bool:
        """暂停：正在下的会被取消回调打断，进度保留。"""
        with self._lock:
            state = self._states.get(task_id)
            if state is None or state.state not in (STATE_QUEUED, STATE_DOWNLOADING):
                return False
            state.state = STATE_PAUSED
            state.note = "已暂停，可随时继续断点续传"
            state.speed = 0.0
            state.updated_at = time.time()
            self._cancel_flags[task_id].set()
            self._persist()
        return True

    def resume(self, task_id: str) -> bool:
        """继续：重新排队，引擎会从已有半成品续传。"""
        with self._lock:
            state = self._states.get(task_id)
            if state is None or state.state not in (STATE_PAUSED, STATE_ERROR):
                return False
            state.state = STATE_QUEUED
            state.note = "排队中"
            state.error = ""
            state.updated_at = time.time()
            self._cancel_flags[task_id] = threading.Event()
            self._persist()
        self._schedule()
        return True

    def cancel(self, task_id: str, delete_partial: bool = True) -> bool:
        """取消：可选丢弃半成品。"""
        with self._lock:
            if task_id not in self._specs:
                return False
            state = self._states[task_id]
            if state.state in (STATE_DONE, STATE_CANCELLED):
                return False
            self._cancel_flags[task_id].set()
            state.state = STATE_CANCELLED
            state.note = "已取消"
            state.speed = 0.0
            state.finished_at = time.time()
            spec = self._specs[task_id]
            self._persist()
        if delete_partial:
            discard_partial(spec.to_request())
        return True

    def retry(self, task_id: str) -> bool:
        """重试失败任务（等价于 resume，但语义更明确）。"""
        return self.resume(task_id)

    def remove(self, task_id: str) -> bool:
        """从列表移除记录（不删已下载文件）。"""
        with self._lock:
            if task_id not in self._specs:
                return False
            state = self._states[task_id]
            if state.state == STATE_DOWNLOADING:
                return False
            del self._specs[task_id]
            del self._states[task_id]
            self._order.remove(task_id)
            self._cancel_flags.pop(task_id, None)
            self._persist()
        return True

    def clear_finished(self) -> int:
        """清理终态记录，返回清理条数。"""
        with self._lock:
            finished = [
                task_id for task_id in self._order
                if self._states[task_id].state in (STATE_DONE, STATE_CANCELLED)
            ]
            for task_id in finished:
                del self._specs[task_id]
                del self._states[task_id]
                self._order.remove(task_id)
                self._cancel_flags.pop(task_id, None)
            self._persist()
        return len(finished)

    def wait_idle(self, timeout: float = 30.0) -> bool:
        """等所有在跑的任务结束（测试与优雅退出用）。"""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            with self._lock:
                if not any(item.is_alive() for item in self._threads.values()):
                    return True
            time.sleep(0.05)
        return False

    # --------------------------------------------------------- 调度与执行

    def _schedule(self) -> None:
        """在并发上限内把排队任务拉起来。"""
        while True:
            with self._lock:
                running = sum(1 for item in self._threads.values() if item.is_alive())
                if running >= self._max_workers:
                    return
                task_id = self._next_queued()
                if task_id is None:
                    return
                self._states[task_id].state = STATE_DOWNLOADING
                self._states[task_id].note = "正在下载"
                self._states[task_id].updated_at = time.time()
                thread = threading.Thread(
                    target=self._run_task, args=(task_id,), name=f"dl-task-{task_id}", daemon=True
                )
                self._threads[task_id] = thread
                self._persist()
            thread.start()

    def _next_queued(self) -> Optional[str]:
        for task_id in self._order:
            if self._states[task_id].state == STATE_QUEUED:
                return task_id
        return None

    def _run_task(self, task_id: str) -> None:
        spec = self._specs[task_id]
        cancel_flag = self._cancel_flags[task_id]
        last_persist = [0.0]

        def on_progress(done: int, total: int) -> None:
            with self._lock:
                state = self._states[task_id]
                if state.state != STATE_DOWNLOADING:
                    return
                now = time.monotonic()
                if now - last_persist[0] < PROGRESS_PERSIST_INTERVAL:
                    return
                last_persist[0] = now
                state.done = done
                if total > 0:
                    state.total = total
                state.updated_at = time.time()

        credentials = (
            self._credentials_provider(spec) if self._credentials_provider else None
        )
        try:
            result = download(spec.to_request(
                credentials=credentials,
                on_progress=on_progress,
                should_cancel=cancel_flag.is_set,
            ))
        except DownloadCancelled:
            self._settle(task_id, STATE_PAUSED, note="已暂停，可随时继续断点续传")
            return
        except DownloadError as error:
            # 区分「用户按了暂停」和「真失败」：暂停时标志位是 set 的
            if cancel_flag.is_set():
                self._settle(task_id, STATE_PAUSED, note="已暂停，可随时继续断点续传")
            else:
                self._settle(task_id, STATE_ERROR, error=describe_for_user(error))
            return
        except Exception as error:  # 队列不能因单个任务崩掉
            logger.error(f"[下载队列] 任务 {task_id} 意外失败：{error}")
            self._settle(task_id, STATE_ERROR, error=f"下载失败：{error}")
            return

        self._settle(
            task_id, STATE_DONE, done=result.size, total=result.size,
            source_label=result.source_label, note="下载完成",
        )

    def _settle(self, task_id: str, state: str, **updates: object) -> None:
        """统一收尾：更新状态、落盘、触发下一轮调度。"""
        with self._lock:
            current = self._states[task_id]
            current.state = state
            current.speed = 0.0
            current.updated_at = time.time()
            if state in (STATE_DONE, STATE_ERROR, STATE_CANCELLED):
                current.finished_at = time.time()
            for key, value in updates.items():
                setattr(current, key, value)
            self._persist()
        self._schedule()

    # --------------------------------------------------------- 持久化

    def _persist(self) -> None:
        """原子写入任务记录。写失败只告警 —— 丢记录不该让下载崩掉。"""
        payload = {
            "sequence": self._sequence,
            "tasks": [
                {
                    "spec": self._specs[task_id].to_json(),
                    "state": self._states[task_id].to_json(),
                }
                for task_id in self._order
            ],
        }
        tmp_path = self._store_path + ".tmp"
        try:
            os.makedirs(os.path.dirname(self._store_path) or ".", exist_ok=True)
            with open(tmp_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self._store_path)
        except (OSError, TypeError, ValueError) as error:
            logger.warning(f"[下载队列] 任务记录写入失败：{error}")
            _remove_quietly(tmp_path)

    def _load(self) -> None:
        """读取任务记录；上次没跑完的一律转 paused，等用户点继续。"""
        try:
            with open(self._store_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(payload, dict):
            return

        self._sequence = int(payload.get("sequence") or 0)
        for item in payload.get("tasks") or []:
            try:
                spec = TaskSpec.from_json(item.get("spec") or {})
            except (TypeError, ValueError):
                continue
            state_data = item.get("state") or {}
            state = TaskState(**{
                key: value for key, value in state_data.items()
                if key in TaskState.__dataclass_fields__
            })
            if state.state in INTERRUPTED_STATES:
                state.state = STATE_PAUSED
                state.note = "上次退出时未完成，点「继续」断点续传"
                state.speed = 0.0
            self._specs[spec.id] = spec
            self._states[spec.id] = state
            self._order.append(spec.id)
            self._cancel_flags[spec.id] = threading.Event()

    def _view(self, task_id: str) -> Dict[str, object]:
        spec = self._specs[task_id]
        state = self._states[task_id]
        return {
            "id": task_id,
            "label": spec.label or os.path.basename(spec.destination),
            "destination": spec.destination,
            "state": state.state,
            "done": state.done,
            "total": state.total,
            "percentage": int(state.done * 100 / state.total) if state.total > 0 else 0,
            "error": state.error,
            "note": state.note,
            "source_label": state.source_label,
        }


def _remove_quietly(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


__all__ = ["DownloadQueue", "DEFAULT_MAX_WORKERS", "PROGRESS_PERSIST_INTERVAL"]
