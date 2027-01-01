"""TelaInstaller 单元测试：版本比较、校验解析、安全解压与目录替换。"""

import zipfile
from pathlib import Path

import pytest

from backend.src.core.tela import installer as tela_installer
from backend.src.core.tela.installer import TelaInstaller


def test_version_compare():
    assert tela_installer.is_newer_version("0.5.26", "0.5.25") is True
    assert tela_installer.is_newer_version("0.5.26", "0.5.26") is False
    assert tela_installer.is_newer_version("v0.6.0", "") is True
    assert tela_installer.is_newer_version("0.5.9", "0.5.10") is False


def test_parse_sha256sums():
    filename = "tela-windows-x86_64-cu134.zip"
    digest = "a" * 64
    text = f"{'b' * 64}  other.zip\n{digest}  *{filename}\n"
    assert tela_installer.parse_sha256sums(text, filename) == digest
    assert tela_installer.parse_sha256sums(text, "missing.zip") == ""
    assert tela_installer.parse_sha256sums("not-a-hash  file.zip", "file.zip") == ""


def test_select_release_asset():
    assets = [
        {"name": "tela-windows-x86_64-cu128.zip", "browser_download_url": "https://x/a"},
        {"name": "tela-windows-x86_64-cu134.zip", "browser_download_url": "https://x/b"},
    ]
    assert tela_installer.select_release_asset(assets, "cu134")["browser_download_url"] == "https://x/b"
    assert tela_installer.select_release_asset(assets, "cu128")["name"].endswith("cu128.zip")
    assert tela_installer.select_release_asset(assets, "cu999") is None


def test_allowed_download_url():
    assert TelaInstaller._is_allowed_url("https://github.com/sfumato-ai/tela/releases/download/v0.5.26/x.zip")
    assert TelaInstaller._is_allowed_url("https://objects.githubusercontent.com/abc")
    assert not TelaInstaller._is_allowed_url("http://github.com/x.zip")
    assert not TelaInstaller._is_allowed_url("https://evil.example.com/x.zip")
    assert not TelaInstaller._is_allowed_url("file:///C:/x.zip")


def test_safe_extract_rejects_path_traversal(tmp_path):
    archive_path = tmp_path / "evil.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("../outside.txt", "bad")
    with pytest.raises(RuntimeError):
        TelaInstaller._safe_extract(archive_path, tmp_path / "extract")
    assert not (tmp_path / "outside.txt").exists()


def test_safe_extract_rejects_symlink_entry(tmp_path):
    archive_path = tmp_path / "link.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        info = zipfile.ZipInfo("bin/link")
        info.external_attr = (0o120777 << 16)
        archive.writestr(info, "target")
    with pytest.raises(RuntimeError):
        TelaInstaller._safe_extract(archive_path, tmp_path / "extract")


def test_safe_extract_and_find_root(tmp_path):
    archive_path = tmp_path / "ok.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("tela/bin/tela.exe", "exe")
        archive.writestr("tela/assets/a.txt", "asset")
    extract_dir = tmp_path / "extract"
    TelaInstaller._safe_extract(archive_path, extract_dir)
    root = TelaInstaller._find_extract_root(extract_dir)
    assert (root / "bin" / "tela.exe").is_file()


def test_swap_install_dir_replaces_existing(tmp_path, monkeypatch):
    installer = TelaInstaller()
    monkeypatch.setattr(installer, "_find_running_tela", lambda _dir: [])
    new_root = tmp_path / "new"
    (new_root / "bin").mkdir(parents=True)
    (new_root / "bin" / "tela.exe").write_text("new", encoding="utf-8")
    install_dir = tmp_path / "installed"
    (install_dir / "bin").mkdir(parents=True)
    (install_dir / "bin" / "tela.exe").write_text("old", encoding="utf-8")
    (install_dir / "keep.txt").write_text("stale", encoding="utf-8")
    installer._swap_install_dir(new_root, install_dir)
    assert (install_dir / "bin" / "tela.exe").read_text(encoding="utf-8") == "new"
    assert not (install_dir / "keep.txt").exists()
    assert not new_root.exists()


