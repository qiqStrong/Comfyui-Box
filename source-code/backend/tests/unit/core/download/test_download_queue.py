"""下载任务队列测试。

重点锁住三件事：
1. **凭据不落盘** —— token 写进 JSON 等于泄露；
2. **重启后不重下** —— 未完成任务转 paused，半成品还在；
3. **并发有上限** —— 同时下 4 个 30GB 只会互相抢带宽。
"""

import json
import sys
import threading
import time
from pathlib import Path

import pytest

_BACKEND_DIR = Path(__file__).resolve().parents[4]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _path in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from backend.src.core.download.service import queue as queue_mod  # noqa: E402
from backend.src.core.download.errors import DownloadCancelled, NetworkError  # noqa: E402
from backend.src.core.download.entity.task import (  # noqa: E402
    STATE_CANCELLED,
    STATE_DONE,
    STATE_DOWNLOADING,
    STATE_ERROR,
    STATE_PAUSED,
    STATE_QUEUED,
    TaskSpec,
)
from backend.src.core.download.service.queue import DownloadQueue  # noqa: E402


def _spec(task_id: str, dest: str, **kwargs) -> TaskSpec:
    return TaskSpec(
        id=task_id,
        sources=[{"url": "https://x/a.bin", "label": "测试源", "headers": {}}],
        destination=dest,
        label=kwargs.pop("label", task_id),
        **kwargs,
    )


@pytest.fixture
def store(tmp_path) -> str:
    return str(tmp_path / "downloads.json")


def _fake_download(monkeypatch, behavior):
    """把 queue.download 换成可控替身。behavior(done_bytes, should_cancel) 决定结果。"""
    def fake(request):
        request.on_progress and request.on_progress(0, 1000)
        return behavior(request)

    monkeypatch.setattr(queue_mod, "download", fake)


def _ok_result(size=1000):
    class _R:
        pass

    result = _R()
    result.size = size
    result.source_label = "测试源"
    return result


# ------------------------------------------------------------- 基本流转


def test_add_and_complete(store, tmp_path, monkeypatch):
    _fake_download(monkeypatch, lambda req: _ok_result())

    q = DownloadQueue(store, max_workers=2)
    q.add([_spec("t1", str(tmp_path / "a.bin"))])
    assert q.wait_idle(5)

    view = q.get("t1")
    assert view["state"] == STATE_DONE
    assert view["done"] == 1000


def test_task_list_preserves_order(store, tmp_path, monkeypatch):
    _fake_download(monkeypatch, lambda req: _ok_result())

    q = DownloadQueue(store, max_workers=4)
    q.add([_spec("t1", str(tmp_path / "a.bin")), _spec("t2", str(tmp_path / "b.bin"))])
    q.wait_idle(5)

    assert [item["id"] for item in q.list_tasks()] == ["t1", "t2"]


def test_error_is_reported_with_user_friendly_message(store, tmp_path, monkeypatch):
    def boom(request):
        raise NetworkError("连接断了")

    _fake_download(monkeypatch, boom)

    q = DownloadQueue(store, max_workers=1)
    q.add([_spec("t1", str(tmp_path / "a.bin"))])
    assert q.wait_idle(5)

    view = q.get("t1")
    assert view["state"] == STATE_ERROR
    assert "网络" in view["error"], "错误要给用户看得懂的话，不是异常类名"


def test_unexpected_exception_does_not_kill_queue(store, tmp_path, monkeypatch):
    def boom(request):
        raise RuntimeError("意料之外的崩")

    _fake_download(monkeypatch, boom)

    q = DownloadQueue(store, max_workers=1)
    q.add([_spec("t1", str(tmp_path / "a.bin"))])
    assert q.wait_idle(5)

    assert q.get("t1")["state"] == STATE_ERROR


# ------------------------------------------------------------- 凭据不落盘


def test_credentials_never_persisted(store, tmp_path, monkeypatch):
    """token 写进 JSON 等于泄露 —— 落盘前必须抹掉。"""
    _fake_download(monkeypatch, lambda req: _ok_result())

    spec = _spec("t1", str(tmp_path / "a.bin"))
    spec.sources = [{
        "url": "https://huggingface.co/x/a.bin",
        "label": "HF",
        "headers": {"Authorization": "Bearer super-secret", "Accept": "application/json"},
    }]

    q = DownloadQueue(store, max_workers=1)
    q.add([spec])
    q.wait_idle(5)

    raw = Path(store).read_text(encoding="utf-8")
    assert "super-secret" not in raw, "凭据绝不能落盘"
    assert "Authorization" not in raw
    assert "application/json" in raw, "非敏感头应当保留"


def test_credentials_injected_at_runtime(store, tmp_path, monkeypatch):
    seen = {}

    def capture(request):
        seen["credentials"] = request.credentials
        return _ok_result()

    _fake_download(monkeypatch, capture)

    q = DownloadQueue(
        store, max_workers=1,
        credentials_provider=lambda spec: {"Authorization": "Bearer runtime-token"},
    )
    q.add([_spec("t1", str(tmp_path / "a.bin"))])
    q.wait_idle(5)

    assert seen["credentials"] == {"Authorization": "Bearer runtime-token"}


