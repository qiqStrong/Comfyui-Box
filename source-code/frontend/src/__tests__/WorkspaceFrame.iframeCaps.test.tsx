/**
 * 工作台跨源 iframe 能力委派测试
 *
 * 工作台以跨源 iframe 加载 ComfyUI；Chromium 默认把 Permissions Policy 能力限制在
 * iframe 自身来源，allow 漏项会让全屏/自动播放/媒体采集直接抛策略错误（点击无反应）。
 * 这里锁定 allow 清单，防止后续改动漏掉某项能力。
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, waitFor } from '@testing-library/react'
import {
  WorkspaceFrame,
  WORKSPACE_IFRAME_ALLOW,
  WORKSPACE_IFRAME_ALLOW_FEATURES
} from '@/components/workspace/WorkspaceFrame'

const mockSuccess = vi.fn()
const mockError = vi.fn()

vi.mock('@/hooks/useToast', () => ({
  useToast: () => ({
    toastState: { open: false, description: '', variant: 'default', duration: 3000 },
    success: mockSuccess,
    error: mockError,
    closeToast: vi.fn()
  })
}))

const mockSaveImageWithDialog = vi.fn()
const mockOpenHtmlPreview = vi.fn()

beforeEach(() => {
  vi.clearAllMocks()
  ;(window as any).pywebview = {
    api: {
      save_image_with_dialog: mockSaveImageWithDialog,
      open_html_preview: mockOpenHtmlPreview
    }
  }
})

describe('WorkspaceFrame 跨源 iframe 能力委派', () => {
  it('iframe 的 allow 属性应包含受限 API 所需全部能力', () => {
    const { container } = render(<WorkspaceFrame url="http://127.0.0.1:8188" />)
    const iframe = container.querySelector('iframe')
    expect(iframe).not.toBeNull()

    const allow = iframe!.getAttribute('allow') || ''
    const tokens = allow.split(';').map((item) => item.trim()).filter(Boolean)
    const required = [
      'clipboard-read',
      'clipboard-write',
      'downloads',
      'fullscreen',
      'autoplay',
      'picture-in-picture',
      'camera',
      'microphone',
      'display-capture'
    ]
    for (const feature of required) {
      expect(tokens).toContain(feature)
    }
    expect(allow).toBe(WORKSPACE_IFRAME_ALLOW)
    expect(WORKSPACE_IFRAME_ALLOW_FEATURES).toContain('fullscreen')
  })

  it('收到 comfyui-box:open_html 时应调用主窗口 open_html_preview', async () => {
    mockOpenHtmlPreview.mockResolvedValue({ success: true })
    const html = '<body style="margin:0"><img src="data:image/png;base64,AAAA"></body>'

    render(<WorkspaceFrame url="http://127.0.0.1:8188" />)
    window.dispatchEvent(new MessageEvent('message', {
      data: { type: 'comfyui-box:open_html', data: { html } }
    }))

    await waitFor(() => {
      expect(mockOpenHtmlPreview).toHaveBeenCalledWith(html)
    })
    expect(mockError).not.toHaveBeenCalled()
  })

  it('open_html_preview 失败时应提示错误', async () => {
    mockOpenHtmlPreview.mockResolvedValue({ success: false, error: '写入失败' })

    render(<WorkspaceFrame url="http://127.0.0.1:8188" />)
    window.dispatchEvent(new MessageEvent('message', {
      data: { type: 'comfyui-box:open_html', data: { html: '<p>x</p>' } }
    }))

    await waitFor(() => {
      expect(mockError).toHaveBeenCalledWith('写入失败', '系统错误')
    })
  })

  it('空白预览 HTML 应忽略且不调用桥接', () => {
    render(<WorkspaceFrame url="http://127.0.0.1:8188" />)
    window.dispatchEvent(new MessageEvent('message', {
      data: { type: 'comfyui-box:open_html', data: { html: '' } }
    }))
    expect(mockOpenHtmlPreview).not.toHaveBeenCalled()
  })
})
