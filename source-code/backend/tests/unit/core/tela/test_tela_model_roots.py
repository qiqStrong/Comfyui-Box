"""TelaModelRootManager 单元测试：多目录管理、合并视图与冲突处理。"""

from pathlib import Path

from backend.src.core.tela.config_manager import TelaConfigManager
from backend.src.core.tela.model_roots import TelaModelRootManager


def _make_models(root: Path, files: dict) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for relative, content in files.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return root


def _manager(tmp_path) -> TelaModelRootManager:
    return TelaModelRootManager(TelaConfigManager(str(tmp_path / "config")))


def test_add_root_assigns_primary_and_rejects_duplicate(tmp_path):
    manager = _manager(tmp_path)
    first = _make_models(tmp_path / "models-a", {"diffusion_models/a.safetensors": "a"})
    second = _make_models(tmp_path / "models-b", {"loras/b.safetensors": "b"})
    assert manager.add_root(str(first))["success"] is True
    assert manager.add_root(str(second))["success"] is True
    assert manager.add_root(str(second))["success"] is False
    roots = manager.get_roots()
    assert len(roots) == 2
    assert roots[0]["is_primary"] is True
    assert roots[1]["writable"] is False
    assert roots[0]["total_files"] == 1


def test_refresh_view_merges_roots_and_primary_wins_conflict(tmp_path):
    manager = _manager(tmp_path)
    first = _make_models(tmp_path / "models-a", {
        "diffusion_models/shared.safetensors": "from-a",
        "diffusion_models/only-a.safetensors": "a",
        "loras/lora-a.safetensors": "la",
    })
    second = _make_models(tmp_path / "models-b", {
        "diffusion_models/shared.safetensors": "from-b",
        "diffusion_models/only-b.safetensors": "b",
        "vae/vae-b.safetensors": "vb",
    })
    manager.add_root(str(first))
    manager.add_root(str(second))
    summary = manager.refresh_view()
    assert summary["success"] is True
    view = Path(summary["view_dir"])
    assert (view / "diffusion_models" / "only-a.safetensors").is_file()
    assert (view / "diffusion_models" / "only-b.safetensors").is_file()
    assert (view / "loras" / "lora-a.safetensors").is_file()
    assert (view / "vae" / "vae-b.safetensors").is_file()
    assert (view / "diffusion_models" / "shared.safetensors").read_text(encoding="utf-8") == "from-a"
    assert len(summary["conflicts"]) == 1
    assert summary["conflicts"][0]["name"] == "shared.safetensors"
    assert summary["conflicts"][0]["kept"] == "models-a"
    status = manager.get_view_status()
    assert status["built"] is True
    assert status["stale"] is False
    assert manager.effective_model_env_dir() == str(view)


def test_view_becomes_stale_after_root_list_changes(tmp_path):
    manager = _manager(tmp_path)
    first = _make_models(tmp_path / "models-a", {"diffusion_models/a.safetensors": "a"})
    second = _make_models(tmp_path / "models-b", {"loras/b.safetensors": "b"})
    manager.add_root(str(first))
    manager.refresh_view()
    assert manager.get_view_status()["stale"] is False
    manager.add_root(str(second))
    assert manager.get_view_status()["stale"] is True
    assert manager.effective_model_env_dir() == str(first.resolve())


def test_update_writable_and_remove_reassigns_primary(tmp_path):
    manager = _manager(tmp_path)
    first = _make_models(tmp_path / "models-a", {"diffusion_models/a.safetensors": "a"})
    second = _make_models(tmp_path / "models-b", {"loras/b.safetensors": "b"})
    manager.add_root(str(first))
    manager.add_root(str(second))
    roots = manager.get_roots()
    manager.update_root(roots[1]["id"], {"writable": True})
    roots = manager.get_roots()
    assert roots[1]["is_primary"] is True
    assert roots[0]["writable"] is False
    manager.remove_root(roots[1]["id"])
    roots = manager.get_roots()
    assert len(roots) == 1
    assert roots[0]["is_primary"] is True


def test_discover_candidates_from_environments(tmp_path):
    manager = _manager(tmp_path)
    env_a = tmp_path / "env-a"
    _make_models(env_a / "models", {"diffusion_models/a.safetensors": "a"})
    env_b = tmp_path / "env-b"
    _make_models(env_b / "models", {"vae/v.safetensors": "v"})
    candidates = manager.discover_candidates([
        {"name": "Env A", "path": str(env_a)},
        {"name": "Env B", "path": str(env_b)},
        {"name": "No Models", "path": str(tmp_path / "missing")},
    ])
    assert [item["label"] for item in candidates] == ["Env A", "Env B"]
    assert candidates[0]["already_added"] is False
    manager.add_root(candidates[0]["path"])
    candidates = manager.discover_candidates([{"name": "Env A", "path": str(env_a)}])
    assert candidates[0]["already_added"] is True