def test_cookie_and_api_key_headers_also_redacted(store, tmp_path, monkeypatch):
    _fake_download(monkeypatch, lambda req: _ok_result())

    spec = _spec("t1", str(tmp_path / "a.bin"))
    spec.sources = [{
        "url": "https://x/a.bin",
        "label": "X",
        "headers": {"Cookie": "session=abc", "X-Api-Key": "k123"},
    }]

    q = DownloadQueue(store, max_workers=1)
    q.add([spec])
    q.wait_idle(5)

    raw = Path(store).read_text(encoding="utf-8")
    assert "session=abc" not in raw
    assert "k123" not in raw


# ------------------------------------------------------------- 重启恢复


def test_interrupted_tasks_become_paused_on_reload(store, tmp_path, monkeypatch):
    """上次退出时正在下的任务，重启后必须是 paused 且可续传，不是重下。"""
    Path(store).write_text(json.dumps({
        "sequence": 3,
        "tasks": [
            {
                "spec": {
                    "id": "t1",
                    "sources": [{"url": "https://x/a.bin", "label": "X", "headers": {}}],
                    "destination": str(tmp_path / "a.bin"),
                    "label": "模型A",
                },
                "state": {"state": STATE_DOWNLOADING, "done": 500, "total": 1000},
            }
        ],
    }, ensure_ascii=False), encoding="utf-8")

    q = DownloadQueue(store, max_workers=1)

    view = q.get("t1")
    assert view["state"] == STATE_PAUSED, "未完成任务重启后应转 paused"
    assert "继续" in view["note"], "提示用户可以续传"
    assert view["done"] == 500, "已下进度必须保留"


def test_queued_task_also_becomes_paused(store, tmp_path):
    Path(store).write_text(json.dumps({
        "tasks": [{
            "spec": {
                "id": "t1",
                "sources": [{"url": "https://x/a.bin", "label": "X", "headers": {}}],
                "destination": str(tmp_path / "a.bin"),
            },
            "state": {"state": STATE_QUEUED},
        }]
    }), encoding="utf-8")

    q = DownloadQueue(store)

    assert q.get("t1")["state"] == STATE_PAUSED


def test_finished_tasks_keep_state_on_reload(store, tmp_path):
    Path(store).write_text(json.dumps({
        "tasks": [{
            "spec": {
                "id": "t1",
                "sources": [{"url": "https://x/a.bin", "label": "X", "headers": {}}],
                "destination": str(tmp_path / "a.bin"),
            },
            "state": {"state": STATE_DONE, "done": 1000, "total": 1000},
        }]
    }), encoding="utf-8")

    q = DownloadQueue(store)

    assert q.get("t1")["state"] == STATE_DONE, "已完成的任务不该被改回 paused"


def test_corrupt_store_does_not_crash(store):
    Path(store).write_text("{ 这不是 JSON", encoding="utf-8")

    q = DownloadQueue(store)

    assert q.list_tasks() == []


def test_missing_store_starts_empty(store):
    q = DownloadQueue(store)

    assert q.list_tasks() == []


# ------------------------------------------------------------- 并发上限


def test_respects_max_workers(store, tmp_path, monkeypatch):
    running = {"now": 0, "peak": 0}
    lock = threading.Lock()

    def slow(request):
        with lock:
            running["now"] += 1
            running["peak"] = max(running["peak"], running["now"])
        time.sleep(0.15)
        with lock:
            running["now"] -= 1
        return _ok_result()

    _fake_download(monkeypatch, slow)

    q = DownloadQueue(store, max_workers=2)
    q.add([_spec(f"t{i}", str(tmp_path / f"{i}.bin")) for i in range(5)])
    assert q.wait_idle(10)

    assert running["peak"] <= 2, f"并发峰值 {running['peak']} 超过上限 2"
    assert all(item["state"] == STATE_DONE for item in q.list_tasks())


# ------------------------------------------------------------- 暂停/继续/取消


def test_pause_queued_task(store, tmp_path, monkeypatch):
    gate = threading.Event()

    def blocked(request):
        gate.wait(2)
        return _ok_result()

    _fake_download(monkeypatch, blocked)

    q = DownloadQueue(store, max_workers=1)
    q.add([_spec("t1", str(tmp_path / "a.bin")), _spec("t2", str(tmp_path / "b.bin"))])
    time.sleep(0.1)

    assert q.pause("t2") is True
    assert q.get("t2")["state"] == STATE_PAUSED
    gate.set()
    q.wait_idle(5)


def test_pause_running_task_marks_paused(store, tmp_path, monkeypatch):
    def cancelled(request):
        raise DownloadCancelled("已取消")

    _fake_download(monkeypatch, cancelled)

    q = DownloadQueue(store, max_workers=1)
    q.add([_spec("t1", str(tmp_path / "a.bin"))])
    q.wait_idle(5)

    assert q.get("t1")["state"] == STATE_PAUSED


