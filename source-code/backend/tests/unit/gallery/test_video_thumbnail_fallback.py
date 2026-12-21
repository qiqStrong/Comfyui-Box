"""视频缩略图生成回退与补齐测试

覆盖：
- 缩略图缺失的视频资产，缩略图路由返回 404（不回退成 mp4 原文件）
- 视频取帧：中间帧失败时依次回退到其它位置，跳过纯黑帧
- 生成缩略图写入 thumbnails/ 目录并返回相对路径，文件可被 PIL 打开
- backfill_video_thumbnails 只为缺失缩略图的视频资产生成并写回
"""

import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.gallery import controller as controller_module  # noqa: E402
from backend.src.gallery import scanner as scanner_module  # noqa: E402
from backend.src.gallery import storage as storage_module  # noqa: E402
from backend.src.gallery.models import Asset  # noqa: E402
from backend.src.gallery.scanner import GalleryScanner  # noqa: E402
from backend.src.utils.http_server import StaticFileServer  # noqa: E402


def _video_asset(asset_id: str, thumbnail_path=None, file_path=None) -> Asset:
    return Asset(
        id=asset_id,
        filename="clip.mp4",
        file_path=file_path or f"D:/gallery/{asset_id}.mp4",
        asset_type="video",
        width=1024,
        height=768,
        size=1024,
        created_at=datetime(2026, 1, 1).isoformat(),
        thumbnail_path=thumbnail_path,
    )


def _make_webp_bytes() -> bytes:
    payload = b"VP8 " + b"\x00" * 16
    return b"RIFF" + (len(payload) + 4).to_bytes(4, "little") + b"WEBP" + payload


@pytest.fixture
def gallery_client(tmp_path, monkeypatch):
    """隔离的资产库：一个带缩略图的视频资产"""
    thumbnails = tmp_path / "thumbnails"
    thumbnails.mkdir()
    (thumbnails / "clip.webp").write_bytes(_make_webp_bytes())
    video = _video_asset("vid-1", thumbnail_path="thumbnails/clip.webp")
    monkeypatch.setattr(controller_module.gallery_controller, "_data_dir", tmp_path)
    monkeypatch.setattr(
        storage_module.gallery_storage,
        "get_asset_by_id",
        lambda asset_id: video if asset_id == video.id else None,
    )
    server = StaticFileServer(tmp_path, port=0)
    return server.app.test_client()


def test_缩略图缺失的视频资产返回404而不是mp4(gallery_client):
    # fixture 里的缩略图文件被清理，且视频源文件不存在 → 按需生成失败 → 404
    thumbnail = Path(controller_module.gallery_controller._data_dir) / "thumbnails" / "clip.webp"
    thumbnail.unlink()

    response = gallery_client.get("/gallery/thumbnail/vid-1")

    assert response.status_code == 404
    assert "video" not in response.content_type


class FakeCap:
    """模拟 VideoCapture：按脚本返回读取结果"""

    def __init__(self, reads, frame_count=100, fps=25.0, opened=True):
        self._reads = list(reads)
        self._frame_count = frame_count
        self._fps = fps
        self._opened = opened
        self.released = False
        self.positions = []

    def isOpened(self):
        return self._opened

    def get(self, prop):
        try:
            import cv2
        except Exception:
            return 0
        if prop == cv2.CAP_PROP_FRAME_COUNT:
            return self._frame_count
        if prop == cv2.CAP_PROP_FPS:
            return self._fps
        return 0

    def set(self, prop, value):
        self.positions.append((prop, value))
        return True

    def read(self):
        if self._reads:
            return self._reads.pop(0)
        return False, None

    def release(self):
        self.released = True


def _frame(value: int):
    import numpy as np

    return np.full((60, 80, 3), value, dtype=np.uint8)


def test_取帧时中间帧失败会回退到其它位置():
    # 第一次 read 失败，第二次成功
    cap = FakeCap([(False, None), (True, _frame(120))])
    frame = GalleryScanner._read_video_frame(cap)
    assert frame is not None
    assert len(cap.positions) >= 2


def test_取帧时跳过纯黑帧():
    import numpy as np

    black = np.zeros((60, 80, 3), dtype=np.uint8)
    cap = FakeCap([(True, black), (True, _frame(200))], frame_count=100, fps=25.0)
    frame = GalleryScanner._read_video_frame(cap)
    assert frame is not None
    assert float(frame.mean()) > 3.0


