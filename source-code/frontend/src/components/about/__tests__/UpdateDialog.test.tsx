/**
 * UpdateDialog 测试
 *
 * 关键回归：点「立即下载」不能再走 `await api.download_update()`。
 * 那是阻塞桥接调用，148MB 的包会把界面占住好几分钟。
 * 现在只负责把任务交给后台并关掉弹框，进度交给 UpdateDownloadIndicator。
 */

import { render, screen, act, waitFor } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { useAppUpdateStore } from '@/stores/useAppUpdateStore'
import UpdateDialog from '../UpdateDialog'

const mocks = vi.hoisted(() => ({
  startDownload: vi.fn(),
  applyUpdate: vi.fn(),
  cancelDownload: vi.fn(),
  toastSuccess: vi.fn(),
  downloadUpdate: vi.fn(),
}))

vi.mock('@/hooks/useUpdateDownload', () => ({
  useUpdateDownload: () => ({
    startDownload: mocks.startDownload,
    cancelDownload: mocks.cancelDownload,
    applyUpdate: mocks.applyUpdate,
  }),
}))

vi.mock('@/utils/toast', () => ({
  toast: { success: mocks.toastSuccess, error: vi.fn() },
}))

function seedUpdateInfo() {
  act(() => {
    useAppUpdateStore.getState().setHasUpdate(true, {
      currentVersion: 'V1.0.8',
      latestVersion: 'V1.0.9',
      downloadUrl: 'https://example.com/Comfyui-Box-v1.0.9-win64.zip',
      releaseNotes: '修复了一些问题',
      publishedAt: '2026-12-07T00:00:00Z',
      fileSize: 155 * 1024 * 1024,
      fileHash: 'a'.repeat(64),
    })
  })
}

describe('UpdateDialog', () => {
  beforeEach(() => {
    mocks.startDownload.mockReset()
    mocks.applyUpdate.mockReset()
    mocks.toastSuccess.mockReset()
    mocks.downloadUpdate.mockReset()
    useAppUpdateStore.getState().reset()
    ;(window as any).pywebview = { api: { download_update: mocks.downloadUpdate } }
  })

  afterEach(() => {
    delete (window as any).pywebview
  })

  it('点「立即下载」交给后台并关闭弹框，不调用阻塞的 download_update', async () => {
    mocks.startDownload.mockResolvedValue(true)
    seedUpdateInfo()
    const onOpenChange = vi.fn()

    render(<UpdateDialog open onOpenChange={onOpenChange} currentVersion="V1.0.8" />)

    await act(async () => {
      screen.getByRole('button', { name: /立即下载/ }).click()
    })

    expect(mocks.startDownload).toHaveBeenCalledTimes(1)
    expect(onOpenChange).toHaveBeenCalledWith(false)
    expect(mocks.toastSuccess).toHaveBeenCalledTimes(1)
    expect(mocks.downloadUpdate).not.toHaveBeenCalled()
  })

  it('启动失败时停留在错误屏，不关闭弹框', async () => {
    mocks.startDownload.mockResolvedValue(false)
    seedUpdateInfo()
    const onOpenChange = vi.fn()

    render(<UpdateDialog open onOpenChange={onOpenChange} currentVersion="V1.0.8" />)

    await act(async () => {
      screen.getByRole('button', { name: /立即下载/ }).click()
    })

    await waitFor(() => expect(screen.getByText('更新失败')).toBeInTheDocument())
    expect(onOpenChange).not.toHaveBeenCalledWith(false)
  })

  it('下载已就绪时打开弹框直接展示重启入口', () => {
    seedUpdateInfo()
    act(() => {
      useAppUpdateStore.getState().setDownloadStatus({ state: 'ready', percentage: 100 })
    })

    render(<UpdateDialog open onOpenChange={vi.fn()} currentVersion="V1.0.8" />)

    expect(screen.getByText('更新已准备就绪')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /重启应用以完成更新/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /立即下载/ })).not.toBeInTheDocument()
  })

  it('下载进行中时「立即下载」按钮文案改为下载中', () => {
    seedUpdateInfo()
    act(() => {
      useAppUpdateStore.getState().setDownloadStatus({ state: 'downloading', percentage: 30 })
    })

    render(<UpdateDialog open onOpenChange={vi.fn()} currentVersion="V1.0.8" />)

    expect(screen.getByRole('button', { name: /正在下载更新/ })).toBeInTheDocument()
  })

  it('下载进行中按钮禁用，避免重复触发被后端拒绝', () => {
    seedUpdateInfo()
    act(() => {
      useAppUpdateStore.getState().setDownloadStatus({ state: 'downloading', percentage: 30 })
    })

    render(<UpdateDialog open onOpenChange={vi.fn()} currentVersion="V1.0.8" />)

    const button = screen.getByRole('button', { name: /正在下载更新/ }) as HTMLButtonElement
    expect(button.disabled).toBe(true)
  })

  it('就绪屏不再出现「请稍候」这类自相矛盾的副标题', () => {
    seedUpdateInfo()
    act(() => {
      useAppUpdateStore.getState().setDownloadStatus({ state: 'ready', percentage: 100 })
    })

    render(<UpdateDialog open onOpenChange={vi.fn()} currentVersion="V1.0.8" />)

    expect(screen.queryByText('请稍候...')).not.toBeInTheDocument()
  })

  it('就绪屏点重启调用 apply_update', async () => {
    mocks.applyUpdate.mockResolvedValue(true)
    seedUpdateInfo()
    act(() => {
      useAppUpdateStore.getState().setDownloadStatus({ state: 'ready', percentage: 100 })
    })

    render(<UpdateDialog open onOpenChange={vi.fn()} currentVersion="V1.0.8" />)

    await act(async () => {
      screen.getByRole('button', { name: /重启应用以完成更新/ }).click()
    })

    expect(mocks.applyUpdate).toHaveBeenCalledTimes(1)
  })
})
