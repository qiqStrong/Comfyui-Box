/**
 * useAppUpdateStore 回归测试
 *
 * 背景：setHasUpdate 曾无条件把 hasViewed 重置为 false。
 * 结果是用户取消更新弹框后，10 分钟一次的定时检查又把角标点亮，
 * 而自动弹框已被「只弹一次」的守卫挡住，用户只能看到一个点不掉的提示。
 */

import { describe, it, expect, beforeEach } from 'vitest'
import { useAppUpdateStore } from '../useAppUpdateStore'
import type { UpdateInfo } from '../useAppUpdateStore'

const makeInfo = (latestVersion: string): UpdateInfo => ({
  currentVersion: 'V1.0.6',
  latestVersion,
  downloadUrl: 'https://example.com/pkg.zip',
  releaseNotes: 'notes',
  publishedAt: '2026-12-07T00:00:00Z',
  fileSize: 1024,
})

describe('useAppUpdateStore.setHasUpdate', () => {
  beforeEach(() => {
    useAppUpdateStore.getState().reset()
  })

  it('首次发现新版本时重置 hasViewed', () => {
    useAppUpdateStore.getState().markAsViewed()
    expect(useAppUpdateStore.getState().hasViewed).toBe(true)

    useAppUpdateStore.getState().setHasUpdate(true, makeInfo('V1.0.7'))

    expect(useAppUpdateStore.getState().hasViewed).toBe(false)
    expect(useAppUpdateStore.getState().hasUpdate).toBe(true)
  })

  it('同一版本重复发现时保留 hasViewed，避免角标周期性复活', () => {
    useAppUpdateStore.getState().setHasUpdate(true, makeInfo('V1.0.7'))
    useAppUpdateStore.getState().markAsViewed()

    // 模拟 10 分钟后的定时轮询再次发现同一个版本
    useAppUpdateStore.getState().setHasUpdate(true, makeInfo('V1.0.7'))

    expect(useAppUpdateStore.getState().hasViewed).toBe(true)
    expect(useAppUpdateStore.getState().hasUpdate).toBe(true)
  })

  it('出现更新的版本号时重新提醒', () => {
    useAppUpdateStore.getState().setHasUpdate(true, makeInfo('V1.0.7'))
    useAppUpdateStore.getState().markAsViewed()

    useAppUpdateStore.getState().setHasUpdate(true, makeInfo('V1.0.8'))

    expect(useAppUpdateStore.getState().hasViewed).toBe(false)
  })

  it('没有更新时清空 hasViewed', () => {
    useAppUpdateStore.getState().setHasUpdate(true, makeInfo('V1.0.7'))
    useAppUpdateStore.getState().markAsViewed()

    useAppUpdateStore.getState().setHasUpdate(false, null)

    expect(useAppUpdateStore.getState().hasUpdate).toBe(false)
    expect(useAppUpdateStore.getState().hasViewed).toBe(false)
    expect(useAppUpdateStore.getState().updateInfo).toBeNull()
  })
})
