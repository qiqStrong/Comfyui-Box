/**
 * Tela 引擎配置前端 API 封装。
 * 统一通过 src/api 访问 window.pywebview.api，页面不直接拼桥接调用。
 */

import type {
  TelaConfig,
  TelaConfigResponse,
  TelaEnginePresetsResponse,
  TelaPresetMutationResponse,
  TelaDiscoverResponse,
  TelaDoctorResult,
  TelaInstallStatus,
  TelaLaunchPreview,
  TelaModelRootsMutationResponse,
  TelaModelRootsResponse,
  TelaOverview,
  TelaRefreshViewResponse,
  TelaReleaseInfo,
} from '@/types/tela'
import { isDevelopment } from '@/utils/pywebview'
import { mockTelaApi } from '@/mocks/tela'

type TelaBridgeApi = {
  tela_get_overview: () => Promise<TelaOverview>
  tela_check_update: (force?: boolean) => Promise<TelaReleaseInfo>
  tela_start_install: (
    version: string,
    downloadUrl: string,
    assetName: string,
    sha256?: string
  ) => Promise<{ success: boolean; message?: string; error?: string }>
  tela_get_install_status: () => Promise<TelaInstallStatus>
  tela_cancel_install: () => Promise<{ success: boolean; message?: string }>
  tela_run_doctor: () => Promise<TelaDoctorResult>
  tela_get_config: () => Promise<TelaConfigResponse>
  tela_update_config: (updates: Record<string, unknown>) => Promise<TelaConfigResponse>
  tela_reset_config: () => Promise<TelaConfigResponse>
  tela_get_launch_preview: () => Promise<TelaLaunchPreview>
  tela_get_engine_presets: () => Promise<TelaEnginePresetsResponse>
  tela_save_engine_preset: (name: string, description: string, values: Record<string, unknown>) => Promise<TelaPresetMutationResponse>
  tela_delete_engine_preset: (presetId: string) => Promise<TelaPresetMutationResponse>
  tela_get_model_roots: () => Promise<TelaModelRootsResponse>
  tela_add_model_root: (path: string, label?: string, writable?: boolean) => Promise<TelaModelRootsMutationResponse>
  tela_update_model_root: (rootId: string, updates: Record<string, unknown>) => Promise<TelaModelRootsMutationResponse>
  tela_remove_model_root: (rootId: string) => Promise<TelaModelRootsMutationResponse>
  tela_reorder_model_roots: (rootIds: string[]) => Promise<TelaModelRootsMutationResponse>
  tela_discover_model_roots: () => Promise<TelaDiscoverResponse>
  tela_refresh_model_view: () => Promise<TelaRefreshViewResponse>
}

function getAPI(): TelaBridgeApi | null {
  const api = (window as unknown as { pywebview?: { api?: Partial<TelaBridgeApi> } }).pywebview?.api
  if (api) return api as TelaBridgeApi
  if (isDevelopment()) return mockTelaApi as unknown as TelaBridgeApi
  return null
}

function unavailable<T>(fallback: T): T {
  return fallback
}

