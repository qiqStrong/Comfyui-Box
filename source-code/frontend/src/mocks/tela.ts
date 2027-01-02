/**
 * Tela 配置页的纯浏览器开发 Mock（无 pywebview 时使用，便于 Vite 预览页面）。
 */

import type {
  TelaConfig,
  TelaEnginePreset,
  TelaEnginePresetsResponse,
  TelaPresetMutationResponse,
  TelaConfigResponse,
  TelaDiscoverResponse,
  TelaDoctorResult,
  TelaInstallStatus,
  TelaLaunchPreview,
  TelaModelRoot,
  TelaModelRootsMutationResponse,
  TelaModelRootsResponse,
  TelaOverview,
  TelaRefreshViewResponse,
  TelaReleaseInfo,
} from '@/types/tela'

const config: TelaConfig = {
  version: '1.0.0',
  install: { install_dir: '', tela_exe: '', cuda_variant: 'auto', auto_check_update: true },
  engine: {
    device: 0, vram_budget: 'auto', ram_budget: 'auto', gpu_limit: 100, preview: 'auto',
    spark: 'on', spectral: 'off', step_cache: 'off', quant_dit: 'int8', quant_text: 'int8',
    quant_attn: 'auto', sampler: 'euler', steps: 12, video_codec: 'libx264',
    video_preset: 'medium', crf: 16, pix_fmt: 'yuv420p', offline: false,
    strict_fastpath: false, ffmpeg_path: '', ffprobe_path: '',
  },
  serve: {
    port: 8765, listen: '127.0.0.1', has_api_key: false, api_key_masked: '',
    allow_local_paths: true, start_free: false, idle_unload_seconds: 0, max_queue: 64,
    max_body_mb: 256, job_ttl_s: 3600, log_format: 'text', preload_codecs: 'auto', work_dir: '',
  },
  output: { output_dir: '', output_name_template: '', overwrite: false, cache_dir: '', spill_dir: '' },
  models: { roots: [], view_dir: '', last_view: {} },
  presets: { custom: [] },
}

const presetBase = {
  vram_budget: 'auto', ram_budget: 'auto', gpu_limit: 100, preview: 'auto', spark: 'on',
  spectral: 'off', step_cache: 'off', quant_dit: 'int8', quant_text: 'int8', quant_attn: 'auto',
  sampler: 'euler', steps: 12, video_codec: 'libx264', video_preset: 'medium',
  crf: 16, pix_fmt: 'yuv420p', strict_fastpath: false, offline: false,
}

const builtinPresets: TelaEnginePreset[] = [
  { id: 'low', tier: 0, tier_label: '低', name: '低', summary: '3 GB VRAM · W4A8 · 8 steps · CRF 22', description: '3GB 显存 + 8GB 内存，W4A8 权重 + LiteCa + 8 步，需 NVMe spill。', builtin: true, values: { ...presetBase, vram_budget: '3gb', ram_budget: '8gb', quant_dit: 'w4a8', quant_text: 'w4a8', quant_attn: 'fp8', spark: 'off', step_cache: 'liteca', preview: 'linear', steps: 8, video_preset: 'veryfast', crf: 22 } },
  { id: 'medium', tier: 1, tier_label: '中', name: '中', summary: '8 GB VRAM · W4A8 · 10 steps · CRF 20', description: '8GB 显存 + 16GB 内存，W4A8 + Spark + LiteCa + 10 步。', builtin: true, values: { ...presetBase, vram_budget: '8gb', ram_budget: '16gb', quant_dit: 'w4a8', quant_text: 'w4a8', quant_attn: 'fp8', step_cache: 'liteca', preview: 'linear', steps: 10, video_preset: 'fast', crf: 20 } },
  { id: 'medium_high', tier: 2, tier_label: '中高', name: '中高', summary: '16 GB VRAM · W4A8 · 12 steps · CRF 18', description: '16GB 显存 + 24GB 内存，W4A8 主力省显存档，12 步 + CRF 18。', builtin: true, values: { ...presetBase, vram_budget: '16gb', ram_budget: '24gb', quant_dit: 'w4a8', quant_text: 'w4a8', quant_attn: 'fp8', step_cache: 'liteca', steps: 12, crf: 18 } },
  { id: 'high', tier: 3, tier_label: '高', name: '高', summary: 'Auto VRAM · NVFP4 · 12 steps · CRF 16', description: '推荐档：NVFP4 + FP4 注意力 + NVENC p4，预算自适应，需 Blackwell 与 NVFP4 权重。', builtin: true, recommended: true, values: { ...presetBase, quant_dit: 'nvfp4', quant_text: 'nvfp4a8', quant_attn: 'fp4', step_cache: 'liteca', video_codec: 'h264_nvenc', video_preset: 'p4' } },
  { id: 'ultra', tier: 4, tier_label: '极致', name: '极致', summary: 'Auto VRAM · BF16 · 25 steps · CRF 14', description: '最高画质：BF16 DiT + 25 步 + VAE 预览 + CRF 14 / slow，需 70GB 以上显存或充足内存/溢写。', builtin: true, values: { ...presetBase, quant_dit: 'bf16', quant_text: 'int8', quant_attn: 'fp8', steps: 25, preview: 'vae', video_preset: 'slow', crf: 14 } },
]

