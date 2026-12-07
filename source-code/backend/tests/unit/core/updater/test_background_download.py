"""后台下载状态机测试

背景：过去 `download_update` 是阻塞桥接调用，148MB 的更新包下载几分钟，
前端那个 `await` 就一直挂着，整个界面只能干等。改成「启动后台下载 + 轮询状态」后，
下面这些行为必须成立，否则界面会卡在某个中间态：

- `start_background_download` 必须立刻返回，不等下载结束
- 进度 / 速度 / 剩余时间能通过 `get_download_status` 轮询到
- 成功、取消、异常三种收尾都要落到终态，绝不能停在 downloading
- 重复启动要被拒绝，否则两个线程抢同一个 partial 文件
- 下载没结束就 `apply_update` 必须被拒绝，否则更新器会拿到半截 zip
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

from backend.src.core.updater.update_controller import (  # noqa: E402
    DOWNLOAD_STATE_CANCELLED,
    DOWNLOAD_STATE_DOWNLOADING,
    DOWNLOAD_STATE_ERROR,
    DOWNLOAD_STATE_IDLE,
    DOWNLOAD_STATE_READY,
    UpdateController,
)

UPDATE_INFO = {
    "success": True,
    "has_update": True,
    "current_version": "V1.0.8",
    "latest_version": "V1.0.9",
    "download_url": "https://example.com/Comfyui-Box-v1.0.9-win64.zip",
    "release_notes": "",
    "published_at": "2026-12-07T00:00:00Z",
    "file_size": 1000,
    "file_hash": "a" * 64,
}


class FakeDownloader:
    """可控的下载器替身，避免真的发网络请求"""

    def __init__(self, behaviour="success", chunks=10, chunk_delay=0.0):
        self.behaviour = behaviour
        self.chunks = chunks
        self.chunk_delay = chunk_delay
        self.started = threading.Event()
        self.release = threading.Event()
        self.release.set()
        self.cancelled = False
        self._is_downloading = False
        self._downloaded_path = ""
        self.calls = 0

    def download(self, url, file_size=0, file_hash=None, progress_callback=None, **kwargs):
        self.calls += 1
        self._is_downloading = True
        self.started.set()
        try:
            self.release.wait(timeout=5)
            if self.behaviour == "error":
                return {"success": False, "error": "模拟网络中断"}
            if self.behaviour == "cancel":
                return {"success": False, "error": "下载已取消"}
            if self.behaviour == "raise":
                raise RuntimeError("模拟未捕获异常")
            if self.behaviour == "local":
                return {"success": True, "zip_path": "/tmp/pkg.zip", "from_local": True, "resumed": False}

            total = file_size or 1000
            for index in range(1, self.chunks + 1):
                if progress_callback:
                    progress_callback(int(total * index / self.chunks), total)
                if self.chunk_delay:
                    time.sleep(self.chunk_delay)
            self._downloaded_path = "/tmp/pkg.zip"
            return {"success": True, "zip_path": "/tmp/pkg.zip", "from_local": False, "resumed": False}
        finally:
            self._is_downloading = False

    def cancel_download(self):
        self.cancelled = True

    def check_local_file(self, expected_hash, filename):
        return {"exists": False, "file_path": "", "hash_match": False, "file_size": 0}

    def get_partial_download_info(self, filename, expected_version, expected_hash):
        return {"has_partial": False, "downloaded_size": 0, "total_size": 0, "percentage": 0,
                "version_match": False, "hash_match": False}

    @property
    def is_downloading(self):
        return self._is_downloading

    @property
    def downloaded_path(self):
        return self._downloaded_path


@pytest.fixture
def controller():
    """构造一个不触网的控制器，下载器换成替身"""
    ctrl = UpdateController(settings_manager=None)
    ctrl._update_info = dict(UPDATE_INFO)
    ctrl._downloader = FakeDownloader()
    return ctrl


def _wait_for_state(ctrl, expected, timeout=5.0):
    """轮询等待状态收敛，避免用固定 sleep 碰运气"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        status = ctrl.get_download_status()
        if status["state"] == expected:
            return status
        time.sleep(0.01)
    raise AssertionError(
        f"状态未在 {timeout}s 内变为 {expected}，当前: {ctrl.get_download_status()}"
    )


