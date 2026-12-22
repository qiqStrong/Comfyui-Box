"""救援恢复：ZIP 成员路径安全与原子替换测试。"""

import zipfile
from pathlib import Path

import pytest

from backend.src.bridge.controllers.rescue_controller import (
    RescueController,
    _safe_zip_member_path,
    _stage_zip_prefix,
)


def _make_controller(tmp_path: Path):
    python_exe = tmp_path / "python_embeded" / "python.exe"
    python_exe.parent.mkdir(parents=True, exist_ok=True)
    python_exe.write_text("", encoding="utf-8")
    controller = RescueController(environment_manager=None)
    controller._get_current_env = lambda: {
        "pythonPath": str(tmp_path / "python_embeded" / "python.exe"),
        "comfyuiPath": str(tmp_path / "ComfyUI"),
    }
    return controller


def _write_zip(path: Path, entries):
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)


@pytest.mark.parametrize(
    "relative",
    [
        "../escape.txt",
        "a/../../escape.txt",
        "/abs.txt",
        "C:/windows/win.ini",
        "a\\\\b.txt",
        "a//b.txt",
        "",
    ],
)
def test_safe_zip_member_rejects_escape(tmp_path, relative):
    assert _safe_zip_member_path(tmp_path, relative) is None


def test_stage_zip_prefix_rejects_malicious_member_and_cleans_stage(tmp_path):
    zf_path = tmp_path / "bad.zip"
    _write_zip(zf_path, {"deps/../../escape.txt": "x", "deps/ok.txt": "y"})
    dest = tmp_path / "python_embeded"
    with zipfile.ZipFile(zf_path, "r") as zf:
        with pytest.raises(ValueError):
            _stage_zip_prefix(zf, "deps/", dest)
    assert not list(tmp_path.glob(".*.restore-*"))


def test_direct_restore_success_replaces_dirs_atomically(tmp_path):
    deps_dir = tmp_path / "python_embeded"
    plugins_dir = tmp_path / "ComfyUI" / "custom_nodes"
    deps_dir.mkdir(parents=True)
    (deps_dir / "old.txt").write_text("old", encoding="utf-8")
    (plugins_dir / "old_plugin").mkdir(parents=True)
    (plugins_dir / "old_plugin" / "a.py").write_text("old", encoding="utf-8")

    snapshot = tmp_path / "snap.zip"
    _write_zip(snapshot, {
        "deps/site/new.txt": "new-dep",
        "plugins/demo/init.py": "print(1)",
        "snapshot_index.json": "{}",
    })
    result = _make_controller(tmp_path).rescue_direct_restore(str(snapshot), "all")

    assert result["success"] is True
    assert (deps_dir / "site" / "new.txt").read_text(encoding="utf-8") == "new-dep"
    assert not (deps_dir / "old.txt").exists()
    assert (plugins_dir / "demo" / "init.py").read_text(encoding="utf-8") == "print(1)"
    assert not (plugins_dir / "old_plugin").exists()
    assert not list(tmp_path.glob(".*.restore-*"))


def test_direct_restore_malicious_zip_keeps_old_env_untouched(tmp_path):
    deps_dir = tmp_path / "python_embeded"
    deps_dir.mkdir(parents=True)
    marker = deps_dir / "marker.txt"
    marker.write_text("old", encoding="utf-8")

    snapshot = tmp_path / "bad.zip"
    _write_zip(snapshot, {
        "deps/ok.txt": "x",
        "deps/../../escape.txt": "bad",
        "deps/../../../escape2.txt": "bad",
    })
    result = _make_controller(tmp_path).rescue_direct_restore(str(snapshot), "deps_only")

    assert result["success"] is False
    assert "非法" in result["error_message"] or "非法" in str(result)
    assert marker.exists() and marker.read_text(encoding="utf-8") == "old"
    assert not (deps_dir / "ok.txt").exists()
    assert not (tmp_path / "escape.txt").exists()
    assert not (tmp_path.parent / "escape2.txt").exists()
    assert not list(tmp_path.glob(".*.restore-*"))


def test_direct_restore_stage_failure_in_second_dir_does_not_replace_first(tmp_path):
    deps_dir = tmp_path / "python_embeded"
    deps_dir.mkdir(parents=True)
    marker = deps_dir / "marker.txt"
    marker.write_text("old", encoding="utf-8")

    snapshot = tmp_path / "partial_bad.zip"
    _write_zip(snapshot, {
        "deps/new.txt": "new",
        "plugins/../../evil.py": "bad",
    })
    result = _make_controller(tmp_path).rescue_direct_restore(str(snapshot), "all")

    assert result["success"] is False
    assert marker.exists()
    assert not (deps_dir / "new.txt").exists()
    assert not list(tmp_path.glob(".*.restore-*"))
