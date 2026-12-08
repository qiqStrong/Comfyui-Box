/**
 * useVersionStore 对 fetch_failed 的处理
 *
 * 对应缺陷：后端 fetch 失败时若退回本地 git tag -l，用户会看到几个月前的
 * 版本列表还以为是最新版。后端现在返回 error_type=fetch_failed，前端必须
 * 清空列表并提示网络错误，而不是把旧数据当结果渲染。
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'

const getVersionsMock = vi.fn()

vi.mock('@/services/versionApi', () => ({
  getVersions: (...args: unknown[]) => getVersionsMock(...args),
  getCurrentVersion: vi.fn().mockResolvedValue({ success: false }),
  getRemoteInfo: vi.fn().mockResolvedValue({ success: false }),
  getBranches: vi.fn().mockResolvedValue({ success: false }),
  fixGitOwnership: vi.fn().mockResolvedValue({ success: true }),
}))

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

vi.mock('../useEnvStore', () => ({
  useEnvStore: { getState: () => ({ currentEnvironmentId: 'env-1' }) },
}))

import { useVersionStore } from '../useVersionStore'

describe('useVersionStore.fetchVersions - fetch_failed', () => {
  beforeEach(() => {
    getVersionsMock.mockReset()
    useVersionStore.setState({
      versions: { stable: [], dev: [] },
      loading: false,
      error: null,
      gitOwnershipError: false,
      cache: { timestamp: 0, duration: 0 },
    })
  })

  it('拉取远端失败时清空列表并提示网络错误', async () => {
    getVersionsMock.mockResolvedValue({
      versions: [],
      hasMore: false,
      errorType: 'fetch_failed',
      error: 'Git 命令执行超时（180 秒）',
    })

    await useVersionStore.getState().fetchVersions('stable', 1, true)

    const state = useVersionStore.getState()
    expect(state.versions.stable).toEqual([])
    expect(state.error).toContain('网络连接失败')
    expect(state.error).toContain('Git 命令执行超时')
    expect(state.gitOwnershipError).toBe(false)
  })

  it('错误文案包含「网络」以便页面识别为网络类错误', async () => {
    getVersionsMock.mockResolvedValue({
      versions: [],
      hasMore: false,
      errorType: 'fetch_failed',
      error: '连接被重置',
    })

    await useVersionStore.getState().fetchVersions('dev', 1, true)

    const { error } = useVersionStore.getState()
    expect(error).toMatch(/网络|连接/)
  })
})
