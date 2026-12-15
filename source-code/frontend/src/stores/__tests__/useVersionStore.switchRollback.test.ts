/**
 * useVersionStore.executeSwitchVersion - 依赖安装失败后的回退
 *
 * 对应缺陷（2026-12-15 用户报「更新没成功却显示到了新版」）：
 * 依赖安装失败时后端已经自己把 Git 回退并同步了环境版本信息，
 * 前端必须认 rolledBack 标记，不能因为 originalCommit 为空就停在"新版"状态，
 * 也不能再重复调一次 rollback。
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'

const checkProcessStatusMock = vi.fn()
const switchVersionMock = vi.fn()
const updateDependenciesMock = vi.fn()
const rollbackVersionMock = vi.fn()
const restartProcessMock = vi.fn()
const fetchEnvironmentsMock = vi.fn()

vi.mock('@/services/versionApi', () => ({
  checkProcessStatus: (...args: unknown[]) => checkProcessStatusMock(...args),
  switchVersion: (...args: unknown[]) => switchVersionMock(...args),
  updateDependencies: (...args: unknown[]) => updateDependenciesMock(...args),
  rollbackVersion: (...args: unknown[]) => rollbackVersionMock(...args),
  restartProcess: (...args: unknown[]) => restartProcessMock(...args),
  getVersions: vi.fn().mockResolvedValue({ versions: [], hasMore: false }),
  getCurrentVersion: vi.fn().mockResolvedValue(null),
  getRemoteInfo: vi.fn().mockResolvedValue(null),
  getBranches: vi.fn().mockResolvedValue(null),
  fixGitOwnership: vi.fn().mockResolvedValue({ success: true }),
}))

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

vi.mock('../useEnvStore', () => ({
  useEnvStore: {
    getState: () => ({
      currentEnvironmentId: 'env-1',
      fetchEnvironments: fetchEnvironmentsMock,
    }),
  },
}))

import { useVersionStore } from '../useVersionStore'

const oldVersion = { id: 'oldcommit', tag: 'v0.48.2', type: 'stable' } as any
const newVersion = { id: 'newcommit', tag: 'v0.49.0', type: 'stable' } as any

function prepareState(originalCommit: string | undefined) {
  useVersionStore.setState({
    currentVersion: oldVersion,
    switchingVersion: newVersion,
    showSwitchCard: true,
    switchProgress: {
      currentStep: 'idle',
      steps: {
        git: { status: 'pending', message: '' },
        dependencyCheck: { status: 'pending', message: '' },
        dependencyInstall: { status: 'pending', message: '' },
        restart: { status: 'pending', message: '' },
      },
      success: null,
      message: '',
    },
  })
  checkProcessStatusMock.mockResolvedValue({ isRunning: false, hasTask: false })
  switchVersionMock.mockResolvedValue({
    success: true,
    needDependencyUpdate: true,
    message: '版本切换成功',
    originalCommit,
  })
}

describe('useVersionStore.executeSwitchVersion - 依赖安装失败', () => {
  beforeEach(() => {
    checkProcessStatusMock.mockReset()
    switchVersionMock.mockReset()
    updateDependenciesMock.mockReset()
    rollbackVersionMock.mockReset()
    restartProcessMock.mockReset()
    fetchEnvironmentsMock.mockReset()
  })

  it('后端已自动回退时不再重复调 rollback，并恢复原版本显示', async () => {
    prepareState(undefined)
    updateDependenciesMock.mockResolvedValue({
      success: false,
      message: '依赖更新失败',
      logFile: 'req.log',
      rolledBack: true,
      rollbackMessage: '版本已自动回退到切换前的状态',
    })

    await useVersionStore.getState().executeSwitchVersion()

    const state = useVersionStore.getState()
    expect(rollbackVersionMock).not.toHaveBeenCalled()
    expect(state.switchProgress.success).toBe(false)
    expect(state.switchProgress.message).toContain('已自动回退')
    expect(state.currentVersion).toEqual(oldVersion)
    expect(fetchEnvironmentsMock).toHaveBeenCalledWith(true)
  })

  it('后端未回退但前端有 originalCommit 时，前端兜底回退', async () => {
    prepareState('oldcommit')
    updateDependenciesMock.mockResolvedValue({ success: false, message: '依赖更新失败' })
    rollbackVersionMock.mockResolvedValue({ success: true, message: '回退成功' })

    await useVersionStore.getState().executeSwitchVersion()

    expect(rollbackVersionMock).toHaveBeenCalledWith('oldcommit')
    expect(useVersionStore.getState().currentVersion).toEqual(oldVersion)
  })

  it('既然后端没回退前端也没有 originalCommit，明确提示无法自动回退', async () => {
    prepareState(undefined)
    updateDependenciesMock.mockResolvedValue({ success: false, message: '依赖更新失败' })

    await useVersionStore.getState().executeSwitchVersion()

    const state = useVersionStore.getState()
    expect(rollbackVersionMock).not.toHaveBeenCalled()
    expect(state.switchProgress.success).toBe(false)
    expect(state.switchProgress.message).toContain('无法自动回退')
  })
})
