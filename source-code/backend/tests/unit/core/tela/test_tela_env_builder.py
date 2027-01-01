"""env_builder 单元测试：环境变量与 serve 参数预览。"""

from backend.src.core.tela import env_builder
from backend.src.core.tela.config_manager import TelaConfigManager


def _config(tmp_path):
    return TelaConfigManager(str(tmp_path / "config")).load_config()


def test_serve_args_include_quant_and_runtime_flags(tmp_path):
    config = _config(tmp_path)
    config["engine"].update({
        "quant_dit": "w4a8", "quant_text": "int8", "quant_attn": "fp8",
        "vram_budget": "8gb", "spark": "on", "spectral": "speed",
        "step_cache": "liteca", "steps": 24, "offline": True,
    })
    config["serve"].update({"port": 9999, "start_free": True, "idle_unload_seconds": 60,
                            "log_format": "json", "allow_local_paths": True})
    args = env_builder.build_serve_args(config)
    assert args[0] == "serve"
    for flag in ("--quant", "dit=w4a8", "text=int8", "attn=fp8", "--vram-budget", "8gb",
                 "--spark", "on", "--spectral", "speed", "--step-cache", "liteca",
                 "--steps", "24", "--offline", "--port", "9999", "--start-free",
                 "--idle-unload-seconds", "60", "--log-format", "json", "--allow-local-paths"):
        assert flag in args


def test_serve_args_use_listen_for_non_loopback(tmp_path):
    config = _config(tmp_path)
    config["serve"]["listen"] = "0.0.0.0"
    args = env_builder.build_serve_args(config)
    assert "--listen" in args
    assert "0.0.0.0:8765" in args
    assert "--port" not in args


def test_build_env_sets_model_root_and_paths(tmp_path):
    config = _config(tmp_path)
    config["output"].update({"output_dir": "D:/out", "overwrite": True, "cache_dir": "D:/cache"})
    config["engine"]["ffmpeg_path"] = "C:/ffmpeg/bin/ffmpeg.exe"
    env = env_builder.build_env(config, model_env_dir="D:/models-view", api_key="sk-secret")
    assert env["TELA_MODELS"] == "D:/models-view"
    assert env["COMFYUI_MODELS"] == "off"
    assert env["TELA_OUTPUT_DIR"] == "D:/out"
    assert env["TELA_OVERWRITE"] == "1"
    assert env["TELA_CACHE"] == "D:/cache"
    assert env["TELA_FFMPEG"].endswith("ffmpeg.exe")
    assert env["TELA_API_KEY"] == "sk-secret"


def test_preview_masks_api_key(tmp_path):
    config = _config(tmp_path)
    preview = env_builder.build_launch_preview(config, model_env_dir="D:/view", has_api_key=True)
    assert preview["env"]["TELA_API_KEY"] == env_builder.MASKED_SECRET
    assert preview["command"].startswith("tela serve")
