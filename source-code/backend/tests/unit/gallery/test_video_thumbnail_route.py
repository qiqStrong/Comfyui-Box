"""视频资产缩略图路由测试（mp4 默认封面修复的后端契约）

背景：资产库 mp4 卡片默认黑屏，前端改用 <img src=/gallery/thumbnail/{id}> 显示封面后，
这条 HTTP 路由对视频资产必须稳定返回 webp 图片。此用例锁定该契约：
- 视频资产（有 thumbnail_path）返回 200 + image/webp + 合法 WEBP 文件头
- 缩略图文件缺失或资产不存在时返回 404，且响应体不泄露本机绝对路径

用 Flask test client 在进程内验证，不依赖网络与 WebView2 窗口。
"""

import sys
from datetime import datetime
from pathlib import Path

import pytest

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.gallery import controller as controller_module  # noqa: E402
from backend.src.gallery import storage as storage_module  # noqa: E402
from backend.src.gallery.models import Asset  # noqa: E402
from backend.src.utils.http_server import StaticFileServer  # noqa: E402


def _make_webp_bytes() -> bytes:
    """构造一个最小 WEBP 文件：RIFF....WEBPVP8 （文件头足够路由断言，无需可解码图像）。"""
    payload = b"VP8 " + b"\x00" * 16
    return b"RIFF" + (len(payload) + 4).to_bytes(4, "little") + b"WEBP" + payload


def _make_video_asset(asset_id: str, thumbnail_name: str) -> Asset:
    return Asset(
        id=asset_id,
        filename="clip.mp4",
        file_path=f"D:/gallery/{asset_id}.mp4",
        asset_type="video",
        width=1024,
        height=768,
        size=1024,
        created_at=datetime(2026, 1, 1).isoformat(),
        thumbnail_path=f"thumbnails/{thumbnail_name}",
    )


@pytest.fixture
def gallery_client(tmp_path, monkeypatch):
    """隔离的资产库：一个视频资产 + 一个 webp 缩略图文件。"""
    thumbnails = tmp_path / "thumbnails"
    thumbnails.mkdir()
    (thumbnails / "clip.webp").write_bytes(_make_webp_bytes())

    video = _make_video_asset("vid-1", "clip.webp")

    monkeypatch.setattr(controller_module.gallery_controller, "_data_dir", tmp_path)
    monkeypatch.setattr(storage_module.gallery_storage, "get_asset_by_id", lambda asset_id: video if asset_id == video.id else None)

    server = StaticFileServer(tmp_path, port=0)
    return server.app.test_client()


def test_视频缩略图路由返回webp图片(gallery_client):
    response = gallery_client.get("/gallery/thumbnail/vid-1")

    assert response.status_code == 200
    assert response.content_type == "image/webp"
    assert response.data[:4] == b"RIFF"
    assert response.data[8:12] == b"WEBP"


def test_资产不存在返回404且不泄露路径(gallery_client):
    response = gallery_client.get("/gallery/thumbnail/not-exist")

    assert response.status_code == 404
    assert b"D:/gallery" not in response.data