const roots: TelaModelRoot[] = [
  {
    id: 'mock-root-1', label: 'ComfyUI-QiQ-V1.0', path: 'F:\\comfyUI\\ComfyUI-QiQ-V1.0\\ComfyUI\\models',
    writable: true, enabled: true, exists: true, total_files: 128,
    categories: {
      diffusion_models: { count: 12, files: [] },
      text_encoders: { count: 6, files: [] },
      vae: { count: 9, files: [] },
      loras: { count: 101, files: [] },
    },
    is_primary: true, order: 1,
  },
  {
    id: 'mock-root-2', label: 'ComfyUI-BSAI_pro_v42', path: 'F:\\comfyUI\\ComfyUI-BSAI_pro_v42\\ComfyUI\\models',
    writable: false, enabled: true, exists: true, total_files: 42,
    categories: { diffusion_models: { count: 5, files: [] }, loras: { count: 37, files: [] } },
    is_primary: false, order: 2,
  },
]

const viewDir = 'F:\\comfyUI\\ComfyUI-QiQ-V1.0\\ComfyUI\\models\\.comfyui-box-tela-view'
const lastView = {
  view_dir: viewDir,
  built_at: '2026-12-24 14:00:00',
  roots: roots.map((root) => root.path),
  linked_files: 170,
  linked_dirs: 3,
  conflicts: [{ category: 'diffusion_models', name: 'shared.safetensors', kept: 'ComfyUI-QiQ-V1.0', skipped: 'ComfyUI-BSAI_pro_v42' }],
  failed: [],
}

const installStatus: TelaInstallStatus = {
  state: 'idle', phase: '', version: '', asset_name: '', install_dir: '',
  downloaded: 0, total: 0, percentage: 0, speed_bps: 0, eta_seconds: null,
  message: '', error: '', started_at: '', finished_at: '',
}

const overview = (): TelaOverview => ({
  success: true,
  installed: true,
  exe_path: 'C:\\Users\\demo\\AppData\\Local\\tela\\bin\\tela.exe',
  version: '0.5.26',
  version_raw: 'tela 0.5.26',
  install_dir: 'C:\\Users\\demo\\AppData\\Local\\tela',
  default_install_dir: 'C:\\Users\\demo\\AppData\\Local\\tela',
  gpu: {
    available: true, name: 'NVIDIA RTX 6000D', driver_version: '610.62', compute_cap: '12.0',
    vram_mb: 85651, driver_cuda: '13.3', recommended_variant: 'cu134', supported: true,
  },
  hardware: {
    gpus: [
      { index: 0, name: 'NVIDIA RTX 6000D', type: 'nvidia', driver: '610.62', memory_mb: 85651, compute_cap: '12.0', cuda_supported: true },
      { index: 0, name: 'Intel(R) Graphics', type: 'intel', driver: '32.0.101.7026', memory_mb: 0, cuda_supported: false },
    ],
    ram_total_mb: 64936,
    cpu: { name: 'Intel64 Family 6 Model 198', cores: 24, threads: 24 },
  },
  config: JSON.parse(JSON.stringify(config)) as TelaConfig,
  update: {},
  model_view: { built: true, stale: false, view_dir: viewDir, summary: lastView },
})

