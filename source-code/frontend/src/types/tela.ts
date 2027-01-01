/**
 * Tela 引擎配置相关类型定义。
 * 字段与 backend/src/core/tela/config_manager.py 的默认配置保持一致。
 */

export type TelaCudaVariant = 'auto' | 'cu134' | 'cu128'

export interface TelaConfig {
  version?: string
  install: {
    install_dir: string
    tela_exe: string
    cuda_variant: TelaCudaVariant
    auto_check_update: boolean
  }
  engine: {
    device: number
    vram_budget: string
    ram_budget: string
    gpu_limit: number
    preview: string
    spark: string
    spectral: string
    step_cache: string
    quant_dit: string
    quant_text: string
    quant_attn: string
    sampler: string
    steps: number
    video_codec: string
    video_preset: string
    crf: number
    pix_fmt: string
    offline: boolean
    strict_fastpath: boolean
    ffmpeg_path: string
    ffprobe_path: string
  }
  serve: {
    port: number
    listen: string
    api_key?: string
    api_key_masked?: string
    has_api_key?: boolean
    clear_api_key?: boolean
    allow_local_paths: boolean
    start_free: boolean
    idle_unload_seconds: number
    max_queue: number
    max_body_mb: number
    job_ttl_s: number
    log_format: string
    preload_codecs: string
    work_dir: string
  }
  output: {
    output_dir: string
    output_name_template: string
    overwrite: boolean
    cache_dir: string
    spill_dir: string
  }
  models: {
    roots: TelaModelRootRaw[]
    view_dir: string
    last_view: TelaModelViewSummary
  }
  presets?: {
    custom: TelaEnginePreset[]
  }
  update?: Partial<TelaReleaseInfo>
}

export const TELA_ENGINE_PRESET_KEYS = [
  'vram_budget', 'ram_budget', 'gpu_limit', 'preview', 'spark', 'spectral',
  'step_cache', 'quant_dit', 'quant_text', 'quant_attn', 'sampler', 'steps',
  'video_codec', 'video_preset', 'crf', 'pix_fmt', 'strict_fastpath', 'offline',
] as const

export interface TelaEnginePreset {
  id: string
  name: string
  description: string
  tier?: number
  tier_label?: string
  summary?: string
  builtin?: boolean
  recommended?: boolean
  values: Partial<TelaConfig['engine']>
}

export interface TelaEnginePresetsResponse {
  success: boolean
  builtin: TelaEnginePreset[]
  custom: TelaEnginePreset[]
}

export interface TelaPresetMutationResponse {
  success: boolean
  message?: string
  preset?: TelaEnginePreset
  presets?: TelaEnginePreset[]
}

export interface TelaHardwareGpu {
  index: number
  name: string
  type: string
  driver?: string
  memory_mb?: number
  compute_cap?: string
  cuda_supported: boolean
}

export interface TelaHardware {
  gpus: TelaHardwareGpu[]
  ram_total_mb: number
  cpu: {
    name: string
    cores: number
    threads: number
  }
}

export interface TelaModelRootRaw {
  id: string
  label: string
  path: string
  writable: boolean
  enabled: boolean
}

export interface TelaModelCategorySummary {
  count: number
  files: string[]
}

export interface TelaModelRoot {
  id: string
  label: string
  path: string
  writable: boolean
  enabled: boolean
  exists: boolean
  total_files: number
  categories: Record<string, TelaModelCategorySummary>
  yaml_mapped?: boolean
  is_primary: boolean
  order: number
}

export interface TelaYamlSource {
  env: string
  yaml: string
  dirs: number
}

export interface TelaModelViewConflict {
  category: string
  name: string
  kept: string
  skipped: string
}

export interface TelaModelViewSummary {
  success?: boolean
  view_dir?: string
  built_at?: string
  roots?: string[]
  linked_files?: number
  linked_dirs?: number
  conflicts?: TelaModelViewConflict[]
  failed?: Array<{ category: string; name: string; error: string }>
  message?: string
}

export interface TelaModelViewStatus {
  built: boolean
  stale: boolean
  view_dir: string
  summary: TelaModelViewSummary
  yaml_sources?: TelaYamlSource[]
}

export interface TelaGpuInfo {
  available: boolean
  name?: string
  driver_version?: string
  compute_cap?: string
  vram_mb?: number
  driver_cuda?: string
  recommended_variant: string
  supported: boolean
}

export interface TelaReleaseInfo {
  success: boolean
  latest_version?: string
  current_version?: string
  has_update?: boolean
  published_at?: string
  release_notes?: string
  html_url?: string
  variant?: string
  asset_name?: string
  asset_size?: number
  download_url?: string
  sha256?: string
  checked_at?: string
  error?: string
}

export interface TelaInstallStatus {
  state: 'idle' | 'downloading' | 'verifying' | 'extracting' | 'installing' | 'done' | 'error' | 'cancelled'
  phase: string
  version: string
  asset_name: string
  install_dir: string
  downloaded: number
  total: number
  percentage: number
  speed_bps: number
  eta_seconds: number | null
  message: string
  error: string
  started_at: string
  finished_at: string
}

export interface TelaOverview {
  success: boolean
  installed: boolean
  exe_path: string
  version: string
  version_raw: string
  install_dir: string
  default_install_dir: string
  gpu: TelaGpuInfo
  hardware?: TelaHardware
  config: TelaConfig
  update: Partial<TelaReleaseInfo>
  model_view: TelaModelViewStatus
}

export interface TelaDoctorResult {
  success: boolean
  error?: string
  data: Record<string, unknown> | null
  raw: string
}

export interface TelaLaunchPreview {
  success: boolean
  model_env_dir: string
  env: Record<string, string>
  args: string[]
  command: string
}

export interface TelaModelRootsResponse {
  success: boolean
  roots: TelaModelRoot[]
  view: TelaModelViewStatus
  yaml_sources?: TelaYamlSource[]
  model_env_dir: string
}

export interface TelaDiscoverCandidate {
  label: string
  path: string
  exists: boolean
  total_files: number
  already_added: boolean
  source?: 'models' | 'yaml'
}

export interface TelaDiscoverResponse {
  success: boolean
  candidates: TelaDiscoverCandidate[]
}

export interface TelaModelRootsMutationResponse {
  success: boolean
  message?: string
  roots?: TelaModelRoot[]
}

export interface TelaConfigResponse {
  success: boolean
  message?: string
  config?: TelaConfig
}

export interface TelaRefreshViewResponse extends TelaModelViewSummary {
  view?: TelaModelViewStatus
}
