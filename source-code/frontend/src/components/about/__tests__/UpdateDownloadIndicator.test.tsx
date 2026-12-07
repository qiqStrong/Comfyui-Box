/**
 * UpdateDownloadIndicator 测试
 *
 * 这个组件承载了整个「后台下载」的用户可见部分，锁定以下行为：
 * 1. 下载中展示百分比、速度、剩余时间，且取消按钮走 cancel_download
 * 2. 轮询到 ready 后展示重启入口
 * 3. ComfyUI 正在运行时不自动重启（避免打断生成任务）
 * 4. 没有 ComfyUI 在跑时倒计时结束自动重启安装
 * 5. 用户关掉面板后不再打扰
 */

import { render, screen, act, waitFor } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { useAppUpdateStore } from '@/stores/useAppUpdateStore'
import UpdateDownloadIndicator from '../UpdateDownloadIndicator'

const mocks = vi.hoisted(() => ({
  startDownload: vi.fn(),
  cancelDownload: vi.fn(),
  applyUpdate: vi.fn(),
  isRunning: false,
  getDownloadStatus: vi.fn(),
}))

vi.mock('@/hooks/useUpdateDownload', () => ({
  useUpdateDownload: () => ({
    startDownload: mocks.startDownload,
    cancelDownload: mocks.cancelDownload,
    applyUpdate: mocks.applyUpdate,
  }),
}))

vi.mock('@/stores/useProcessStore', () => ({
  useProcessStore: (selector: (state: unknown) => unknown) =>
    selector({ status: { isRunning: mocks.isRunning } }),
}))

function setDownloading(overrides: Record<string, unknown> = {}) {
  act(() => {
    useAppUpdateStore.getState().setDownloadStatus({
      state: 'downloading',
      downloaded: 50 * 1024 * 1024,
      total: 100 * 1024 * 1024,
      percentage: 50,
      speed_bps: 2 * 1024 * 1024,
      eta_seconds: 25,
      ...overrides,
    })
  })
}

/** 逐秒推进假时钟，让倒计时 effect 里的 setTimeout 有机会逐次重排 */
async function advanceSeconds(seconds: number) {
  for (let index = 0; index < seconds; index += 1) {
    await act(async () => {
      vi.advanceTimersByTime(1000)
    })
  }
}

