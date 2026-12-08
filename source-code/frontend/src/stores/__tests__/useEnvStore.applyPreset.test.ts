/**
 * useEnvStore.applyPreset 单元测试
 *
 * 对应缺陷：非 dev 分支直接 `throw new Error('预设方案功能尚未实现')`，
 * 后端其实早有 apply_preset（PresetManager.apply_preset），只是前端没接。
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'

const applyPresetMock = vi.fn()
const getEnvironmentsMock = vi.fn()

vi.mock('@/services/bridge', () => ({
  bridgeService: {
    applyPreset: (...args: unknown[]) => applyPresetMock(...args),
    getEnvironments: (...args: unknown[]) => getEnvironmentsMock(...args),
  },
}))

import { useEnvStore } from '../useEnvStore'

const ENV_ID = 'env-1'
const PRESET_ID = 'preset-fast'

describe('useEnvStore.applyPreset', () => {
  beforeEach(() => {
    applyPresetMock.mockReset()
    getEnvironmentsMock.mockReset()
    useEnvStore.setState({ environments: [], loading: false, error: null })
  })

  it('调用后端 apply_preset 并刷新环境列表', async () => {
    applyPresetMock.mockResolvedValue({ success: true })
    getEnvironmentsMock.mockResolvedValue({
      success: true,
      environments: [{ id: ENV_ID, name: 'demo' }],
    })

    await useEnvStore.getState().applyPreset(ENV_ID, PRESET_ID)

    expect(applyPresetMock).toHaveBeenCalledWith(ENV_ID, PRESET_ID)
    expect(getEnvironmentsMock).toHaveBeenCalledTimes(1)

    const state = useEnvStore.getState()
    expect(state.environments).toHaveLength(1)
    expect(state.loading).toBe(false)
    expect(state.error).toBeNull()
  })

  it('后端返回失败时抛出后端给的错误信息', async () => {
    applyPresetMock.mockResolvedValue({
      success: false,
      error_message: '预设方案 "preset-fast" 不存在',
    })

    await expect(useEnvStore.getState().applyPreset(ENV_ID, PRESET_ID)).rejects.toThrow(
      '预设方案 "preset-fast" 不存在'
    )

    const state = useEnvStore.getState()
    expect(state.error).toBe('预设方案 "preset-fast" 不存在')
    expect(state.loading).toBe(false)
    // 失败时不应再去刷列表
    expect(getEnvironmentsMock).not.toHaveBeenCalled()
  })

  it('刷新环境列表失败时也抛错', async () => {
    applyPresetMock.mockResolvedValue({ success: true })
    getEnvironmentsMock.mockResolvedValue({ success: false, error_message: 'fetch failed' })

    await expect(useEnvStore.getState().applyPreset(ENV_ID, PRESET_ID)).rejects.toThrow('fetch failed')
  })

  it('不再返回「预设方案功能尚未实现」', async () => {
    applyPresetMock.mockResolvedValue({ success: true })
    getEnvironmentsMock.mockResolvedValue({ success: true, environments: [] })

    await expect(useEnvStore.getState().applyPreset(ENV_ID, PRESET_ID)).resolves.toBeUndefined()
  })
})
