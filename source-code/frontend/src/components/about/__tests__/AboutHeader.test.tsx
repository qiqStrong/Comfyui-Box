/**
 * AboutHeader「检查更新」按钮测试
 *
 * 锁定三条行为：
 * 1. 点击必须走应用内 checkForUpdate，不能直接跳 GitHub
 * 2. 三种结果（update / uptodate / error）都有正确反馈
 * 3. 取消弹框后再次手动检查仍能弹出 —— 曾经用布尔 ref 做「只自动弹一次」的守卫，
 *    把手动点击也一起挡掉了，表现是「取消后再点没反应，但角标还亮着」
 */

import { render, screen, fireEvent, waitFor, act } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import AboutHeader from '../AboutHeader'

const mocks = vi.hoisted(() => ({
  checkForUpdate: vi.fn(),
  isChecking: false,
  toastSuccess: vi.fn(),
  toastError: vi.fn(),
  markAsViewed: vi.fn(),
  windowOpen: vi.fn(),
  storeState: {
    hasUpdate: false,
    hasViewed: false,
    updateInfo: null as { latestVersion: string } | null,
  },
  dialogProps: vi.fn(),
}))

vi.mock('@/hooks/useAutoUpdateCheck', () => ({
  useAutoUpdateCheck: () => ({
    checkForUpdate: mocks.checkForUpdate,
    isChecking: mocks.isChecking,
  }),
}))

vi.mock('@/stores/useAppUpdateStore', () => ({
  useAppUpdateStore: () => ({
    hasUpdate: mocks.storeState.hasUpdate,
    hasViewed: mocks.storeState.hasViewed,
    updateInfo: mocks.storeState.updateInfo,
    markAsViewed: mocks.markAsViewed,
  }),
}))

vi.mock('@/utils/toast', () => ({
  toast: { success: mocks.toastSuccess, error: mocks.toastError },
}))

vi.mock('../UpdateDialog', () => ({
  UpdateDialog: (props: { open: boolean; onOpenChange: (open: boolean) => void }) => {
    mocks.dialogProps(props)
    return null
  },
}))

const checkButton = () =>
  screen.getByRole('button', { name: /检查更新|Check for Updates|正在检查|Checking for updates/ })

/** 取 UpdateDialog 最后一次收到的 open */
const lastOpen = () => mocks.dialogProps.mock.calls.at(-1)?.[0]?.open
/** 取 UpdateDialog 最后一次收到的 onOpenChange */
const lastOnOpenChange = () => mocks.dialogProps.mock.calls.at(-1)?.[0]?.onOpenChange

describe('AboutHeader 检查更新按钮', () => {
  beforeEach(() => {
    mocks.isChecking = false
    mocks.checkForUpdate.mockReset()
    mocks.toastSuccess.mockReset()
    mocks.toastError.mockReset()
    mocks.markAsViewed.mockReset()
    mocks.windowOpen.mockReset()
    mocks.dialogProps.mockReset()
    mocks.storeState = { hasUpdate: false, hasViewed: false, updateInfo: null }
    vi.spyOn(window, 'open').mockImplementation(mocks.windowOpen)
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('点击后调用应用内检查 API，不直接跳转 GitHub', async () => {
    mocks.checkForUpdate.mockResolvedValue({ status: 'update' })
    render(<AboutHeader version="V1.0.3" />)

    fireEvent.click(checkButton())

    await waitFor(() => expect(mocks.checkForUpdate).toHaveBeenCalledTimes(1))
    expect(mocks.windowOpen).not.toHaveBeenCalled()
  })

  it('已是最新时给出明确提示，不跳转 GitHub', async () => {
    mocks.checkForUpdate.mockResolvedValue({ status: 'uptodate' })
    render(<AboutHeader version="V1.0.3" />)

    fireEvent.click(checkButton())

    await waitFor(() => expect(mocks.toastSuccess).toHaveBeenCalledTimes(1))
    expect(mocks.toastError).not.toHaveBeenCalled()
    expect(mocks.windowOpen).not.toHaveBeenCalled()
  })

  it('检查失败时提示错误，GitHub 仅作为用户主动点击的兜底入口', async () => {
    mocks.checkForUpdate.mockResolvedValue({ status: 'error', error: '无法获取版本信息' })
    render(<AboutHeader version="V1.0.3" />)

    fireEvent.click(checkButton())

    await waitFor(() => expect(mocks.toastError).toHaveBeenCalledTimes(1))
    expect(mocks.windowOpen).not.toHaveBeenCalled()

    const options = mocks.toastError.mock.calls[0][1]
    expect(options?.action?.label).toBeTruthy()
    expect(typeof options?.action?.onClick).toBe('function')

    options.action.onClick()
    expect(mocks.windowOpen).toHaveBeenCalledWith(
      expect.stringContaining('github.com/qiqStrong/Comfyui-Box'),
      '_blank',
      'noopener,noreferrer'
    )
  })

  it('检查中按钮禁用并显示检查中状态', () => {
    mocks.isChecking = true
    render(<AboutHeader version="V1.0.3" />)

    const button = checkButton() as HTMLButtonElement
    expect(button.disabled).toBe(true)
  })

  it('手动检查发现新版本时弹出更新弹框', async () => {
    mocks.checkForUpdate.mockResolvedValue({ status: 'update' })
    render(<AboutHeader version="V1.0.3" />)

    fireEvent.click(checkButton())

    await waitFor(() => expect(lastOpen()).toBe(true))
  })

  it('取消弹框后再次点击检查更新仍能弹出（回归：布尔守卫锁死）', async () => {
    // 模拟启动时已发现新版本并自动弹出过一次
    mocks.storeState = {
      hasUpdate: true,
      hasViewed: false,
      updateInfo: { latestVersion: 'V1.0.7' },
    }
    mocks.checkForUpdate.mockResolvedValue({ status: 'update' })
    render(<AboutHeader version="V1.0.6" />)

    await waitFor(() => expect(lastOpen()).toBe(true))

    // 用户取消
    act(() => lastOnOpenChange()(false))
    await waitFor(() => expect(lastOpen()).toBe(false))
    expect(mocks.markAsViewed).toHaveBeenCalledTimes(1)

    // 再次手动检查：仍须弹出
    fireEvent.click(checkButton())
    await waitFor(() => expect(lastOpen()).toBe(true))
  })

  it('同一版本已自动弹过且未查看时，不重复自动弹出', async () => {
    mocks.storeState = {
      hasUpdate: true,
      hasViewed: false,
      updateInfo: { latestVersion: 'V1.0.7' },
    }
    const { rerender } = render(<AboutHeader version="V1.0.6" />)
    await waitFor(() => expect(lastOpen()).toBe(true))

    act(() => lastOnOpenChange()(false))
    const callCountAfterClose = mocks.dialogProps.mock.calls.length

    // 重渲染不应再自动弹（版本号守卫）
    rerender(<AboutHeader version="V1.0.6" />)
    expect(lastOpen()).toBe(false)
    expect(mocks.dialogProps.mock.calls.length).toBeGreaterThanOrEqual(callCountAfterClose)
  })
})
