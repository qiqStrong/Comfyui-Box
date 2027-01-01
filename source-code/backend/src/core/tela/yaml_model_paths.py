"""
解析 ComfyUI 的 extra_model_paths.yaml，提取 tela 认识的模型目录映射。

ComfyUI 允许用 base_path + 分类键（可多行）把模型分散到任意目录，例如：
    QIQ-Integration-Picture:
        base_path: F:/ComfyUI_Integration_Models/For_Picture/
        diffusion_models: |
            Anima3/diffusion_models/
            QwenImage/diffusion_models/
tela 原生不读这份 YAML，Box 据此把映射到的真实目录纳入扫描和合并视图。
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml

from ...utils.logger import app_logger as logger

# 只取 tela 实际使用的分类；ComfyUI 独有键（checkpoints/unet/clip/controlnet 等）不纳入
TELA_MODEL_CATEGORIES = [
    "diffusion_models",
    "text_encoders",
    "vae",
    "vae_approx",
    "upscale_models",
    "latent_upscale_models",
    "loras",
    "model_patches",
    "dials",
    "refmods",
    "plato_keys",
]
DEFAULT_YAML_NAME = "extra_model_paths.yaml"


def _is_absolute(raw: str) -> bool:
    """兼容 Windows 盘符与 POSIX 根路径。"""
    if not raw:
        return False
    return raw.startswith(("/", "\\")) or (len(raw) > 1 and raw[1] == ":")


def _split_values(value) -> List[str]:
    """拆多行字符串或列表为路径项。"""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        items: List[str] = []
        for entry in value:
            items.extend(_split_values(entry))
        return items
    return [line.strip() for line in str(value).splitlines() if line.strip()]


def _resolve_path(base_path: str, item: str) -> str:
    """解析单项路径：支持 {base_path} 占位符、绝对路径与相对路径。"""
    if "{base_path}" in item:
        item = item.replace("{base_path}", base_path)
    if _is_absolute(item):
        return str(Path(item))
    return str(Path(base_path) / item)


def _yaml_candidates(env_path: str, config: Dict) -> List[Path]:
    """定位一个 ComfyUI 环境使用的 yaml（默认根目录，也尊重自定义路径）。"""
    root = Path(str(env_path).strip())
    paths = [root / DEFAULT_YAML_NAME]
    custom = str(config.get("extra_model_paths_config") or config.get("extraModelPathsConfig") or "").strip()
    if custom and custom not in (DEFAULT_YAML_NAME, f"./{DEFAULT_YAML_NAME}"):
        candidate = Path(custom)
        paths.append(candidate if candidate.is_absolute() else root / candidate)
    return paths


def _load_yaml_data(yaml_path: Path) -> Dict:
    """安全读取 YAML 配置节。"""
    try:
        data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    except Exception as error:
        logger.warning(f"[TelaModels] 解析 {yaml_path} 失败: {error}")
        return {}
    return data if isinstance(data, dict) else {}


def parse_extra_model_paths(yaml_path: Path, env_name: str = "") -> List[Dict]:
    """解析一份 yaml 中指向真实存在目录的 tela 分类映射。"""
    if not yaml_path or not yaml_path.is_file():
        return []
    data = _load_yaml_data(yaml_path)
    if not data:
        return []
    yaml_dir = str(yaml_path.parent)
    mappings: List[Dict] = []
    for section_name, section in data.items():
        if not isinstance(section, dict):
            continue
        base_path = str(section.get("base_path") or "").strip()
        if base_path and not _is_absolute(base_path):
            base_path = str(Path(yaml_dir) / base_path)
        for category in TELA_MODEL_CATEGORIES:
            if category not in section:
                continue
            for item in _split_values(section.get(category)):
                resolved = Path(_resolve_path(base_path or yaml_dir, item)).resolve()
                if resolved.is_dir():
                    mappings.append({
                        "category": category,
                        "path": str(resolved),
                        "env": env_name,
                        "yaml": str(yaml_path),
                        "section": str(section_name),
                        "base_path": str(Path(base_path).resolve()) if base_path else yaml_dir,
                    })
    return mappings


def _env_config(env: Dict) -> Tuple[str, Dict]:
    """从环境字典中取路径与启动配置（兼容顶层和 config 嵌套两种结构）。"""
    env_path = str(env.get("path") or env.get("comfyui_path") or "")
    config = env.get("config") if isinstance(env.get("config"), dict) else env
    return env_path, config


def load_environment_yaml_paths(environments: Optional[List[Dict]]) -> List[Dict]:
    """从所有 ComfyUI 环境收集 extra_model_paths.yaml 映射，按环境顺序去重。"""
    mappings: List[Dict] = []
    seen = set()
    for env in environments or []:
        if not isinstance(env, dict):
            continue
        env_path, config = _env_config(env)
        if not env_path:
            continue
        env_name = str(env.get("name") or Path(env_path).name)
        for yaml_path in _yaml_candidates(env_path, config):
            for mapping in parse_extra_model_paths(yaml_path, env_name):
                key = (mapping["category"], mapping["path"].lower())
                if key in seen:
                    continue
                seen.add(key)
                mappings.append(mapping)
    return mappings
