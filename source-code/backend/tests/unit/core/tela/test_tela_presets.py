"""内置 5 档引擎预设的自洽性校验：防止预算与量化精度、编码组合互相矛盾。"""

import pytest

from backend.src.core.tela.presets import PRESET_KEYS, get_builtin_presets

FOUR_BIT_DIT = {"w4a8", "nvfp4", "nvfp4a8"}
FOUR_BIT_TEXT = {"w4a8", "nvfp4a8"}
LOW_TIER_IDS = ("low", "medium", "medium_high")
TIER_LABELS = ("低", "中", "中高", "高", "极致")
VRAM_CANDIDATES = {f"{gb}gb" for gb in (3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 80)}
RAM_CANDIDATES = {f"{gb}gb" for gb in (8, 16, 24, 32, 48, 64, 96, 128)}


@pytest.fixture
def presets():
    return get_builtin_presets({"compute_cap": "12.0"})


@pytest.fixture
def by_id(presets):
    return {preset["id"]: preset["values"] for preset in presets}


def test_five_tiers_ordered_and_complete(presets):
    """5 档按低→极致排序，且每套完整覆盖引擎键。"""
    assert [preset["tier"] for preset in presets] == [0, 1, 2, 3, 4]
    assert [preset["tier_label"] for preset in presets] == list(TIER_LABELS)
    assert [preset["id"] for preset in presets] == ["low", "medium", "medium_high", "high", "ultra"]
    for preset in presets:
        assert set(preset["values"]) == set(PRESET_KEYS), preset["id"]
        assert preset["summary"], preset["id"]


def test_low_tiers_sync_budget_and_four_bit_quantization(by_id):
    """低/中/中高三档预算递增，并同步降为 4-bit 权重，不能拿 INT8 硬压预算。"""
    vram_limits = []
    for preset_id in LOW_TIER_IDS:
        values = by_id[preset_id]
        assert values["vram_budget"] in VRAM_CANDIDATES, preset_id
        assert values["ram_budget"] in RAM_CANDIDATES, preset_id
        assert values["vram_budget"] != "auto" and values["ram_budget"] != "auto", preset_id
        assert values["quant_dit"] in FOUR_BIT_DIT, preset_id
        assert values["quant_text"] in FOUR_BIT_TEXT, preset_id
        assert values["step_cache"] == "liteca", preset_id
        vram_limits.append(float(values["vram_budget"][:-2]))
    assert vram_limits == [3.0, 8.0, 16.0]


def test_ultra_tier_matches_bf16_requirements(by_id):
    """极致档必须给足预算与步数，不能与低显存预算混用。"""
    values = by_id["ultra"]
    assert values["quant_dit"] == "bf16"
    assert values["vram_budget"] == "auto" and values["ram_budget"] == "auto"
    assert values["steps"] >= 20
    assert values["crf"] <= 14 and values["video_preset"] == "slow"
    assert values["preview"] == "vae"


def test_all_tiers_avoid_incompatible_spectral(by_id):
    """Spectral 会拒绝 ControlNet / 局部重绘 / 窗口化等功能，不写入任何档位。"""
    for preset_id, values in by_id.items():
        assert values["spectral"] == "off", preset_id


def test_video_codec_and_preset_are_compatible(by_id):
    """NVENC 使用 p1~p7，libx264 使用 ultrafast~veryslow，不交叉混配。"""
    for preset_id, values in by_id.items():
        codec = values["video_codec"]
        video_preset = values["video_preset"]
        if codec == "h264_nvenc":
            assert video_preset.startswith("p"), preset_id
        else:
            assert not video_preset.startswith("p"), preset_id


def test_high_tier_adapts_to_gpu_architecture():
    """「高」档在 Blackwell 用 NVFP4，在其它架构用 INT8，均为推荐档。"""
    blackwell = get_builtin_presets({"compute_cap": "12.0"})
    ampere = get_builtin_presets({"compute_cap": "8.9"})
    bw_high = next(item for item in blackwell if item["id"] == "high")
    amp_high = next(item for item in ampere if item["id"] == "high")
    assert bw_high["recommended"] is True and amp_high["recommended"] is True
    assert bw_high["values"]["quant_dit"] == "nvfp4"
    assert bw_high["values"]["video_codec"] == "h264_nvenc"
    assert amp_high["values"]["quant_dit"] == "int8"
    assert amp_high["values"]["video_codec"] == "libx264"
