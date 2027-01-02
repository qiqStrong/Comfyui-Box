"""
tela 引擎参数内置预设（游戏式 5 档梯度：低 / 中 / 中高 / 高 / 极致）。

每档完整覆盖 PRESET_KEYS，切换时同步替换显存预算、量化精度、加速开关、
步数与视频编码，不会残留上一档的参数。

参数依据 tela 官方 docs/cli.md：
- DiT INT8 约 21 GB；W4A8 约 11.8 GB；NVFP4 约 12.83 GB（仅 sm_120/121）；BF16 约 40 GB 起。
- 文本编码器 INT8 约 27.14 GB；W4A8 约 14.73 GB；NVFP4A8 约 15.69 GB（仅 sm_120/121）。
- 预算低于权重体积时会触发流式/溢写，需要足够的主机内存与 NVMe spill 目录。
- Spectral 会前置拒绝 ControlNet / 局部重绘 / 窗口化等负载，因此所有档位均保持 off。
"""

from typing import Dict, List

PRESET_KEYS = [
    "vram_budget", "ram_budget", "gpu_limit", "preview", "spark", "spectral",
    "step_cache", "quant_dit", "quant_text", "quant_attn", "sampler", "steps",
    "video_codec", "video_preset", "crf", "pix_fmt", "strict_fastpath", "offline",
]

_BASE: Dict = {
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
    "strict_fastpath": False,
    "offline": False,
}


def _preset(preset_id: str, tier: int, tier_label: str, summary: str,
            description: str, **overrides) -> Dict:
    return {
        "id": preset_id,
        "tier": tier,
        "tier_label": tier_label,
        "summary": summary,
        "name": tier_label,
        "description": description,
        "builtin": True,
        "values": {**_BASE, **overrides},
    }


def get_builtin_presets(gpu: Dict = None) -> List[Dict]:
    """返回低→极致 5 档预设；按本机 GPU 架构调整「高」档并标记 recommended。"""
    compute_cap = str((gpu or {}).get("compute_cap") or "")
    is_blackwell = compute_cap.startswith("12")

    high_overrides = (
        {
            "quant_dit": "nvfp4", "quant_text": "nvfp4a8", "quant_attn": "fp4",
            "step_cache": "liteca", "video_codec": "h264_nvenc", "video_preset": "p4",
        }
        if is_blackwell else {}
    )
    high_summary = (
        "Auto VRAM · NVFP4 · 12 steps · CRF 16"
        if is_blackwell else "Auto VRAM · INT8 · 16 steps · CRF 16"
    )
    high_description = (
        "推荐档（Blackwell sm_120/121）：NVFP4 DiT（12.83GB）+ NVFP4A8 文本（15.69GB）"
        "+ FP4 注意力 + LiteCa + NVENC p4，预算自适应，需 NVFP4 权重。"
        if is_blackwell else
        "推荐档：INT8 DiT（约 21GB）+ INT8 文本（约 27GB），预算自适应，16 步 Euler + CRF 16，"
        "适合 24GB 以上显存；base H3 模型建议用「极致」档。"
    )

    presets = [
        _preset(
            "low", 0, "低", "3 GB VRAM · W4A8 · 8 steps · CRF 22",
            "3GB 显存 + 8GB 内存，DiT/文本均降为 W4A8（约 26.5GB 权重，需经内存与 NVMe spill 流式加载），"
            "关闭 Spark、启用 LiteCa、8 步 + 快速编码；速度慢，仅适合显存极度紧张时。",
            vram_budget="3gb", ram_budget="8gb", quant_dit="w4a8", quant_text="w4a8",
            quant_attn="fp8", spark="off", step_cache="liteca", preview="linear",
            steps=8, video_preset="veryfast", crf=22,
        ),
        _preset(
            "medium", 1, "中", "8 GB VRAM · W4A8 · 10 steps · CRF 20",
            "8GB 显存 + 16GB 内存，W4A8 4-bit 权重 + Spark + LiteCa + 10 步；"
            "仍需 NVMe spill 目录，适合 8~12GB 显卡或与其它程序共享显卡。",
            vram_budget="8gb", ram_budget="16gb", quant_dit="w4a8", quant_text="w4a8",
            quant_attn="fp8", step_cache="liteca", preview="linear",
            steps=10, video_preset="fast", crf=20,
        ),
        _preset(
            "medium_high", 2, "中高", "16 GB VRAM · W4A8 · 12 steps · CRF 18",
            "16GB 显存 + 24GB 内存，W4A8 权重约 26.5GB，流式压力较小，"
            "Spark + LiteCa + 12 步 + CRF 18；非 Blackwell 显卡的省显存主力档，LoRA 需用 :branch 模式。",
            vram_budget="16gb", ram_budget="24gb", quant_dit="w4a8", quant_text="w4a8",
            quant_attn="fp8", step_cache="liteca", steps=12, crf=18,
        ),
        _preset(
            "high", 3, "高", high_summary, high_description,
            steps=12 if is_blackwell else 16, **high_overrides,
        ),
        _preset(
            "ultra", 4, "极致", "Auto VRAM · BF16 · 25 steps · CRF 14",
            "最高画质档：BF16 DiT（约 40GB 起）+ INT8 文本（27GB）+ FP8 注意力 + "
            "25 步 Euler + VAE 预览 + CRF 14 / slow；整机需 70GB 以上显存或充足内存/溢写，小显存勿选。",
            quant_dit="bf16", quant_text="int8", quant_attn="fp8",
            steps=25, preview="vae", video_preset="slow", crf=14,
        ),
    ]
    for preset in presets:
        preset["recommended"] = preset["id"] == "high"
    return presets