def test_取帧全失败返回None():
    cap = FakeCap([], frame_count=0, fps=0)
    assert GalleryScanner._read_video_frame(cap) is None


def test_视频缩略图生成写出webp(tmp_path, monkeypatch):
    scanner = GalleryScanner()
    thumbnails = tmp_path / "thumbnails"
    monkeypatch.setattr(scanner, "_thumbnails_dir", thumbnails)

    video_path = tmp_path / "clip.mp4"
    video_path.write_bytes(b"fake")

    fake_cap = FakeCap([(True, _frame(128))])
    import cv2

    monkeypatch.setattr(cv2, "VideoCapture", lambda _path: fake_cap)
    monkeypatch.setattr(scanner, "_to_ascii_temp", lambda p: p)

    rel_path = scanner._generate_video_thumbnail(video_path)

    assert rel_path is not None
    assert rel_path.startswith("thumbnails/") and rel_path.endswith(".webp")
    saved = tmp_path / rel_path
    assert saved.exists()
    assert fake_cap.released is True
    from PIL import Image

    with Image.open(saved) as img:
        assert img.format == "WEBP"
        assert max(img.size) <= 300


def test_缩略图生成失败返回None(tmp_path, monkeypatch):
    scanner = GalleryScanner()
    monkeypatch.setattr(scanner, "_thumbnails_dir", tmp_path / "thumbnails")
    video_path = tmp_path / "broken.mp4"
    video_path.write_bytes(b"fake")

    import cv2

    monkeypatch.setattr(cv2, "VideoCapture", lambda _path: FakeCap([], opened=False))
    monkeypatch.setattr(scanner, "_to_ascii_temp", lambda p: p)

    assert scanner._generate_video_thumbnail(video_path) is None


def test_补齐只为缺失缩略图的视频资产生成(tmp_path, monkeypatch):
    scanner = GalleryScanner()
    monkeypatch.setattr(scanner, "_thumbnails_dir", tmp_path / "thumbnails")

    video_file = tmp_path / "a.mp4"
    video_file.write_bytes(b"fake")
    missing = _video_asset("a", thumbnail_path=None, file_path=str(video_file))
    existing_thumb = tmp_path / "thumbnails" / "b.webp"
    existing_thumb.parent.mkdir(parents=True, exist_ok=True)
    existing_thumb.write_bytes(b"x")
    has_thumb = _video_asset("b", thumbnail_path="thumbnails/b.webp", file_path=str(video_file))
    image_asset = Asset(
        id="img", filename="c.png", file_path=str(video_file), asset_type="image",
        width=1, height=1, size=1, created_at=datetime(2026, 1, 1).isoformat(), thumbnail_path=None,
    )

    gallery_storage = MagicMock()
    gallery_storage.get_assets.return_value = [missing, has_thumb, image_asset]
    monkeypatch.setattr(scanner_module, "gallery_storage", gallery_storage)
    monkeypatch.setattr(GalleryScanner, "_thumbnails_backfilled", False)
    monkeypatch.setattr(scanner, "_generate_video_thumbnail", lambda _p: "thumbnails/new.webp")

    updated = scanner.backfill_video_thumbnails()

    assert updated == 1
    gallery_storage.update_assets_batch.assert_called_once_with(
        {"a": {"thumbnail_path": "thumbnails/new.webp"}}
    )


def test_批量更新只落盘一次(tmp_path, monkeypatch):
    storage = storage_module.GalleryStorage()
    monkeypatch.setattr(storage, "_data_dir", tmp_path)
    monkeypatch.setattr(storage, "_assets_file", tmp_path / "assets.json")
    monkeypatch.setattr(storage, "_thumbnails_dir", tmp_path / "thumbnails")
    first = _video_asset("v1", thumbnail_path=None)
    second = _video_asset("v2", thumbnail_path=None)
    storage._data = storage_module.GalleryData(version="1.0", settings=storage_module.GallerySettings(), assets=[first, second])

    saves = []
    monkeypatch.setattr(storage, "save", lambda: saves.append(1) or True)

    updated = storage.update_assets_batch({"v1": {"thumbnail_path": "thumbnails/1.webp"}, "v2": {"thumbnail_path": "thumbnails/2.webp"}})

    assert updated == 2
    assert first.thumbnail_path == "thumbnails/1.webp"
    assert second.thumbnail_path == "thumbnails/2.webp"
    assert len(saves) == 1
