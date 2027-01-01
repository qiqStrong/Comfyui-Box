"""
Tela 配置管理器。

配置文件为 ``<config_dir>/tela_config.json``，与 settings.json / modules.json 同级。
所有字段都对应 tela 官方 CLI/环境变量语义，保存前按白名单收敛，避免把任意值透传给子进程。
"""

import re
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from backend.src.core.ai import secret_store
from backend.src.utils.logger import app_logger as logger
from backend.src.utils.security_utils import sanitize_for_log
from ..config.config_migrator import ConfigMigrator
from .presets import PRESET_KEYS

MAX_STR_LEN = 1024

_CHOICES = {
    "cuda_variant": {"auto", "cu134", "cu128"},
    "preview": {"auto", "on", "off", "linear", "vae"},
    "spark": {"on", "off"},
    "spectral": {"off", "on", "speed"},
    "step_cache": {"off", "liteca"},
    "quant_dit": {"int8", "w4a8", "nvfp4", "nvfp4a8", "bf16"},
    "quant_text": {"int8", "w4a8", "nvfp4a8"},
    "quant_attn": {"auto", "fp8", "int8", "fp4"},
    "sampler": {"euler", "lcm"},
    "video_codec": {"libx264", "h264_nvenc", "auto"},
    "video_preset": {"p1", "p2", "p3", "p4", "p5", "p6", "p7", "ultrafast", "superfast",
                     "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow"},
    "pix_fmt": {"yuv420p", "yuv444p"},
    "log_format": {"text", "json"},
    "preload_codecs": {"auto", "on", "off"},
}

_INT_RANGES = {
    "device": (0, 15),
    "gpu_limit": (10, 100),
    "steps": (1, 200),
    "crf": (0, 51),
    "port": (1, 65535),
    "idle_unload_seconds": (0, 31536000),
    "max_queue": (1, 1024),
    "max_body_mb": (1, 8192),
    "job_ttl_s": (0, 31536000),
}

_BOOL_KEYS = {"offline", "strict_fastpath", "allow_local_paths", "start_free", "overwrite", "auto_check_update"}
_PATH_KEYS = {"install_dir", "tela_exe", "ffmpeg_path", "ffprobe_path", "work_dir",
              "output_dir", "cache_dir", "spill_dir", "view_dir"}
_STR_KEYS = {"output_name_template", "listen"}
_BUDGET_RE = re.compile(r"^\d+(?:\.\d+)?gb$")


