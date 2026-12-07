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

describe('useAppUpdateStore 后台下载状态', () => {
  beforeEach(() => {
    useAppUpdateStore.getState().reset()
  })

  it('setDownloadStatus 写入进度与速度', () => {
    useAppUpdateStore.getState().setDownloadStatus({
      state: 'downloading',
      downloaded: 1024,
      total: 4096,
      percentage: 25,
      speed_bps: 2048,
      eta_seconds: 3,
    })

    const state = useAppUpdateStore.getState()
    expect(state.downloadState).toBe('downloading')
    expect(state.downloadProgress).toEqual({
      downloaded: 1024,
      total: 4096,
      percentage: 25,
      speedBps: 2048,
      etaSeconds: 3,
    })
  })

  it('未知状态收敛为 idle，避免界面渲染出空白', () => {
    useAppUpdateStore.getState().setDownloadStatus({ state: 'something-new' })
    expect(useAppUpdateStore.getState().downloadState).toBe('idle')
  })

  it('关掉进度面板后，新一次下载会重新打开面板', () => {
    useAppUpdateStore.getState().setDownloadStatus({ state: 'downloading' })
    useAppUpdateStore.getState().dismissDownloadPanel()
    expect(useAppUpdateStore.getState().isDownloadPanelDismissed).toBe(true)

    // 同一轮下载内的进度更新不应把面板弹回来（用户刚关掉）
    useAppUpdateStore.getState().setDownloadStatus({ state: 'downloading', percentage: 40 })
    expect(useAppUpdateStore.getState().isDownloadPanelDismissed).toBe(true)

    // 新一轮下载（经过 idle）必须重新展示，否则用户永远看不到进度
    useAppUpdateStore.getState().setDownloadStatus({ state: 'idle' })
    useAppUpdateStore.getState().setDownloadStatus({ state: 'downloading' })
    expect(useAppUpdateStore.getState().isDownloadPanelDismissed).toBe(false)
  })

  it('终态不会重置面板关闭标记', () => {
    useAppUpdateStore.getState().setDownloadStatus({ state: 'downloading' })
    useAppUpdateStore.getState().dismissDownloadPanel()

    useAppUpdateStore.getState().setDownloadStatus({ state: 'ready', percentage: 100 })
    expect(useAppUpdateStore.getState().isDownloadPanelDismissed).toBe(true)
  })

  it('resetDownload 清空下载相关字段', () => {
    useAppUpdateStore.getState().setDownloadStatus({
      state: 'error',
      percentage: 60,
      error: '网络中断',
    })
    useAppUpdateStore.getState().dismissDownloadPanel()

    useAppUpdateStore.getState().resetDownload()

    const state = useAppUpdateStore.getState()
    expect(state.downloadState).toBe('idle')
    expect(state.downloadError).toBeNull()
    expect(state.downloadProgress.percentage).toBe(0)
    expect(state.isDownloadPanelDismissed).toBe(false)
  })
})