def test_swap_install_dir_refuses_when_running(tmp_path, monkeypatch):
    installer = TelaInstaller()
    monkeypatch.setattr(installer, "_find_running_tela", lambda _dir: [1234])
    new_root = tmp_path / "new"
    (new_root / "bin").mkdir(parents=True)
    install_dir = tmp_path / "installed"
    install_dir.mkdir()
    with pytest.raises(RuntimeError):
        installer._swap_install_dir(new_root, install_dir)
    assert install_dir.exists()


def test_download_delegates_to_download_domain(tmp_path, monkeypatch):
    """tela 的下载必须走 core/download 领域，而不是自己再实现一遍传输。

    这是「整合到一个代码领域」的验收点：业务只表达差异（单源、官方域白名单、
    要 SHA256），分片与续传由领域层负责。
    """
    captured = {}

    def fake_download(request):
        captured["request"] = request
        Path(request.destination).write_bytes(b"payload")
        return None

    monkeypatch.setattr(tela_installer, "download_file", fake_download)
    installer = TelaInstaller()
    target = tmp_path / "tela.zip"

    installer._download("https://github.com/sfumato-ai/tela/releases/download/v1/tela.zip", target, "abc")

    request = captured["request"]
    assert len(request.sources) == 1
    assert request.sources[0].url.startswith("https://github.com/")
    assert request.expected_digest == "abc"
    assert "github.com" in request.allowed_hosts
    assert request.connections > 1, "tela 安装包应当允许分片"
    assert target.read_bytes() == b"payload"


def test_download_passes_cancel_and_progress(tmp_path, monkeypatch):
    """取消与进度必须接到领域层，否则界面会失去响应。"""
    captured = {}

    def fake_download(request):
        captured["should_cancel"] = request.should_cancel
        captured["on_progress"] = request.on_progress
        Path(request.destination).write_bytes(b"x")
        return None

    monkeypatch.setattr(tela_installer, "download_file", fake_download)
    installer = TelaInstaller()

    installer._download("https://github.com/x/tela.zip", tmp_path / "tela.zip")

    assert captured["should_cancel"] is not None
    assert callable(captured["on_progress"])
    assert captured["should_cancel"]() is False
    installer._cancel_event.set()
    assert captured["should_cancel"]() is True


def test_download_delegates_to_download_domain(tmp_path, monkeypatch):
    """tela 的下载必须走 core/download 领域，而不是自己再实现一遍传输。

    这是「整合到一个代码领域」的验收点：业务只表达差异（单源、官方域白名单、
    要 SHA256），分片与续传由领域层负责。
    """
    captured = {}

    def fake_download(request):
        captured["request"] = request
        Path(request.destination).write_bytes(b"payload")
        return None

    monkeypatch.setattr(tela_installer, "download_file", fake_download)
    installer = TelaInstaller()
    target = tmp_path / "tela.zip"

    installer._download("https://github.com/sfumato-ai/tela/releases/download/v1/tela.zip", target, "abc")

    request = captured["request"]
    assert len(request.sources) == 1
    assert request.sources[0].url.startswith("https://github.com/")
    assert request.expected_digest == "abc"
    assert "github.com" in request.allowed_hosts
    assert request.connections > 1, "tela 安装包应当允许分片"
    assert target.read_bytes() == b"payload"


def test_download_passes_cancel_and_progress(tmp_path, monkeypatch):
    """取消与进度必须接到领域层，否则界面会失去响应。"""
    captured = {}

    def fake_download(request):
        captured["should_cancel"] = request.should_cancel
        captured["on_progress"] = request.on_progress
        Path(request.destination).write_bytes(b"x")
        return None

    monkeypatch.setattr(tela_installer, "download_file", fake_download)
    installer = TelaInstaller()

    installer._download("https://github.com/x/tela.zip", tmp_path / "tela.zip")

    assert captured["should_cancel"] is not None
    assert callable(captured["on_progress"])
    assert captured["should_cancel"]() is False
    installer._cancel_event.set()
    assert captured["should_cancel"]() is True
