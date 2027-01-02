/**
 * TelaConfigPage - 配置页渲染与保存交互测试
 *
 * 验证：默认页同时展示概览/安装与模型目录、引擎参数页含说明与预设、保存提交配置。
 */

import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import TelaConfigPage from '../TelaConfigPage'
import { telaApi } from '@/api/tela'
import type { TelaConfig, TelaEnginePreset, TelaOverview } from '@/types/tela'

vi.mock('@/api/tela', () => ({
  telaApi: {
    getOverview: vi.fn(),
    getModelRoots: vi.fn(),
    getInstallStatus: vi.fn(),
    getLaunchPreview: vi.fn(),
    getEnginePresets: vi.fn(),
    saveEnginePreset: vi.fn(),
    deleteEnginePreset: vi.fn(),
    checkUpdate: vi.fn(),
    updateConfig: vi.fn(),
    resetConfig: vi.fn(),
    runDoctor: vi.fn(),
    startInstall: vi.fn(),
    cancelInstall: vi.fn(),
    addModelRoot: vi.fn(),
    updateModelRoot: vi.fn(),
    removeModelRoot: vi.fn(),
    reorderModelRoots: vi.fn(),
    refreshModelView: vi.fn(),
    discoverModelRoots: vi.fn(),
    selectDirectory: vi.fn(),
    selectFile: vi.fn(),
    openUrl: vi.fn(),
    openFolder: vi.fn(),
  },
}))

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

