"""启动参数构建器测试

锁定几个曾经静默失效的行为：
- vramStrategy = "normal" 之前与 "auto" 一样不传参数，界面上的「标准模式」形同虚设
- previewSize 之前要求 previewMethod 非 auto 才传，改尺寸静默无效
- gpuOnly 与 lowvram/highvram/novram 必须互斥
"""

import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[4]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.core.env.launch_args_builder import LaunchArgsBuilder  # noqa: E402


def build(**acceleration):
    """用最小配置构建参数，避免每个用例重复写样板"""
    return LaunchArgsBuilder().build_args_from_dict(acceleration)


def test_vram_normal_emits_normalvram():
    args = build(vramStrategy="normal")
    assert "--normalvram" in args


def test_vram_auto_emits_nothing():
    args = build(vramStrategy="auto")
    assert "--normalvram" not in args
    assert "--lowvram" not in args
    assert "--highvram" not in args
    assert "--novram" not in args


def test_vram_low_and_high():
    assert "--lowvram" in build(vramStrategy="low")
    assert "--highvram" in build(vramStrategy="high")
    assert "--novram" in build(vramStrategy="no")


def test_gpu_only_overrides_vram_strategy():
    args = build(gpuOnly=True, vramStrategy="low")
    assert "--gpu-only" in args
    assert "--lowvram" not in args


def test_preview_size_applies_with_auto_method():
    """auto 预览方式下 ComfyUI 自选实现，尺寸依然生效"""
    args = build(previewMethod="auto", previewSize=768)
    assert args[args.index("--preview-size") + 1] == "768"
    assert "--preview-method" not in args


def test_preview_size_default_is_not_emitted():
    args = build(previewMethod="auto", previewSize=512)
    assert "--preview-size" not in args


def test_preview_method_taesd_and_none():
    assert "--preview-method" in build(previewMethod="taesd")
    args = build(previewMethod="none")
    assert args[args.index("--preview-method") + 1] == "none"


def test_cpu_mode_only_emits_cpu_flag():
    args = build(computeDevice="cpu", vramStrategy="low", reserveVram=1.5)
    assert "--cpu" in args
    assert "--lowvram" not in args
    assert not any(a.startswith("--cuda-device") for a in args)


def test_nvidia_device_index():
    args = build(computeDevice="nvidia:1")
    assert args[args.index("--cuda-device") + 1] == "1"


def test_gpu_alias_maps_to_cuda_device():
    args = build(computeDevice="gpu:0")
    assert args[args.index("--cuda-device") + 1] == "0"


def test_amd_device_has_no_cli_argument():
    """AMD 走 HIP_VISIBLE_DEVICES 环境变量，不应产生 --cuda-device"""
    args = build(computeDevice="amd:0")
    assert not any(a.startswith("--cuda-device") for a in args)
    assert not any(a.startswith("--oneapi-device-selector") for a in args)


def test_intel_device_selector():
    args = build(computeDevice="intel:1")
    assert args[args.index("--oneapi-device-selector") + 1] == "gpu.1"


def test_port_default_not_emitted_and_custom_emitted():
    assert "--port" not in build(port=8188)
    args = build(port=8190)
    assert args[args.index("--port") + 1] == "8190"


def test_geek_mode_bypasses_all_other_settings():
    args = build(
        computeDevice="cpu",
        vramStrategy="low",
        geekMode={"enabled": True, "customArgs": "--port=8195\n# 注释\n--lowvram"},
    )
    assert args == ["--port=8195", "--lowvram"]


def test_geek_mode_space_separated_args():
    args = build(geekMode={"enabled": True, "customArgs": "--port 8196"})
    assert args == ["--port", "8196"]
