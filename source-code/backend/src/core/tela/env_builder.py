"""
把 Box 的 Tela 配置翻译成 tela 的环境变量与 serve 启动参数。

用途：
1. 配置页展示「将传给 tela 的环境变量 / 启动参数」预览，让用户看到改动的真实效果；
2. 后续 serve_manager 启动 tela serve 时直接复用，保证预览与实际一致。
"""

from typing import Dict, List, Optional

MASKED_SECRET = "********"


def _value_or_empty(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _format_quant_args(engine: Dict) -> List[str]:
    args: List[str] = []
    quant_map = (("quant_dit", "dit"), ("quant_text", "text"), ("quant_attn", "attn"))
    for key, part in quant_map:
        value = _value_or_empty(engine.get(key))
        if value and value != "auto":
            args.extend(["--quant", f"{part}={value}"])
    return args


def _format_engine_args(engine: Dict) -> List[str]:
    args: List[str] = []
    device = engine.get("device", 0)
    if isinstance(device, int) and device > 0:
        args.extend(["--device", str(device)])
    args.extend(_format_quant_args(engine))
    for key, flag in (("vram_budget", "--vram-budget"), ("ram_budget", "--ram-budget")):
        value = _value_or_empty(engine.get(key))
        if value and value != "auto":
            args.extend([flag, value])
    preview = _value_or_empty(engine.get("preview"))
    if preview and preview != "auto":
        args.extend(["--preview", preview])
    spark = _value_or_empty(engine.get("spark"))
    if spark in ("on", "off"):
        args.extend(["--spark", spark])
    spectral = _value_or_empty(engine.get("spectral"))
    if spectral in ("on", "speed"):
        args.extend(["--spectral", spectral])
    step_cache = _value_or_empty(engine.get("step_cache"))
    if step_cache and step_cache != "off":
        args.extend(["--step-cache", step_cache])
    sampler = _value_or_empty(engine.get("sampler"))
    if sampler:
        args.extend(["--sampler", sampler])
    steps = engine.get("steps")
    if isinstance(steps, int) and steps > 0:
        args.extend(["--steps", str(steps)])
    for key, flag in (("video_codec", "--video-codec"), ("video_preset", "--video-preset"),
                      ("pix_fmt", "--pix-fmt")):
        value = _value_or_empty(engine.get(key))
        if value and value != "auto":
            args.extend([flag, value])
    if engine.get("crf") is not None:
        args.extend(["--crf", str(engine.get("crf"))])
    if engine.get("strict_fastpath"):
        args.append("--strict-fastpath")
    if engine.get("offline"):
        args.append("--offline")
    return args


def _format_serve_args(serve: Dict) -> List[str]:
    args: List[str] = []
    port = serve.get("port", 8765)
    listen = _value_or_empty(serve.get("listen")) or "127.0.0.1"
    if listen == "127.0.0.1":
        args.extend(["--port", str(port)])
    else:
        args.extend(["--listen", f"{listen}:{port}"])
    if serve.get("start_free"):
        args.append("--start-free")
    idle = serve.get("idle_unload_seconds", 0)
    if isinstance(idle, int) and idle > 0:
        args.extend(["--idle-unload-seconds", str(idle)])
    for key, flag in (("max_queue", "--max-queue"), ("max_body_mb", "--max-body-mb"),
                      ("job_ttl_s", "--job-ttl-s")):
        value = serve.get(key)
        if value is not None:
            args.extend([flag, str(value)])
    log_format = _value_or_empty(serve.get("log_format"))
    if log_format and log_format != "text":
        args.extend(["--log-format", log_format])
    if serve.get("allow_local_paths"):
        args.append("--allow-local-paths")
    preload = _value_or_empty(serve.get("preload_codecs"))
    if preload and preload != "auto":
        args.extend(["--preload-codecs", preload])
    work_dir = _value_or_empty(serve.get("work_dir"))
    if work_dir:
        args.extend(["--work-dir", work_dir])
    return args


def build_serve_args(config: Dict) -> List[str]:
    """生成 tela serve 的完整参数列表（不含 tela.exe 本身）。"""
    engine = config.get("engine", {})
    serve = config.get("serve", {})
    return ["serve", *_format_engine_args(engine), *_format_serve_args(serve)]


def build_env(config: Dict, model_env_dir: str = "", api_key: Optional[str] = None) -> Dict:
    """生成传给 tela 的环境变量（不包含继承的系统环境）。"""
    engine = config.get("engine", {})
    serve = config.get("serve", {})
    output = config.get("output", {})
    env: Dict[str, str] = {}

    if model_env_dir:
        env["TELA_MODELS"] = model_env_dir
        env["COMFYUI_MODELS"] = "off"
    if _value_or_empty(output.get("output_dir")):
        env["TELA_OUTPUT_DIR"] = _value_or_empty(output.get("output_dir"))
    if _value_or_empty(output.get("output_name_template")):
        env["TELA_OUTPUT_NAME"] = _value_or_empty(output.get("output_name_template"))
    if output.get("overwrite"):
        env["TELA_OVERWRITE"] = "1"
    if _value_or_empty(output.get("cache_dir")):
        env["TELA_CACHE"] = _value_or_empty(output.get("cache_dir"))
    if _value_or_empty(output.get("spill_dir")):
        env["TELA_SPILL_DIR"] = _value_or_empty(output.get("spill_dir"))
    if engine.get("offline"):
        env["TELA_OFFLINE"] = "1"
    if engine.get("strict_fastpath"):
        env["TELA_STRICT_FASTPATH"] = "on"
    if _value_or_empty(engine.get("ffmpeg_path")):
        env["TELA_FFMPEG"] = _value_or_empty(engine.get("ffmpeg_path"))
    if _value_or_empty(engine.get("ffprobe_path")):
        env["TELA_FFPROBE"] = _value_or_empty(engine.get("ffprobe_path"))
    if _value_or_empty(serve.get("preload_codecs")) not in ("", "auto"):
        env["TELA_PRELOAD_CODECS"] = _value_or_empty(serve.get("preload_codecs"))
    if api_key:
        env["TELA_API_KEY"] = api_key
    return env


def build_launch_preview(config: Dict, model_env_dir: str = "", has_api_key: bool = False) -> Dict:
    """配置页预览：环境变量脱敏后与参数一起返回。"""
    env = build_env(config, model_env_dir=model_env_dir, api_key=None)
    if has_api_key:
        env["TELA_API_KEY"] = MASKED_SECRET
    args = build_serve_args(config)
    return {
        "env": env,
        "args": args,
        "command": "tela " + " ".join(args),
    }