const config: TelaConfig = {
  install: { install_dir: '', tela_exe: '', cuda_variant: 'auto', auto_check_update: false },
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

const baseEngine = config.engine
const builtinPresets: TelaEnginePreset[] = [
  { id: 'low', tier: 0, tier_label: '低', name: '低', summary: '3 GB VRAM · W4A8 · 8 steps · CRF 22', description: '低显存档。', builtin: true, values: { ...baseEngine, vram_budget: '3gb', ram_budget: '8gb', quant_dit: 'w4a8', quant_text: 'w4a8', quant_attn: 'fp8', step_cache: 'liteca', preview: 'linear', steps: 8, video_preset: 'veryfast', crf: 22 } },
  { id: 'medium', tier: 1, tier_label: '中', name: '中', summary: '8 GB VRAM · W4A8 · 10 steps · CRF 20', description: '中档。', builtin: true, values: { ...baseEngine, vram_budget: '8gb', ram_budget: '16gb', quant_dit: 'w4a8', quant_text: 'w4a8', quant_attn: 'fp8', step_cache: 'liteca', preview: 'linear', steps: 10, crf: 20 } },
  { id: 'medium_high', tier: 2, tier_label: '中高', name: '中高', summary: '16 GB VRAM · W4A8 · 12 steps · CRF 18', description: '中高档。', builtin: true, values: { ...baseEngine, vram_budget: '16gb', ram_budget: '24gb', quant_dit: 'w4a8', quant_text: 'w4a8', quant_attn: 'fp8', step_cache: 'liteca', crf: 18 } },
  { id: 'high', tier: 3, tier_label: '高', name: '高', summary: 'Auto VRAM · INT8 · 16 steps · CRF 16', description: '推荐档。', builtin: true, recommended: true, values: { ...baseEngine } },
  { id: 'ultra', tier: 4, tier_label: '极致', name: '极致', summary: 'Auto VRAM · BF16 · 25 steps · CRF 14', description: '极致档。', builtin: true, values: { ...baseEngine, quant_dit: 'bf16', quant_attn: 'fp8', steps: 25, preview: 'vae', video_preset: 'slow', crf: 14 } },
]

const overview: TelaOverview = {
  success: true,
  installed: true,
  exe_path: 'C:/tela/bin/tela.exe',
  version: '0.5.26',
  version_raw: 'tela 0.5.26',
  install_dir: 'C:/tela',
  default_install_dir: 'C:/tela',
  gpu: {
    available: true, name: 'NVIDIA RTX 6000D', driver_version: '610.62',
    compute_cap: '12.0', vram_mb: 85651, driver_cuda: '13.3',
    recommended_variant: 'cu134', supported: true,
  },
  hardware: {
    gpus: [
      { index: 0, name: 'NVIDIA RTX 6000D', type: 'nvidia', driver: '610.62', memory_mb: 85651, compute_cap: '12.0', cuda_supported: true },
      { index: 0, name: 'Intel(R) Graphics', type: 'intel', driver: '32.0.101.7026', memory_mb: 0, cuda_supported: false },
    ],
    ram_total_mb: 64936,
    cpu: { name: 'Intel64 Family 6', cores: 24, threads: 24 },
  },
  config,
  update: {},
  model_view: { built: false, stale: false, view_dir: '', summary: {} },
}

const mockedApi = telaApi as unknown as Record<string, ReturnType<typeof vi.fn>>

describe('TelaConfigPage', () => {
  beforeEach(() => {
    Object.values(mockedApi).forEach((fn) => fn.mockReset())
    mockedApi.getOverview.mockResolvedValue(overview)
    mockedApi.getModelRoots.mockResolvedValue({
      success: true,
      roots: [{
        id: 'root-1', label: 'QiQ 模型', path: 'F:/comfyUI/models', writable: true, enabled: true,
        exists: true, total_files: 3, categories: { diffusion_models: { count: 3, files: ['a.safetensors'] } },
        is_primary: true, order: 1,
      }],
      view: { built: true, stale: false, view_dir: 'F:/comfyUI/models/.comfyui-box-tela-view', summary: { built_at: '2026-12-24 14:00:00', linked_files: 3, linked_dirs: 1, conflicts: [] } },
      model_env_dir: 'F:/comfyUI/models/.comfyui-box-tela-view',
    })
    mockedApi.getInstallStatus.mockResolvedValue({
      state: 'idle', phase: '', version: '', asset_name: '', install_dir: '',
      downloaded: 0, total: 0, percentage: 0, speed_bps: 0, eta_seconds: null,
      message: '', error: '', started_at: '', finished_at: '',
    })
    mockedApi.getLaunchPreview.mockResolvedValue({
      success: true, model_env_dir: 'F:/view', env: { TELA_MODELS: 'F:/view' },
      args: ['serve', '--port', '8765'], command: 'tela serve --port 8765',
    })
    mockedApi.getEnginePresets.mockResolvedValue({
      success: true, builtin: builtinPresets, custom: [],
    })
    mockedApi.checkUpdate.mockResolvedValue({ success: false, error: 'offline' })
    mockedApi.updateConfig.mockImplementation(async (updates: Record<string, unknown>) => ({
      success: true,
      config: { ...config, ...(updates as Partial<TelaConfig>) },
    }))
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('渲染标题、安装状态与四个分区标签', async () => {
    render(<TelaConfigPage />)
    expect(await screen.findByRole('heading', { name: 'Tela 配置' })).toBeInTheDocument()
    expect(await screen.findByText('已安装 v0.5.26')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /概览与安装/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /引擎参数/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /服务设置/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /输出与缓存/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '模型目录' })).not.toBeInTheDocument()
    expect(screen.getByText(/NVIDIA RTX 6000D/)).toBeInTheDocument()
  })

  it('默认页直接展示模型目录与合并视图，并显示外部工具', async () => {
    render(<TelaConfigPage />)
    expect(await screen.findByDisplayValue('QiQ 模型')).toBeInTheDocument()
    expect(screen.getAllByText(/F:\/comfyUI\/models/).length).toBeGreaterThan(0)
    expect(screen.getByText('已构建')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /刷新合并视图/ })).toBeInTheDocument()
    expect(screen.getByText('外部工具')).toBeInTheDocument()
  })

  it('引擎参数页展示说明、档位条与紧凑选项并支持保存', async () => {
    render(<TelaConfigPage />)
    fireEvent.click(await screen.findByRole('button', { name: /引擎参数/ }))
    expect((await screen.findAllByText('DiT 主模型精度')).length).toBeGreaterThan(0)
    expect(screen.getByText('快速档位')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /另存为/ })).toBeInTheDocument()
    expect(screen.getAllByText(/本机硬件/).length).toBeGreaterThan(0)
    const saveButton = screen.getByRole('button', { name: /保存/ })
    fireEvent.click(saveButton)
    await waitFor(() => expect(mockedApi.updateConfig).toHaveBeenCalledTimes(1))
    const payload = mockedApi.updateConfig.mock.calls[0][0] as Record<string, Record<string, unknown>>
    expect(payload.engine.quant_dit).toBe('int8')
    expect(payload.serve.port).toBe(8765)
  })

  it('切换档位同步整套参数，手动微调后转为自定义', async () => {
    render(<TelaConfigPage />)
    fireEvent.click(await screen.findByRole('button', { name: /引擎参数/ }))
    fireEvent.click(await screen.findByRole('button', { name: /^低/ }))
    await waitFor(() => expect(mockedApi.updateConfig).toHaveBeenCalled())
    const tierPayload = mockedApi.updateConfig.mock.calls[0][0] as { engine: Record<string, unknown> }
    expect(tierPayload.engine.vram_budget).toBe('3gb')
    expect(tierPayload.engine.quant_dit).toBe('w4a8')
    expect(tierPayload.engine.steps).toBe(8)

    expect(screen.getAllByText('低').length).toBeGreaterThan(0)
    const ditSelect = screen.getAllByDisplayValue('w4a8')[0]
    fireEvent.change(ditSelect, { target: { value: 'bf16' } })
    expect(screen.getByText('自定义')).toBeInTheDocument()
  })

  it('安装下载中显示安装进度，而不是尚未安装', async () => {
    mockedApi.getOverview.mockResolvedValue({ ...overview, installed: false, version: '', exe_path: '' })
    mockedApi.getInstallStatus.mockResolvedValue({
      state: 'downloading', phase: '下载安装包', version: '0.6.3', asset_name: '', install_dir: '',
      downloaded: 87500000, total: 463700000, percentage: 18, speed_bps: 5100000, eta_seconds: 73,
      message: '', error: '', started_at: '', finished_at: '',
    })
    mockedApi.checkUpdate.mockResolvedValue({
      success: true, latest_version: '0.6.3', current_version: '', has_update: true,
      asset_name: 'tela-windows-x86_64-cu134.zip', asset_size: 463700000, published_at: '2026-12-30',
      download_url: 'https://example.com/tela-windows-x86_64-cu134.zip', variant: 'cu134',
    })
    render(<TelaConfigPage />)
    expect(await screen.findByText('安装中 18%')).toBeInTheDocument()
    expect(screen.queryByText('尚未安装')).not.toBeInTheDocument()
  })

  it('已安装最新版本时校正缓存中的过期有新版本标记', async () => {
    mockedApi.getOverview.mockResolvedValue({
      ...overview,
      version: '0.6.3',
      version_raw: 'tela 0.6.3',
      update: {
        success: true, latest_version: '0.6.3', current_version: '', has_update: true,
        asset_name: 'tela-windows-x86_64-cu134.zip', asset_size: 463700000,
        published_at: '2026-12-30', download_url: 'https://example.com/tela-windows-x86_64-cu134.zip',
        variant: 'cu134',
      },
    })
    render(<TelaConfigPage />)
    expect(await screen.findByText('已安装 v0.6.3')).toBeInTheDocument()
    expect(screen.getByText('已是最新')).toBeInTheDocument()
    expect(screen.queryByText('有新版本')).not.toBeInTheDocument()
    expect(screen.getByText('本机 v0.6.3')).toBeInTheDocument()
  })

  it('状态色语义：一切正常为中性色，可更新时才亮绿色', async () => {
    const { container, unmount } = render(<TelaConfigPage />)
    await screen.findByText('已安装 v0.5.26')
    expect(container.querySelector('.bg-success')).toBeNull()
    unmount()

    mockedApi.getOverview.mockResolvedValue({
      ...overview,
      version: '0.6.3',
      version_raw: 'tela 0.6.3',
      update: {
        success: true, latest_version: '0.7.0', current_version: '0.6.3', has_update: true,
        asset_name: 'tela-windows-x86_64-cu134.zip', asset_size: 463700000,
        published_at: '2026-12-31', download_url: 'https://example.com/tela-windows-x86_64-cu134.zip',
        variant: 'cu134',
      },
    })
    const updateView = render(<TelaConfigPage />)
    expect(await screen.findByText('可更新至 v0.7.0')).toBeInTheDocument()
    expect(screen.getAllByText('有新版本').length).toBeGreaterThan(0)
    expect(updateView.container.querySelector('.bg-success')).not.toBeNull()
  })

  it('点击问号展开参数说明，CRF 色条可拖动并解释编码预设', async () => {
    render(<TelaConfigPage />)
    fireEvent.click(await screen.findByRole('button', { name: /引擎参数/ }))
    const crfHint = '对应 --crf，0~51：数值越小画质越高、文件越大，默认 16；也可以直接拖动下方色条。'
    fireEvent.click(screen.getByRole('button', { name: crfHint }))
    expect(screen.getByRole('tooltip')).toHaveTextContent(crfHint)

    const crfSlider = screen.getByRole('slider', { name: 'CRF 质量' })
    fireEvent.keyDown(crfSlider, { key: 'ArrowRight' })
    await waitFor(() => expect(screen.getAllByDisplayValue('17').length).toBeGreaterThan(0))

    expect(screen.getByText('x264 默认值：画质、体积与导出时间平衡，推荐。')).toBeInTheDocument()
    const presetSelect = screen.getAllByDisplayValue('medium · 均衡（推荐）')[0]
    fireEvent.change(presetSelect, { target: { value: 'veryslow' } })
    expect(screen.getByText('最省体积但导出最慢，适合归档与慢速精修。')).toBeInTheDocument()
  })
})
