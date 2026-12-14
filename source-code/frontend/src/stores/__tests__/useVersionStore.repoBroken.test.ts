/**
 * useVersionStore 对 repo_broken 的处理
 *
 * 对应缺陷（用户报「升到 1.0.13 还是不能更新」）：
 * ComfyUI 仓库的 refs/heads/main 内容为空，git 对所有 fetch 直接 fatal，
 * 但界面报「网络连接失败」，用户一直在查网络和代理。
 * 后端现在返回 error_type=repo_broken，前端必须给出与网络错误完全不同的
 * 引导，且不能靠猜文案。
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'

const getVersionsMock = vi.fn()

vi.mock('@/services/versionApi', () => ({
  getVersions: (...args: unknown[]) => getVersionsMock(...args),
  getCurrentVersion: vi.fn().mockResolvedValue(null),
  getRemoteInfo: vi.fn().mockResolvedValue(null),
  getBranches: vi.fn().mockResolvedValue(null),
  fixGitOwnership: vi.fn().mockResolvedValue({ success: true }),
}))

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

vi.mock('../useEnvStore', () => ({
  useEnvStore: { getState: () => ({ currentEnvironmentId: 'env-1' }) },
}))

import { useVersionStore } from '../useVersionStore'

describe('useVersionStore.fetchVersions - repo_broken', () => {
  beforeEach(() => {
    getVersionsMock.mockReset()
    useVersionStore.setState({
      versions: { stable: [], dev: [] },
      loading: false,
      error: null,
      errorType: null,
      gitOwnershipError: false,
      cache: { timestamp: 0, duration: 0 },
    })
  })

  it('仓库损坏时保留后端给的错误类型，而不是归为网络错误', async () => {
    getVersionsMock.mockResolvedValue({
      versions: [],
      hasMore: false,
      errorType: 'repo_broken',
      error: 'ComfyUI 仓库的 Git 引用已损坏，与网络无关',
    })

    await useVersionStore.getState().fetchVersions('stable', 1, true)

    const state = useVersionStore.getState()
    expect(state.errorType).toBe('repo_broken')
    expect(state.error).toContain('引用已损坏')
    expect(state.versions.stable).toEqual([])
    expect(state.gitOwnershipError).toBe(false)
  })

  it('仓库损坏时错误文案不含「网络」，避免误导用户去查代理', async () => {
    getVersionsMock.mockResolvedValue({
      versions: [],
      hasMore: false,
      errorType: 'repo_broken',
      error: 'ComfyUI 仓库的 Git 引用已损坏，与网络无关',
    })

    await useVersionStore.getState().fetchVersions('dev', 1, true)

    const { error } = useVersionStore.getState()
    expect(error).not.toContain('网络连接失败')
  })

  it('成功拉取后清掉上一次的错误类型', async () => {
    useVersionStore.setState({ errorType: 'repo_broken', error: '旧错误' })
    getVersionsMock.mockResolvedValue({
      versions: [{ id: 'abc1234', tag: 'v0.44.0', type: 'stable' }],
      hasMore: false,
    })

    await useVersionStore.getState().fetchVersions('stable', 1, true)

    const state = useVersionStore.getState()
    expect(state.errorType).toBeNull()
    expect(state.error).toBeNull()
  })
})
