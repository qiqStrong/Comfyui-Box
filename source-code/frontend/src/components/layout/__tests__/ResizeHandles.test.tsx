/**
 * ResizeHandles 四角缩放手柄测试
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, fireEvent } from '@testing-library/react'
import { ResizeHandles } from '@/components/layout/ResizeHandles'
import { bridgeService } from '@/services/bridge'

vi.mock('@/services/bridge', () => ({
  bridgeService: {
    beginWindowResize: vi.fn(),
  },
}))

let mockIsFullscreen = false
vi.mock('@/stores/useFullscreenStore', () => ({
  useFullscreenStore: () => ({ isFullscreen: mockIsFullscreen }),
}))

describe('ResizeHandles', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockIsFullscreen = false
    vi.mocked(bridgeService.beginWindowResize).mockResolvedValue({ success: true })
  })

  it('四角手柄 mousedown 时调用原生缩放入口', () => {
    const { container } = render(<ResizeHandles />)
    const handles = container.querySelectorAll('.resize-handle')
    expect(handles).toHaveLength(4)

    fireEvent.mouseDown(handles[3], { button: 0 })
    expect(bridgeService.beginWindowResize).toHaveBeenCalledWith('bottom-right')

    fireEvent.mouseDown(handles[0], { button: 0 })
    expect(bridgeService.beginWindowResize).toHaveBeenCalledWith('top-left')
  })

  it('非左键不启动缩放', () => {
    const { container } = render(<ResizeHandles />)
    const handles = container.querySelectorAll('.resize-handle')

    fireEvent.mouseDown(handles[1], { button: 2 })

    expect(bridgeService.beginWindowResize).not.toHaveBeenCalled()
  })

  it('全屏时隐藏手柄', () => {
    mockIsFullscreen = true
    const { container } = render(<ResizeHandles />)
    expect(container.querySelectorAll('.resize-handle')).toHaveLength(0)
  })
})
