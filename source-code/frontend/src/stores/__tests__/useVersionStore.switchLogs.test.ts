/**
 * useVersionStore.executeSwitchVersion - 切换日志
 *
 * 需求（2026-12-16）：弹窗日志框显示版本切换各阶段日志 + 依赖安装日志文件内容（不新建日志文件）。
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'

const checkProcessStatusMock = vi.fn()
const switchVersionMock = vi.fn()
const updateDependenciesMock = vi.fn()
const getDependencyUpdateLogMock = vi.fn()
const restartProcessMock = vi.fn()
const fetchEnvironmentsMock = vi.fn()

vi.mock('@/services/versionApi', () => ({
  checkProcessStatus: (...args: unknown[]) => checkProcessStatusMock(...args),
  switchVersion: (...args: unknown[]) => switchVersionMock(...args),
  updateDependencies: (...args: unknown[]) => updateDependenciesMock(...args),
  getDependencyUpdateLog: (...args: unknown[]) => getDependencyUpdateLogMock(...args),
  restartProcess: (...args: unknown[]) => restartProcessMock(...args),
  rollbackVersion: vi.fn().mockResolvedValue({ success: true, message: 'ok' }),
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

function prepareState(needDependencyUpdate: boolean) {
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
      logs: [],
    },
  })
  checkProcessStatusMock.mockResolvedValue({ isRunning: false, hasTask: false })
  switchVersionMock.mockResolvedValue({
    success: true,
    needDependencyUpdate,
    message: '版本切换成功',
  })
}

describe('useVersionStore.executeSwitchVersion - 切换日志', () => {
  beforeEach(() => {
    checkProcessStatusMock.mockReset()
    switchVersionMock.mockReset()
    updateDependenciesMock.mockReset()
    getDependencyUpdateLogMock.mockReset()
    restartProcessMock.mockReset()
    fetchEnvironmentsMock.mockReset()
  })

  it('跳过依赖安装时仍记录各阶段日志', async () => {
    prepareState(false)

    await useVersionStore.getState().executeSwitchVersion()

    const logs = useVersionStore.getState().switchProgress.logs ?? []
    expect(logs.length).toBeGreaterThan(0)
    expect(logs.some((l) => l.includes('开始切换版本'))).toBe(true)
    expect(logs.some((l) => l.includes('Git 切换成功'))).toBe(true)
    expect(logs.some((l) => l.includes('跳过依赖安装'))).toBe(true)
    expect(logs.some((l) => l.includes('版本切换完成'))).toBe(true)
  })

  it('依赖安装时追加已有日志文件的内容，且不重复追加同一行', async () => {
    prepareState(true)
    const logContent = '=== ComfyUI 依赖更新日志 ===\nCollecting torch\nInstalling numpy\n'
    getDependencyUpdateLogMock.mockResolvedValue({
      success: true,
      content: logContent,
      logFile: 'requirements_log_x.log',
    })
    updateDependenciesMock.mockResolvedValue({
      success: true,
      message: '依赖更新成功',
      logFile: 'requirements_log_x.log',
    })

    await useVersionStore.getState().executeSwitchVersion()

    const logs = useVersionStore.getState().switchProgress.logs ?? []
    expect(logs).toContain('Collecting torch')
    expect(logs).toContain('Installing numpy')
    // 文件头只出现一次，说明不会重复追加
    expect(logs.filter((l) => l.includes('ComfyUI 依赖更新日志')).length).toBe(1)
    expect(logs.some((l) => l.includes('依赖安装成功'))).toBe(true)
  })
})