def test_resume_requeues_paused_task(store, tmp_path, monkeypatch):
    """paused 的任务点继续后应当重新排队并真的下完。"""
    calls = {"n": 0}

    def first_cancels(request):
        calls["n"] += 1
        if calls["n"] == 1:
            raise DownloadCancelled("第一次被暂停")
        return _ok_result()

    _fake_download(monkeypatch, first_cancels)

    q = DownloadQueue(store, max_workers=1)
    q.add([_spec("t1", str(tmp_path / "a.bin"))])
    q.wait_idle(5)
    assert q.get("t1")["state"] == STATE_PAUSED

    assert q.resume("t1") is True
    q.wait_idle(5)

    assert q.get("t1")["state"] == STATE_DONE
    assert calls["n"] == 2, "继续应当真的再跑一次"


def test_resume_rejects_finished_task(store, tmp_path, monkeypatch):
    _fake_download(monkeypatch, lambda req: _ok_result())

    q = DownloadQueue(store, max_workers=1)
    q.add([_spec("t1", str(tmp_path / "a.bin"))])
    q.wait_idle(5)

    assert q.resume("t1") is False, "已完成的任务不能继续"


def test_cancel_marks_cancelled(store, tmp_path, monkeypatch):
    gate = threading.Event()

    def blocked(request):
        gate.wait(2)
        return _ok_result()

    _fake_download(monkeypatch, blocked)

    q = DownloadQueue(store, max_workers=1)
    q.add([_spec("t1", str(tmp_path / "a.bin"))])
    time.sleep(0.1)

    assert q.cancel("t1") is True
    assert q.get("t1")["state"] == STATE_CANCELLED
    gate.set()
    q.wait_idle(5)


def test_cancel_unknown_task_returns_false(store):
    q = DownloadQueue(store)

    assert q.cancel("nope") is False


def test_retry_works_on_error_task(store, tmp_path, monkeypatch):
    calls = {"n": 0}

    def flaky(request):
        calls["n"] += 1
        if calls["n"] == 1:
            raise NetworkError("第一次失败")
        return _ok_result()

    _fake_download(monkeypatch, flaky)

    q = DownloadQueue(store, max_workers=1)
    q.add([_spec("t1", str(tmp_path / "a.bin"))])
    q.wait_idle(5)
    assert q.get("t1")["state"] == STATE_ERROR

    assert q.retry("t1") is True
    q.wait_idle(5)

    assert q.get("t1")["state"] == STATE_DONE


# ------------------------------------------------------------- 清理


def test_clear_finished_removes_terminal_tasks(store, tmp_path, monkeypatch):
    _fake_download(monkeypatch, lambda req: _ok_result())

    q = DownloadQueue(store, max_workers=2)
    q.add([_spec("t1", str(tmp_path / "a.bin")), _spec("t2", str(tmp_path / "b.bin"))])
    q.wait_idle(5)

    assert q.clear_finished() == 2
    assert q.list_tasks() == []


def test_remove_rejects_running_task(store, tmp_path, monkeypatch):
    gate = threading.Event()

    def blocked(request):
        gate.wait(2)
        return _ok_result()

    _fake_download(monkeypatch, blocked)

    q = DownloadQueue(store, max_workers=1)
    q.add([_spec("t1", str(tmp_path / "a.bin"))])
    time.sleep(0.1)

    assert q.remove("t1") is False, "正在下载的任务不能直接移除"
    gate.set()
    q.wait_idle(5)


def test_next_id_increments(store):
    q = DownloadQueue(store)

    assert q.next_id() != q.next_id()


def test_spec_roundtrip_preserves_fields():
    spec = TaskSpec(
        id="t1",
        sources=[{"url": "https://x/a.bin", "label": "X", "headers": {}}],
        destination="/tmp/a.bin",
        expected_size=12345,
        expected_digest="abc",
        connections=8,
        auto_route=True,
        fingerprint={"version": "v1"},
    )

    restored = TaskSpec.from_json(spec.to_json())

    assert restored.expected_size == 12345
    assert restored.connections == 8
    assert restored.auto_route is True
    assert restored.fingerprint == {"version": "v1"}


def test_spec_ignores_unknown_fields_from_newer_version():
    restored = TaskSpec.from_json({
        "id": "t1",
        "sources": [],
        "destination": "/tmp/a.bin",
        "brand_new_field": "x",
    })

    assert restored.id == "t1"


def test_to_request_builds_downloadable_request(tmp_path):
    spec = TaskSpec(
        id="t1",
        sources=[{"url": "https://x/a.bin", "label": "X", "headers": {"Accept": "*/*"}}],
        destination=str(tmp_path / "a.bin"),
        connections=8,
    )

    request = spec.to_request(credentials={"Authorization": "Bearer t"})

    assert request.destination == str(tmp_path / "a.bin")
    assert request.connections == 8
    assert request.credentials == {"Authorization": "Bearer t"}
    assert request.sources[0].label == "X"