export const mockTelaApi = {
  async tela_get_overview(): Promise<TelaOverview> {
    return overview()
  },
  async tela_check_update(): Promise<TelaReleaseInfo> {
    return {
      success: true, latest_version: '0.5.26', current_version: '0.5.26', has_update: false,
      published_at: '2026-12-20T16:46:10Z', variant: 'cu134',
      asset_name: 'tela-windows-x86_64-cu134.zip', asset_size: 485257715,
      release_notes: 'Mock release notes', checked_at: '2026-12-24 14:00:00',
    }
  },
  async tela_start_install() {
    return { success: false, error: '开发预览模式不支持下载安装' }
  },
  async tela_get_install_status(): Promise<TelaInstallStatus> {
    return { ...installStatus }
  },
  async tela_cancel_install() {
    return { success: false, message: '没有进行中的任务' }
  },
  async tela_run_doctor(): Promise<TelaDoctorResult> {
    return {
      success: true,
      data: { gpu: { name: 'NVIDIA RTX 6000D', sm_arch: 'sm_120', vram_gb: 85 }, ffmpeg: 'ok', ffprobe: 'ok', models: { roots: 2 } },
      raw: '{}',
    }
  },
  async tela_get_config(): Promise<TelaConfigResponse> {
    return { success: true, config: overview().config }
  },
  async tela_update_config(updates: Record<string, unknown>): Promise<TelaConfigResponse> {
    Object.entries(updates).forEach(([section, value]) => {
      if (section in config && value && typeof value === 'object') {
        Object.assign((config as unknown as Record<string, object>)[section], value)
      }
    })
    return { success: true, config: overview().config }
  },
  async tela_reset_config(): Promise<TelaConfigResponse> {
    return { success: true, config: overview().config }
  },
  async tela_get_launch_preview(): Promise<TelaLaunchPreview> {
    return {
      success: true, model_env_dir: viewDir,
      env: { TELA_MODELS: viewDir, COMFYUI_MODELS: 'off' },
      args: ['serve', '--quant', 'dit=int8', '--quant', 'text=int8', '--port', '8765', '--allow-local-paths'],
      command: 'tela serve --quant dit=int8 --quant text=int8 --port 8765 --allow-local-paths',
    }
  },
  async tela_get_engine_presets(): Promise<TelaEnginePresetsResponse> {
    return { success: true, builtin: builtinPresets, custom: (config.presets?.custom || []).map((item) => ({ ...item, builtin: false })) }
  },
  async tela_save_engine_preset(name: string, description: string, values: Record<string, unknown>): Promise<TelaPresetMutationResponse> {
    config.presets = config.presets || { custom: [] }
    const existing = config.presets.custom.find((item) => item.name.toLowerCase() === name.trim().toLowerCase())
    if (existing) {
      existing.description = description
      existing.values = values as TelaEnginePreset['values']
    } else {
      config.presets.custom.push({ id: `custom_${Date.now()}`, name, description, values: values as TelaEnginePreset['values'] })
    }
    return { success: true, presets: config.presets.custom }
  },
  async tela_delete_engine_preset(presetId: string): Promise<TelaPresetMutationResponse> {
    config.presets = config.presets || { custom: [] }
    config.presets.custom = config.presets.custom.filter((item) => item.id !== presetId)
    return { success: true, presets: config.presets.custom }
  },
  async tela_get_model_roots(): Promise<TelaModelRootsResponse> {
    return {
      success: true,
      roots: roots.map((root) => ({ ...root })),
      view: { built: true, stale: false, view_dir: viewDir, summary: lastView },
      model_env_dir: viewDir,
    }
  },
  async tela_add_model_root(): Promise<TelaModelRootsMutationResponse> {
    return { success: false, message: '开发预览模式不支持添加目录' }
  },
  async tela_update_model_root(): Promise<TelaModelRootsMutationResponse> {
    return { success: true }
  },
  async tela_remove_model_root(): Promise<TelaModelRootsMutationResponse> {
    return { success: true }
  },
  async tela_reorder_model_roots(): Promise<TelaModelRootsMutationResponse> {
    return { success: true }
  },
  async tela_discover_model_roots(): Promise<TelaDiscoverResponse> {
    return {
      success: true,
      candidates: [
        { label: 'ComfyUI-QiQ-V1.0', path: roots[0].path, exists: true, total_files: 128, already_added: true },
        { label: 'ComfyUI-BSAI_pro_v42', path: roots[1].path, exists: true, total_files: 42, already_added: true },
      ],
    }
  },
  async tela_refresh_model_view(): Promise<TelaRefreshViewResponse> {
    return { success: true, ...lastView }
  },
}
