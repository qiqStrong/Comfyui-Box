"""启动参数构建器测试

锁定几个曾经静默失效或写错的行为：
- 界面的 gpuOnly 开关语义是"模型常驻显存、用完不卸载"，对应 --highvram。
  曾经映射成 --gpu-only，它会把 intermediate_device() 从 cpu 改成计算设备，
  导致第三方节点里 `tensor.numpy()` 这类假设 CPU 的写法崩掉（VHS 音频封装踩过）。
- ComfyUI 没有 --normalvram，"标准模式"就是默认行为。曾经把它映射成
  --normalvram，argparse 会直接拒绝启动。
- previewSize 之前要求 previewMethod 非 auto 才传，改尺寸静默无效。
"""

import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[4]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.core.env.launch_args_builder import LaunchArgsBuilder  # noqa: E402

# ComfyUI cli_args.py 里显存策略互斥组只有这五个，多一个都启动不了
VRAM_GROUP_ARGS = {"--cpu", "--gpu-only", "--highvram", "--lowvram", "--novram"}


def build(**acceleration):
    """用最小配置构建参数，避免每个用例重复写样板"""
    return LaunchArgsBuilder().build_args_from_dict(acceleration)


def test_normal_and_auto_emit_no_vram_argument():
    """ComfyUI 没有 --normalvram，"标准模式"就是默认行为"""
    for mode in ("normal", "auto", ""):
        args = build(vramStrategy=mode)
        assert "--normalvram" not in args
        assert not (VRAM_GROUP_ARGS & set(args))


def test_vram_low_high_no():
    assert "--lowvram" in build(vramStrategy="low")
    assert "--highvram" in build(vramStrategy="high")
    assert "--novram" in build(vramStrategy="no")


def test_gpu_only_switch_maps_to_highvram():
    """开关管的是"不卸载"，对应 --highvram；--gpu-only 会改变中间张量的设备"""
    args = build(gpuOnly=True)
    assert "--highvram" in args
    assert "--gpu-only" not in args


def test_gpu_only_overrides_vram_strategy():
    args = build(gpuOnly=True, vramStrategy="low")
    assert "--highvram" in args
    assert "--lowvram" not in args
    assert "--gpu-only" not in args


def test_only_one_vram_group_argument_ever_emitted():
    """互斥组内同时出现两个参数，ComfyUI 会直接报错退出"""
    cases = [
        {"gpuOnly": True, "vramStrategy": "low"},
        {"gpuOnly": True, "vramStrategy": "high"},
        {"vramStrategy": "high"},
        {"vramStrategy": "no"},
        {"computeDevice": "cpu", "vramStrategy": "high"},
    ]
    for case in cases:
        emitted = VRAM_GROUP_ARGS & set(build(**case))
        assert len(emitted) <= 1, f"{case} 生成了多个互斥参数: {emitted}"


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


def test_max_upload_size_default_is_unlimited():
    """不配置时默认传 102400MB（100GB），避免 ComfyUI 原生 100MB 限制导致 413"""
    args = build()
    assert args[args.index("--max-upload-size") + 1] == "102400"


def test_max_upload_size_explicit_native_default_is_not_emitted():
    """显式设回 100 时与 ComfyUI 原生默认一致，不必传参"""
    args = build(maxUploadSize=100)
    assert "--max-upload-size" not in args


def test_max_upload_size_custom_emitted():
    args = build(maxUploadSize=500)
    assert args[args.index("--max-upload-size") + 1] == "500"


def test_max_upload_size_snake_case_accepted():
    args = build(max_upload_size=2048)
    assert args[args.index("--max-upload-size") + 1] == "2048"


def test_max_upload_size_from_dataclass_config():
    from backend.src.core.env.types import AccelerationSettings

    config = AccelerationSettings(max_upload_size=800)
    args = LaunchArgsBuilder().build_args_from_dict(config.to_dict())
    assert args[args.index("--max-upload-size") + 1] == "800"


def test_config_transformer_maps_max_upload_size():
    from backend.src.core.env.config_transformer import ConfigTransformer

    assert ConfigTransformer.frontend_to_backend({"maxUploadSize": 500}) == {"max_upload_size": 500}
    assert ConfigTransformer.backend_to_frontend({"max_upload_size": 500}) == {"maxUploadSize": 500}


def test_acceleration_settings_rejects_invalid_max_upload_size():
    import pytest
    from backend.src.core.env.types import AccelerationSettings

    for bad in (0, -1, 102401):
        with pytest.raises(ValueError):
            AccelerationSettings(max_upload_size=bad)