def _clamp_int(key: str, value, default: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    low, high = _INT_RANGES[key]
    return max(low, min(high, parsed))


def _clean_budget(value, default: str = "auto") -> str:
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("", "auto"):
            return "auto"
        if _BUDGET_RE.match(text):
            return text if float(text[:-2]) <= 4096 else default
    return default


def _clean_str(value, default: str = "", max_len: int = MAX_STR_LEN) -> str:
    if not isinstance(value, str):
        return default
    text = value.replace("\r", "").replace("\n", "").strip()
    return text[:max_len]


class TelaConfigManager(ConfigMigrator):
    """Tela 配置读写与字段收敛。"""

    CURRENT_VERSION = "1.0.0"
    CONFIG_FILENAME = "tela_config.json"

    def __init__(self, config_dir: Optional[str] = None):
        if config_dir is None:
            from backend.src.utils.paths import get_config_dir
            config_dir = get_config_dir()
        super().__init__(Path(config_dir))

    def get_default_config(self) -> Dict:
        """默认配置：全部采用 tela 官方默认值，Box 只补充结构化分组。"""
        return {
            "version": self.CURRENT_VERSION,
            "install": {
                "install_dir": "",
                "tela_exe": "",
                "cuda_variant": "auto",
                "auto_check_update": True,
            },
            "engine": {
                "device": 0,
                "vram_budget": "auto",
                "ram_budget": "auto",
                "gpu_limit": 100,
                "preview": "auto",
                "spark": "on",
                "spectral": "off",
                "step_cache": "off",
                "quant_dit": "int8",
                "quant_text": "int8",
                "quant_attn": "auto",
                "sampler": "euler",
                "steps": 12,
                "video_codec": "libx264",
                "video_preset": "medium",
                "crf": 16,
                "pix_fmt": "yuv420p",
                "offline": False,
                "strict_fastpath": False,
                "ffmpeg_path": "",
                "ffprobe_path": "",
            },
            "serve": {
                "port": 8765,
                "listen": "127.0.0.1",
                "api_key_encrypted": "",
                "allow_local_paths": True,
                "start_free": False,
                "idle_unload_seconds": 0,
                "max_queue": 64,
                "max_body_mb": 256,
                "job_ttl_s": 3600,
                "log_format": "text",
                "preload_codecs": "auto",
                "work_dir": "",
            },
            "output": {
                "output_dir": "",
                "output_name_template": "",
                "overwrite": False,
                "cache_dir": "",
                "spill_dir": "",
            },
            "models": {
                "roots": [],
                "view_dir": "",
                "last_view": {},
            },
            "presets": {
                "custom": [],
            },
            "update": {
                "last_checked_at": "",
                "latest_version": "",
                "last_result": {},
            },
        }

    def get_config_for_frontend(self) -> Dict:
        """返回脱敏配置：API Key 只给掩码与是否已设置。"""
        config = self.load_config()
        serve = config.setdefault("serve", {})
        encrypted = serve.pop("api_key_encrypted", "")
        serve["has_api_key"] = bool(encrypted)
        serve["api_key_masked"] = self._mask_api_key(encrypted) if encrypted else ""
        serve.pop("api_key", None)
        return config

    @staticmethod
    def _mask_api_key(encrypted: str) -> str:
        try:
            plain, _ = secret_store.decrypt_secret(encrypted)
            return secret_store.mask_api_key(plain)
        except Exception:
            return "********"

    def apply_updates(self, updates: Dict) -> Dict:
        """合并前端提交的配置，处理 API Key 加解密，再校验落盘。"""
        if not isinstance(updates, dict):
            return {"success": False, "message": "配置格式无效"}
        config = self.load_config()
        serve_updates = updates.get("serve") if isinstance(updates.get("serve"), dict) else {}
        self._apply_api_key(config, serve_updates)
        cleaned = self._sanitize_sections(updates)
        for section, values in cleaned.items():
            if isinstance(values, dict) and isinstance(config.get(section), dict):
                config[section].update(values)
            else:
                config[section] = values
        self._normalize(config)
        saved = self.save_config(config)
        logger.info(f"[TelaConfig] 保存配置: success={saved}, updates={sanitize_for_log(cleaned)}")
        return {"success": saved, "config": self.get_config_for_frontend(),
                "message": "" if saved else "保存配置失败"}

    def reset_to_default(self) -> Dict:
        """重置为默认配置（保留已安装的 API Key 之外的所有项清空）。"""
        config = self.get_default_config()
        saved = self.save_config(config)
        return {"success": saved, "config": self.get_config_for_frontend(),
                "message": "" if saved else "重置配置失败"}

    def set_update_result(self, result: Dict) -> None:
        """缓存最近一次更新检查结果，供概览页离线展示。"""
        config = self.load_config()
        update = config.setdefault("update", {})
        update["last_checked_at"] = result.get("checked_at", "")
        update["latest_version"] = result.get("latest_version", "")
        update["last_result"] = result
        self.save_config(config)

    def get_custom_presets(self) -> List[Dict]:
        """读取用户自定义的引擎预设。"""
        presets = self.load_config().get("presets", {}).get("custom", [])
        return [item for item in presets if isinstance(item, dict) and item.get("id")]

    def save_engine_preset(self, name: str, description: str, values: Dict) -> Dict:
        """另存为自定义预设；同名则更新已有项。"""
        preset_name = _clean_str(name, "", 60)
        if not preset_name:
            return {"success": False, "message": "预设名称不能为空"}
        if not isinstance(values, dict):
            return {"success": False, "message": "预设参数格式无效"}
        engine_values = self._filter_preset_values(values)
        if not engine_values:
            return {"success": False, "message": "没有可保存的引擎参数"}
        config = self.load_config()
        custom = config.setdefault("presets", {}).setdefault("custom", [])
        existing = next((item for item in custom
                         if str(item.get("name", "")).strip().lower() == preset_name.lower()), None)
        if existing:
            existing.update({"name": preset_name, "description": _clean_str(description, "", 300),
                             "values": engine_values})
            preset = existing
        else:
            preset = {"id": f"custom_{uuid.uuid4().hex[:8]}", "name": preset_name,
                      "description": _clean_str(description, "", 300), "values": engine_values}
            custom.append(preset)
        saved = self.save_config(config)
        return {"success": saved, "preset": preset, "presets": custom,
                "message": "" if saved else "保存预设失败"}

    def delete_engine_preset(self, preset_id: str) -> Dict:
        """删除自定义预设（内置预设不可删除）。"""
        config = self.load_config()
        custom = config.setdefault("presets", {}).setdefault("custom", [])
        remaining = [item for item in custom if item.get("id") != preset_id]
        if len(remaining) == len(custom):
            return {"success": False, "message": "未找到该预设"}
        config["presets"]["custom"] = remaining
        saved = self.save_config(config)
        return {"success": saved, "presets": remaining,
                "message": "" if saved else "删除预设失败"}

    def _filter_preset_values(self, values: Dict) -> Dict:
        sanitized = self._sanitize_section("engine", values)
        return {key: sanitized[key] for key in PRESET_KEYS if key in sanitized}

    def _apply_api_key(self, config: Dict, serve_updates: Dict) -> None:
        serve = config.setdefault("serve", {})
        if serve_updates.get("clear_api_key"):
            serve["api_key_encrypted"] = ""
            return
        raw_key = serve_updates.get("api_key")
        if not isinstance(raw_key, str) or not raw_key.strip():
            return
        candidate = raw_key.strip()
        existing = serve.get("api_key_encrypted", "")
        if (existing and candidate == self._mask_api_key(existing)) or set(candidate) <= {"*", "•"}:
            return
        try:
            serve["api_key_encrypted"] = secret_store.encrypt_secret(candidate)
        except Exception as error:
            logger.warning(f"[TelaConfig] API Key 加密失败: {error}")

    def _sanitize_sections(self, updates: Dict) -> Dict:
        cleaned: Dict = {}
        for section in ("install", "engine", "serve", "output"):
            values = updates.get(section)
            if isinstance(values, dict):
                cleaned[section] = self._sanitize_section(section, values)
        return cleaned

    def _sanitize_section(self, section: str, values: Dict) -> Dict:
        result: Dict = {}
        defaults = self.get_default_config().get(section, {})
        for key, value in values.items():
            if key not in defaults or key in ("api_key", "clear_api_key", "has_api_key", "api_key_masked"):
                continue
            if key in ("vram_budget", "ram_budget"):
                result[key] = _clean_budget(value, defaults[key])
            elif key in _CHOICES:
                result[key] = value if value in _CHOICES[key] else defaults[key]
            elif key in _INT_RANGES:
                result[key] = _clamp_int(key, value, defaults[key])
            elif key in _BOOL_KEYS:
                result[key] = bool(value)
            elif key in _PATH_KEYS:
                result[key] = _clean_str(value, defaults[key])
            elif key in _STR_KEYS:
                result[key] = _clean_str(value, defaults[key], 256)
            else:
                result[key] = defaults[key]
        return result

    def _normalize(self, config: Dict) -> None:
        """收敛跨字段约束：监听地址只允许回环或显式 IP；端口与预算保持一致。"""
        serve = config.setdefault("serve", {})
        listen = _clean_str(serve.get("listen", "127.0.0.1"), "127.0.0.1", 128) or "127.0.0.1"
        if not all(ch.isalnum() or ch in ".:-_[]" for ch in listen):
            listen = "127.0.0.1"
        serve["listen"] = listen
        models = config.setdefault("models", {})
        roots = models.get("roots")
        if not isinstance(roots, list):
            roots = []
        models["roots"] = [root for root in roots if isinstance(root, dict) and root.get("path")]
        if not isinstance(models.get("last_view"), dict):
            models["last_view"] = {}
