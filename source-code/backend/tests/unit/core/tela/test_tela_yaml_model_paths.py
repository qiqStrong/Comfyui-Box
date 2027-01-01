"""extra_model_paths.yaml 映射解析与合并视图单元测试。"""

from pathlib import Path

from backend.src.core.tela.config_manager import TelaConfigManager
from backend.src.core.tela.model_roots import TelaModelRootManager
from backend.src.core.tela.yaml_model_paths import load_environment_yaml_paths, parse_extra_model_paths


def _make_dir(path: Path, content: str = "") -> Path:
    path.mkdir(parents=True, exist_ok=True)
    if content:
        (path / "sample.safetensors").write_text(content, encoding="utf-8")
    return path


def _manager(tmp_path) -> TelaModelRootManager:
    return TelaModelRootManager(TelaConfigManager(str(tmp_path / "config")))


def test_parse_extra_model_paths_supports_multiline_and_ignores_non_tela_keys(tmp_path):
    extra = _make_dir(tmp_path / "extra")
    model_dir = _make_dir(extra / "For_Picture" / "Anima3" / "diffusion_models", "dit")
    lora_dir = _make_dir(extra / "For_Picture" / "Anima3" / "loras", "lora")
    yaml_path = tmp_path / "extra_model_paths.yaml"
    yaml_path.write_text(
        "QIQ-Picture:\n"
        "    base_path: extra/For_Picture/\n"
        "    diffusion_models: |\n"
        "        Anima3/diffusion_models/\n"
        "        Missing/diffusion_models/\n"
        "    loras: Anima3/loras/\n"
        "    checkpoints: Anima3/diffusion_models/\n"
        "    unet: Anima3/diffusion_models/\n",
        encoding="utf-8",
    )
    mappings = parse_extra_model_paths(yaml_path, "QiQ")
    assert len(mappings) == 2
    assert {(item["category"], Path(item["path"]).resolve()) for item in mappings} == {
        ("diffusion_models", model_dir.resolve()),
        ("loras", lora_dir.resolve()),
    }
    assert all(item["env"] == "QiQ" and item["section"] == "QIQ-Picture" for item in mappings)


def test_load_environment_yaml_paths_reads_custom_config_and_dedupes(tmp_path):
    env_root = tmp_path / "env"
    env_root.mkdir(parents=True, exist_ok=True)
    shared = _make_dir(tmp_path / "shared" / "vae", "vae")
    custom_yaml = env_root / "custom_paths.yaml"
    custom_yaml.write_text(
        "sec:\n"
        f"    base_path: {tmp_path}\n"
        "    vae: |\n"
        "        shared/vae/\n"
        "        {base_path}/shared/vae/\n"
        "    checkpoints: shared/vae/\n",
        encoding="utf-8",
    )
    envs = [
        {"name": "Env A", "path": str(env_root), "config": {"extra_model_paths_config": "custom_paths.yaml"}},
        {"name": "Env B", "path": str(env_root), "extra_model_paths_config": str(custom_yaml)},
    ]
    mappings = load_environment_yaml_paths(envs)
    assert len(mappings) == 1
    assert Path(mappings[0]["path"]).resolve() == shared.resolve()
    assert mappings[0]["env"] == "Env A"


def test_manager_merges_yaml_sources_into_scan_and_view(tmp_path):
    env = tmp_path / "env"
    primary_dir = _make_dir(env / "models")
    (primary_dir / "diffusion_models").mkdir(parents=True)
    (primary_dir / "diffusion_models" / "shared.safetensors").write_text("from-root", encoding="utf-8")
    extra = tmp_path / "extra"
    yaml_model_dir = _make_dir(extra / "For_Picture" / "Anima3" / "diffusion_models")
    (yaml_model_dir / "shared.safetensors").write_text("from-yaml", encoding="utf-8")
    (yaml_model_dir / "only-yaml.safetensors").write_text("yaml-only", encoding="utf-8")
    yaml_path = env / "extra_model_paths.yaml"
    yaml_path.write_text(
        "QIQ-Picture:\n"
        f"    base_path: {extra / 'For_Picture'}\n"
        "    diffusion_models: Anima3/diffusion_models/\n",
        encoding="utf-8",
    )

    manager = _manager(tmp_path)
    manager._environments_provider = lambda: [{"name": "QiQ", "path": str(env)}]
    manager.add_root(str(primary_dir))
    manager.add_root(str(extra))
    roots = manager.get_roots()
    assert roots[0]["yaml_mapped"] is False
    assert roots[1]["yaml_mapped"] is True
    assert roots[1]["total_files"] == 2
    assert roots[1]["categories"]["diffusion_models"]["count"] == 2

    summary = manager.refresh_view()
    assert summary["success"] is True
    view = Path(summary["view_dir"])
    assert (view / "diffusion_models" / "only-yaml.safetensors").read_text(encoding="utf-8") == "yaml-only"
    assert (view / "diffusion_models" / "shared.safetensors").read_text(encoding="utf-8") == "from-root"
    assert len(summary["conflicts"]) == 1
    assert summary["conflicts"][0]["kept"] == "models"
    assert summary["failed"] == []
    status = manager.get_view_status()
    assert status["stale"] is False
    assert len(status["yaml_sources"]) == 1
    assert status["yaml_sources"][0]["dirs"] == 1


def test_view_stales_when_yaml_mapping_changes(tmp_path):
    env = tmp_path / "env"
    primary_dir = _make_dir(env / "models", "a")
    extra = tmp_path / "extra"
    yaml_model_dir = _make_dir(extra / "For_Picture" / "Anima3" / "diffusion_models", "y")
    yaml_path = env / "extra_model_paths.yaml"
    yaml_text = (
        "QIQ-Picture:\n"
        f"    base_path: {extra / 'For_Picture'}\n"
        "    diffusion_models: Anima3/diffusion_models/\n"
    )
    yaml_path.write_text(yaml_text, encoding="utf-8")

    manager = _manager(tmp_path)
    manager._environments_provider = lambda: [{"name": "QiQ", "path": str(env)}]
    manager.add_root(str(primary_dir))
    manager.add_root(str(extra))
    manager.refresh_view()
    assert manager.get_view_status()["stale"] is False

    _make_dir(extra / "For_Picture" / "Krea2" / "diffusion_models", "k")
    yaml_path.write_text(
        yaml_text + "        Krea2/diffusion_models/\n",
        encoding="utf-8",
    )
    assert manager.get_view_status()["stale"] is True


def test_discover_candidates_includes_yaml_base_paths(tmp_path):
    env = tmp_path / "env"
    _make_dir(env / "models", "a")
    extra = tmp_path / "extra"
    _make_dir(extra / "For_Picture" / "Anima3" / "diffusion_models", "y")
    (env / "extra_model_paths.yaml").write_text(
        "QIQ-Picture:\n"
        f"    base_path: {extra / 'For_Picture'}\n"
        "    diffusion_models: Anima3/diffusion_models/\n",
        encoding="utf-8",
    )
    candidates = _manager(tmp_path).discover_candidates([{"name": "QiQ", "path": str(env)}])
    assert len(candidates) == 2
    assert candidates[0]["source"] == "models"
    assert candidates[1]["source"] == "yaml"
    assert Path(candidates[1]["path"]).resolve() == (extra / "For_Picture").resolve()
    assert candidates[1]["total_files"] == 1
