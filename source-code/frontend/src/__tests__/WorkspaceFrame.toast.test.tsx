/**
 * WorkspaceFrame Toast 功能测试
 *
 * 组件当前的桥接协议（测试据此编写）：
 * - 消息类型为 `comfyui-box:save_image`，负载在 `data.imageUrl` / `data.filename`
 * - 保存成功后 toast 为 `success(`${basename} 已保存`, '保存成功', { duration: 1000 })`
 * - 保存失败时直接透传后端返回的 `message`（后端已提供中文提示），
 *   标题固定为 t('workspace.saveFailed')；message 缺失时才回退到该文案
 * - `USER_CANCELLED` 静默处理，不弹错误
 * - API 抛异常时提示「调用后端 API 失败，请重试」/「系统错误」
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, waitFor } from '@testing-library/react'
import { WorkspaceFrame } from '@/components/workspace/WorkspaceFrame'

// Mock useToast hook
const mockSuccess = vi.fn()
const mockError = vi.fn()
const mockCloseToast = vi.fn()

vi.mock('@/hooks/useToast', () => ({
  useToast: () => ({
    toastState: {
      open: false,
      description: '',
      variant: 'default',
      duration: 3000
    },
    success: mockSuccess,
    error: mockError,
    closeToast: mockCloseToast
  })
}))

// Mock pywebview API
const mockSaveImageWithDialog = vi.fn()

beforeEach(() => {
  vi.clearAllMocks()

  // 设置 window.pywebview
  ;(window as any).pywebview = {
    api: {
      save_image_with_dialog: mockSaveImageWithDialog
    }
  }
})

const IMAGE_URL = 'http://localhost:8188/view?filename=test.png'

/** 模拟桥接插件发来的图片保存请求 */
function dispatchSaveImage(imageUrl = IMAGE_URL, filename = 'test_image.png') {
  window.dispatchEvent(
    new MessageEvent('message', {
      data: {
        type: 'comfyui-box:save_image',
        data: { imageUrl, filename }
      }
    })
  )
}

describe('WorkspaceFrame Toast 功能', () => {
  it('成功保存时应显示成功提示', async () => {
    mockSaveImageWithDialog.mockResolvedValue({
      success: true,
      saved_path: '/path/to/image.png',
      message: '保存成功'
    })

    render(<WorkspaceFrame url="/comfyui/" />)

    dispatchSaveImage()

    await waitFor(() => {
      expect(mockSaveImageWithDialog).toHaveBeenCalledWith(IMAGE_URL, 'test_image.png')
    })

    await waitFor(() => {
      // 取保存路径的 basename，并带 1 秒的 duration
      expect(mockSuccess).toHaveBeenCalledWith('image.png 已保存', '保存成功', {
        duration: 1000
      })
    })
    expect(mockError).not.toHaveBeenCalled()
  })

  it('用户取消时不应显示错误提示', async () => {
    mockSaveImageWithDialog.mockResolvedValue({
      success: false,
      error_code: 'USER_CANCELLED',
      message: '用户取消'
    })

    render(<WorkspaceFrame url="/comfyui/" />)

    dispatchSaveImage()

    await waitFor(() => {
      expect(mockSaveImageWithDialog).toHaveBeenCalled()
    })

    // 等待一段时间确保没有调用 error
    await new Promise(resolve => setTimeout(resolve, 100))
    expect(mockError).not.toHaveBeenCalled()
    expect(mockSuccess).not.toHaveBeenCalled()
  })

  it('下载失败时应显示后端返回的提示', async () => {
    mockSaveImageWithDialog.mockResolvedValue({
      success: false,
      error_code: 'DOWNLOAD_FAILED',
      message: '下载失败，请重试'
    })

    render(<WorkspaceFrame url="/comfyui/" />)

    dispatchSaveImage()

    await waitFor(() => {
      expect(mockError).toHaveBeenCalledWith('下载失败，请重试', '保存失败')
    })
  })

  it('权限不足时应显示后端返回的提示', async () => {
    mockSaveImageWithDialog.mockResolvedValue({
      success: false,
      error_code: 'PERMISSION_DENIED',
      message: '没有写入权限，请选择其他位置'
    })

    render(<WorkspaceFrame url="/comfyui/" />)

    dispatchSaveImage()

    await waitFor(() => {
      expect(mockError).toHaveBeenCalledWith('没有写入权限，请选择其他位置', '保存失败')
    })
  })

  it('磁盘空间不足时应显示后端返回的提示', async () => {
    mockSaveImageWithDialog.mockResolvedValue({
      success: false,
      error_code: 'DISK_FULL',
      message: '磁盘空间不足'
    })

    render(<WorkspaceFrame url="/comfyui/" />)

    dispatchSaveImage()

    await waitFor(() => {
      expect(mockError).toHaveBeenCalledWith('磁盘空间不足', '保存失败')
    })
  })

  it('后端未返回 message 时应回退到通用失败文案', async () => {
    mockSaveImageWithDialog.mockResolvedValue({
      success: false,
      error_code: 'UNKNOWN_ERROR'
    })

    render(<WorkspaceFrame url="/comfyui/" />)

    dispatchSaveImage()

    await waitFor(() => {
      expect(mockError).toHaveBeenCalledWith('保存失败', '保存失败')
    })
  })

  it('API 调用失败时应显示系统错误提示', async () => {
    mockSaveImageWithDialog.mockRejectedValue(new Error('API 调用失败'))

    render(<WorkspaceFrame url="/comfyui/" />)

    dispatchSaveImage()

    await waitFor(() => {
      expect(mockError).toHaveBeenCalledWith('调用后端 API 失败，请重试', '系统错误')
    })
  })

  it('缺少 imageUrl 或 filename 的消息应被忽略', async () => {
    render(<WorkspaceFrame url="/comfyui/" />)

    window.dispatchEvent(
      new MessageEvent('message', {
        data: { type: 'comfyui-box:save_image', data: { imageUrl: IMAGE_URL } }
      })
    )
    window.dispatchEvent(
      new MessageEvent('message', {
        data: { type: 'comfyui-box:save_image', data: { filename: 'a.png' } }
      })
    )

    await new Promise(resolve => setTimeout(resolve, 50))
    expect(mockSaveImageWithDialog).not.toHaveBeenCalled()
    expect(mockError).not.toHaveBeenCalled()
  })
})