export const telaApi = {
  async getOverview(): Promise<TelaOverview> {
    const api = getAPI()
    if (!api?.tela_get_overview) return unavailable({ success: false } as TelaOverview)
    return api.tela_get_overview()
  },

  async checkUpdate(force = false): Promise<TelaReleaseInfo> {
    const api = getAPI()
    if (!api?.tela_check_update) return { success: false, error: '桥接 API 不可用' }
    return api.tela_check_update(force)
  },

  async startInstall(version: string, downloadUrl: string, assetName: string, sha256 = '') {
    const api = getAPI()
    if (!api?.tela_start_install) return { success: false, error: '桥接 API 不可用' }
    return api.tela_start_install(version, downloadUrl, assetName, sha256)
  },

  async getInstallStatus(): Promise<TelaInstallStatus> {
    const api = getAPI()
    if (!api?.tela_get_install_status) {
      return {
        state: 'idle', phase: '', version: '', asset_name: '', install_dir: '',
        downloaded: 0, total: 0, percentage: 0, speed_bps: 0, eta_seconds: null,
        message: '', error: '', started_at: '', finished_at: '',
      }
    }
    return api.tela_get_install_status()
  },

  async cancelInstall() {
    const api = getAPI()
    if (!api?.tela_cancel_install) return { success: false, message: '桥接 API 不可用' }
    return api.tela_cancel_install()
  },

  async runDoctor(): Promise<TelaDoctorResult> {
    const api = getAPI()
    if (!api?.tela_run_doctor) return { success: false, error: '桥接 API 不可用', data: null, raw: '' }
    return api.tela_run_doctor()
  },

  async getConfig(): Promise<TelaConfigResponse> {
    const api = getAPI()
    if (!api?.tela_get_config) return { success: false, message: '桥接 API 不可用' }
    return api.tela_get_config()
  },

  async updateConfig(updates: Record<string, unknown>): Promise<TelaConfigResponse> {
    const api = getAPI()
    if (!api?.tela_update_config) return { success: false, message: '桥接 API 不可用' }
    return api.tela_update_config(updates)
  },

  async resetConfig(): Promise<TelaConfigResponse> {
    const api = getAPI()
    if (!api?.tela_reset_config) return { success: false, message: '桥接 API 不可用' }
    return api.tela_reset_config()
  },

  async getLaunchPreview(): Promise<TelaLaunchPreview> {
    const api = getAPI()
    if (!api?.tela_get_launch_preview) {
      return { success: false, model_env_dir: '', env: {}, args: [], command: '' }
    }
    return api.tela_get_launch_preview()
  },

  async getEnginePresets(): Promise<TelaEnginePresetsResponse> {
    const api = getAPI()
    if (!api?.tela_get_engine_presets) return { success: false, builtin: [], custom: [] }
    return api.tela_get_engine_presets()
  },

  async saveEnginePreset(
    name: string,
    description: string,
    values: TelaConfig['engine']
  ): Promise<TelaPresetMutationResponse> {
    const api = getAPI()
    if (!api?.tela_save_engine_preset) return { success: false, message: '桥接 API 不可用' }
    return api.tela_save_engine_preset(name, description, values as unknown as Record<string, unknown>)
  },

  async deleteEnginePreset(presetId: string): Promise<TelaPresetMutationResponse> {
    const api = getAPI()
    if (!api?.tela_delete_engine_preset) return { success: false, message: '桥接 API 不可用' }
    return api.tela_delete_engine_preset(presetId)
  },

  async getModelRoots(): Promise<TelaModelRootsResponse> {
    const api = getAPI()
    if (!api?.tela_get_model_roots) {
      return { success: false, roots: [], view: { built: false, stale: false, view_dir: '', summary: {} }, model_env_dir: '' }
    }
    return api.tela_get_model_roots()
  },

  async addModelRoot(path: string, label = '', writable = false): Promise<TelaModelRootsMutationResponse> {
    const api = getAPI()
    if (!api?.tela_add_model_root) return { success: false, message: '桥接 API 不可用' }
    return api.tela_add_model_root(path, label, writable)
  },

  async updateModelRoot(rootId: string, updates: Record<string, unknown>): Promise<TelaModelRootsMutationResponse> {
    const api = getAPI()
    if (!api?.tela_update_model_root) return { success: false, message: '桥接 API 不可用' }
    return api.tela_update_model_root(rootId, updates)
  },

  async removeModelRoot(rootId: string): Promise<TelaModelRootsMutationResponse> {
    const api = getAPI()
    if (!api?.tela_remove_model_root) return { success: false, message: '桥接 API 不可用' }
    return api.tela_remove_model_root(rootId)
  },

  async reorderModelRoots(rootIds: string[]): Promise<TelaModelRootsMutationResponse> {
    const api = getAPI()
    if (!api?.tela_reorder_model_roots) return { success: false, message: '桥接 API 不可用' }
    return api.tela_reorder_model_roots(rootIds)
  },

  async discoverModelRoots(): Promise<TelaDiscoverResponse> {
    const api = getAPI()
    if (!api?.tela_discover_model_roots) return { success: false, candidates: [] }
    return api.tela_discover_model_roots()
  },

  async refreshModelView(): Promise<TelaRefreshViewResponse> {
    const api = getAPI()
    if (!api?.tela_refresh_model_view) return { success: false, message: '桥接 API 不可用' }
    return api.tela_refresh_model_view()
  },

  async selectDirectory(): Promise<string> {
    const api = (window as unknown as { pywebview?: { api?: { select_directory?: () => Promise<{ success?: boolean; path?: string }> } } }).pywebview?.api
    if (!api?.select_directory) return isDevelopment() ? 'F:////mock////models' : ''
    const result = await api.select_directory()
    return result?.success && result.path ? result.path : ''
  },

  async selectFile(fileTypes: string[] = []): Promise<string> {
    const api = (window as unknown as { pywebview?: { api?: { select_file?: (types: string[]) => Promise<{ success?: boolean; path?: string }> } } }).pywebview?.api
    if (!api?.select_file) return ''
    const result = await api.select_file(fileTypes)
    return result?.success && result.path ? result.path : ''
  },

  async openUrl(url: string): Promise<void> {
    const api = (window as unknown as { pywebview?: { api?: { open_url?: (target: string) => Promise<unknown> } } }).pywebview?.api
    if (api?.open_url) {
      await api.open_url(url)
      return
    }
    if (isDevelopment()) window.open(url, '_blank', 'noopener,noreferrer')
  },

  async openFolder(path: string): Promise<void> {
    const api = (window as unknown as { pywebview?: { api?: { open_folder?: (target: string) => Promise<unknown> } } }).pywebview?.api
    if (api?.open_folder) await api.open_folder(path)
  },
}