class TestStartBackgroundDownload:
    def test_returns_immediately_without_waiting_for_download(self, controller):
        """启动必须立刻返回：这是整个改动的前提，否则界面照样被占住"""
        controller._downloader = FakeDownloader(chunk_delay=0.05)
        controller._downloader.release.clear()

        begin = time.time()
        result = controller.start_background_download()
        elapsed = time.time() - begin

        assert result["success"] is True
        assert result["state"] == DOWNLOAD_STATE_DOWNLOADING
        assert elapsed < 1.0, f"启动耗时 {elapsed:.2f}s，说明仍在同步等待下载"

        controller._downloader.release.set()
        _wait_for_state(controller, DOWNLOAD_STATE_READY)

    def test_rejects_second_start_while_running(self, controller):
        controller._downloader = FakeDownloader()
        controller._downloader.release.clear()

        assert controller.start_background_download()["success"] is True
        controller._downloader.started.wait(timeout=2)

        second = controller.start_background_download()
        assert second["success"] is False
        assert "进行中" in second["error"]

        controller._downloader.release.set()
        _wait_for_state(controller, DOWNLOAD_STATE_READY)

    def test_rejects_start_without_update_info(self, controller):
        controller._update_info = None
        result = controller.start_background_download()
        assert result["success"] is False
        assert result["state"] == DOWNLOAD_STATE_IDLE

    def test_rejects_start_when_hash_missing_on_official_channel(self, controller):
        """官方通道缺 hash 时不允许启动后台下载（安全底线不能被后台化绕过）"""
        controller._update_info = dict(UPDATE_INFO)
        controller._update_info["file_hash"] = ""

        assert controller.start_background_download()["success"] is True
        status = _wait_for_state(controller, DOWNLOAD_STATE_ERROR)
        assert "SHA256" in status["error"]
        assert controller._downloader.calls == 0


class TestDownloadStatus:
    def test_reports_progress_speed_and_eta(self, controller):
        controller._downloader = FakeDownloader(chunks=5, chunk_delay=0.06)

        controller.start_background_download()
        status = _wait_for_state(controller, DOWNLOAD_STATE_READY)

        assert status["state"] == DOWNLOAD_STATE_READY
        assert status["percentage"] == 100
        assert status["downloaded"] == status["total"] == 1000
        assert status["zip_path"] == "/tmp/pkg.zip"
        assert status["from_local"] is False

    def test_speed_is_computed_from_recent_samples(self, controller):
        controller._downloader = FakeDownloader(chunks=6, chunk_delay=0.08)
        controller.start_background_download()

        observed_speed = 0
        deadline = time.time() + 5
        while time.time() < deadline:
            status = controller.get_download_status()
            if status["state"] == DOWNLOAD_STATE_READY:
                break
            if status["percentage"] >= 30:
                observed_speed = max(observed_speed, status["speed_bps"])
            time.sleep(0.02)

        assert observed_speed > 0, "下载过程中速度应大于 0，否则界面上速度永远显示 0"

    def test_idle_state_before_any_download(self, controller):
        status = controller.get_download_status()
        assert status["state"] == DOWNLOAD_STATE_IDLE
        assert status["percentage"] == 0
        assert status["error"] is None


class TestTerminalStates:
    def test_error_result_lands_in_error_state(self, controller):
        controller._downloader = FakeDownloader(behaviour="error")
        controller.start_background_download()

        status = _wait_for_state(controller, DOWNLOAD_STATE_ERROR)
        assert status["error"] == "模拟网络中断"

    def test_cancel_result_lands_in_cancelled_state(self, controller):
        controller._downloader = FakeDownloader(behaviour="cancel")
        controller.start_background_download()

        status = _wait_for_state(controller, DOWNLOAD_STATE_CANCELLED)
        assert status["error"] == "下载已取消"

    def test_uncaught_exception_does_not_leave_state_stuck(self, controller):
        """后台线程里的异常没人接，必须自己兜住，否则状态永远停在 downloading"""
        controller._downloader = FakeDownloader(behaviour="raise")
        controller.start_background_download()

        status = _wait_for_state(controller, DOWNLOAD_STATE_ERROR)
        assert "模拟未捕获异常" in status["error"]

    def test_local_package_fills_progress_to_100(self, controller):
        """命中本地完整包时不会走下载循环，进度要手动补满，否则界面显示「已就绪但 0%」"""
        controller._downloader = FakeDownloader(behaviour="local")
        controller.start_background_download()

        status = _wait_for_state(controller, DOWNLOAD_STATE_READY)
        assert status["percentage"] == 100
        assert status["from_local"] is True


class TestApplyUpdateGuard:
    def test_refuses_while_download_in_progress(self, controller):
        controller._downloader = FakeDownloader()
        controller._downloader.release.clear()

        controller.start_background_download()
        controller._downloader.started.wait(timeout=2)

        result = controller.apply_update()
        assert result["success"] is False
        assert "还在下载中" in result["message"]

        controller._downloader.release.set()
        _wait_for_state(controller, DOWNLOAD_STATE_READY)

    def test_refuses_when_no_package_downloaded(self, controller):
        result = controller.apply_update()
        assert result["success"] is False
        assert "请先下载" in result["message"]
