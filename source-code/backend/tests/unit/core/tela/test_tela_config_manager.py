"""TelaConfigManager 单元测试：默认值、字段收敛、API Key 加密与重置。"""

import pytest

from backend.src.core.ai import secret_store
from backend.src.core.tela.config_manager import TelaConfigManager


@pytest.fixture()
def config_manager(tmp_path):
    key_path = tmp_path / "secrets" / "ai_fernet.key"
    secret_store.set_key_path_for_testing(key_path)
    try:
        yield TelaConfigManager(str(tmp_path / "config"))
    finally:
        secret_store.set_key_path_for_testing(None)


def test_default_config_has_all_sections(config_manager):
    config = config_manager.get_config_for_frontend()
    for section in ("install", "engine", "serve", "output", "models", "update"):
        assert section in config
    assert config["install"]["cuda_variant"] == "auto"
    assert config["engine"]["quant_dit"] == "int8"
    assert config["serve"]["port"] == 8765
    assert config["serve"]["has_api_key"] is False
    assert "api_key_encrypted" not in config["serve"]


def test_updates_are_sanitized(config_manager):
    result = config_manager.apply_updates({
        "engine": {"quant_dit": "bogus", "steps": 9999, "device": -3, "offline": True},
        "serve": {"port": 70000, "listen": "bad host\r\n", "unknown_key": "x"},
    })
    assert result["success"] is True
    engine = result["config"]["engine"]
    assert engine["quant_dit"] == "int8"
    assert engine["steps"] == 200
    assert engine["device"] == 0
    assert engine["offline"] is True
    serve = result["config"]["serve"]
    assert serve["port"] == 65535
    assert serve["listen"] == "127.0.0.1"
    assert "unknown_key" not in serve


def test_api_key_is_encrypted_and_masked(config_manager):
    result = config_manager.apply_updates({"serve": {"api_key": "sk-tela-secret-123456"}})
    assert result["success"] is True
    serve = result["config"]["serve"]
    assert serve["has_api_key"] is True
    assert serve["api_key_masked"] != "sk-tela-secret-123456"
    assert serve["api_key_masked"].endswith("3456")
    assert "api_key" not in serve
    raw = config_manager.load_config()
    assert raw["serve"]["api_key_encrypted"].startswith("encrypted:")
    assert "sk-tela-secret-123456" not in raw["serve"]["api_key_encrypted"]


def test_masked_value_does_not_overwrite_key(config_manager):
    first = config_manager.apply_updates({"serve": {"api_key": "sk-tela-secret-123456"}})
    masked = first["config"]["serve"]["api_key_masked"]
    encrypted_before = config_manager.load_config()["serve"]["api_key_encrypted"]
    config_manager.apply_updates({"serve": {"api_key": masked}})
    assert config_manager.load_config()["serve"]["api_key_encrypted"] == encrypted_before


def test_clear_api_key(config_manager):
    config_manager.apply_updates({"serve": {"api_key": "sk-tela-secret-123456"}})
    result = config_manager.apply_updates({"serve": {"clear_api_key": True}})
    assert result["config"]["serve"]["has_api_key"] is False
    assert config_manager.load_config()["serve"]["api_key_encrypted"] == ""


def test_reset_restores_defaults(config_manager):
    config_manager.apply_updates({"engine": {"steps": 42}, "serve": {"port": 9000}})
    result = config_manager.reset_to_default()
    assert result["success"] is True
    assert result["config"]["engine"]["steps"] == 12
    assert result["config"]["serve"]["port"] == 8765


def test_budget_options_accept_hardware_sized_values(config_manager):
    result = config_manager.apply_updates({
        "engine": {"vram_budget": "80gb", "ram_budget": "48gb"},
        "serve": {"port": 8765},
    })
    assert result["success"] is True
    assert result["config"]["engine"]["vram_budget"] == "80gb"
    assert result["config"]["engine"]["ram_budget"] == "48gb"
    invalid = config_manager.apply_updates({"engine": {"vram_budget": "999999gb", "ram_budget": "lots"}})
    assert invalid["config"]["engine"]["vram_budget"] == "auto"
    assert invalid["config"]["engine"]["ram_budget"] == "auto"


def test_custom_engine_preset_save_update_and_delete(config_manager):
    values = {"quant_dit": "w4a8", "steps": 8, "ffmpeg_path": "C:/ffmpeg.exe", "device": 3}
    saved = config_manager.save_engine_preset(" 夜间 8GB ", "低显存测试", values)
    assert saved["success"] is True
    preset = saved["preset"]
    assert preset["name"] == "夜间 8GB"
    assert preset["values"]["quant_dit"] == "w4a8"
    assert preset["values"]["steps"] == 8
    assert "ffmpeg_path" not in preset["values"]
    assert "device" not in preset["values"]
    assert config_manager.get_custom_presets()[0]["id"] == preset["id"]

    updated = config_manager.save_engine_preset("夜间 8GB", "更新说明", {"quant_dit": "nvfp4", "steps": 10})
    assert updated["success"] is True
    assert len(config_manager.get_custom_presets()) == 1
    assert updated["preset"]["values"]["quant_dit"] == "nvfp4"
    assert updated["preset"]["description"] == "更新说明"

    deleted = config_manager.delete_engine_preset(preset["id"])
    assert deleted["success"] is True
    assert config_manager.get_custom_presets() == []
    assert config_manager.delete_engine_preset("missing")["success"] is False


def test_builtin_presets_recommend_by_architecture(config_manager):
    from backend.src.core.tela.presets import PRESET_KEYS, get_builtin_presets
    blackwell = get_builtin_presets({"compute_cap": "12.0"})
    assert next(item for item in blackwell if item["recommended"])["id"] == "high"
    ampere = get_builtin_presets({"compute_cap": "8.9"})
    assert next(item for item in ampere if item["recommended"])["id"] == "high"
    for preset in blackwell:
        assert set(preset["values"]) == set(PRESET_KEYS)
        applied = config_manager.apply_updates({"engine": preset["values"]})
        assert applied["success"] is True
        for key in PRESET_KEYS:
            assert applied["config"]["engine"][key] == preset["values"][key]