describe('UpdateDownloadIndicator', () => {
  beforeEach(() => {
    mocks.isRunning = false
    mocks.startDownload.mockReset()
    mocks.cancelDownload.mockReset()
    mocks.applyUpdate.mockReset()
    mocks.getDownloadStatus.mockReset()
    useAppUpdateStore.getState().reset()
    ;(window as any).pywebview = { api: { get_download_status: mocks.getDownloadStatus } }
  })

  afterEach(() => {
    vi.useRealTimers()
    delete (window as any).pywebview
  })

  it('下载中展示百分比、速度与剩余时间', () => {
    setDownloading()
    render(<UpdateDownloadIndicator />)

    expect(screen.getByText('正在后台下载更新')).toBeInTheDocument()
    expect(screen.getByText('50%')).toBeInTheDocument()
    expect(screen.getByText(/50\.0 MB \/ 100\.0 MB/)).toBeInTheDocument()
    expect(screen.getByText(/2\.0 MB\/s/)).toBeInTheDocument()
    expect(screen.getByText(/剩余 25s/)).toBeInTheDocument()
  })

  it('点击取消调用 cancel_download', async () => {
    setDownloading()
    render(<UpdateDownloadIndicator />)

    await act(async () => {
      screen.getByRole('button', { name: '取消下载' }).click()
    })

    expect(mocks.cancelDownload).toHaveBeenCalledTimes(1)
  })

  it('轮询到 ready 后展示重启入口', async () => {
    setDownloading()
    mocks.getDownloadStatus.mockResolvedValue({
      success: true,
      state: 'ready',
      downloaded: 100 * 1024 * 1024,
      total: 100 * 1024 * 1024,
      percentage: 100,
      speed_bps: 0,
      eta_seconds: null,
      error: null,
    })

    render(<UpdateDownloadIndicator />)

    await waitFor(() => expect(screen.getByText('更新已就绪')).toBeInTheDocument(), {
      timeout: 3000,
    })
    expect(screen.getByRole('button', { name: /立即重启更新/ })).toBeInTheDocument()
  })

  it('ComfyUI 正在运行时暂停自动重启', async () => {
    vi.useFakeTimers()
    mocks.isRunning = true

    act(() => {
      useAppUpdateStore.getState().setDownloadStatus({ state: 'ready', percentage: 100 })
    })
    render(<UpdateDownloadIndicator />)

    expect(screen.getByText('ComfyUI 正在运行，已暂停自动重启')).toBeInTheDocument()

    await advanceSeconds(20)

    expect(mocks.applyUpdate).not.toHaveBeenCalled()
  })

  it('无 ComfyUI 运行时倒计时结束自动重启', async () => {
    vi.useFakeTimers()
    mocks.isRunning = false
    mocks.applyUpdate.mockResolvedValue(true)

    act(() => {
      useAppUpdateStore.getState().setDownloadStatus({ state: 'ready', percentage: 100 })
    })
    render(<UpdateDownloadIndicator />)

    expect(screen.getByText(/10 秒后自动重启安装/)).toBeInTheDocument()

    // 倒计时每秒重排一个 setTimeout，一次性推进 11 秒只会触发第一个定时器
    // （后续定时器在 effect 里按「当前假时间 + 1s」重新排），所以必须逐秒推进
    await advanceSeconds(11)

    expect(mocks.applyUpdate).toHaveBeenCalledTimes(1)
  })

  it('倒计时中点「稍后」可以取消自动重启', async () => {
    vi.useFakeTimers()
    mocks.isRunning = false
    mocks.applyUpdate.mockResolvedValue(true)

    act(() => {
      useAppUpdateStore.getState().setDownloadStatus({ state: 'ready', percentage: 100 })
    })
    render(<UpdateDownloadIndicator />)

    act(() => {
      screen.getByRole('button', { name: '稍后' }).click()
    })

    await advanceSeconds(20)

    expect(mocks.applyUpdate).not.toHaveBeenCalled()
  })

  it('自动重启失败时给出明确提示，不停在「0 秒后自动重启安装」', async () => {
    vi.useFakeTimers()
    mocks.isRunning = false
    // apply_update 失败（更新器 exe 缺失、目录无权限）时进程不会退出
    mocks.applyUpdate.mockResolvedValue(false)

    act(() => {
      useAppUpdateStore.getState().setDownloadStatus({ state: 'ready', percentage: 100 })
    })
    render(<UpdateDownloadIndicator />)

    await advanceSeconds(11)

    expect(mocks.applyUpdate).toHaveBeenCalledTimes(1)
    expect(screen.getByText('自动重启失败，请手动点击重启')).toBeInTheDocument()
    expect(screen.queryByText(/0 秒后自动重启安装/)).not.toBeInTheDocument()
  })

  it('下载失败时展示错误并可重试', async () => {
    mocks.startDownload.mockResolvedValue(true)

    act(() => {
      useAppUpdateStore.getState().setDownloadStatus({
        state: 'error',
        percentage: 40,
        error: '网络连接失败',
      })
    })
    render(<UpdateDownloadIndicator />)

    expect(screen.getByText('网络连接失败')).toBeInTheDocument()

    await act(async () => {
      screen.getByRole('button', { name: '重试' }).click()
    })

    expect(mocks.startDownload).toHaveBeenCalledTimes(1)
  })

  it('用户关掉面板后不再渲染', () => {
    setDownloading()
    act(() => {
      useAppUpdateStore.getState().dismissDownloadPanel()
    })

    const { container } = render(<UpdateDownloadIndicator />)
    expect(container).toBeEmptyDOMElement()
  })

  it('idle 状态不渲染任何内容', () => {
    const { container } = render(<UpdateDownloadIndicator />)
    expect(container).toBeEmptyDOMElement()
  })
})
