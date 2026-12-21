/**
 * 测试标题栏最大化功能
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { TitleBar } from '@/components/layout/TitleBar'
import { bridgeService } from '@/services/bridge'

// Mock bridge service
vi.mock('@/services/bridge', () => ({
  bridgeService: {
    minimizeApp: vi.fn(),
    maximizeApp: vi.fn(),
    isMaximized: vi.fn(),
    toggleFullscreen: vi.fn(),
    isFullscreen: vi.fn(),
    closeApp: vi.fn(),
    stopComfyUI: vi.fn(),
    beginWindowDrag: vi.fn(),
  }
}))

// Mock other dependencies
// i18n 由 src/test/setup.ts 统一初始化（zh-CN），这里不再 mock react-i18next，
// 否则断言用的中文 aria-label 会退化成 key
vi.mock('@/stores/useProcessStore', () => ({
  useProcessStore: () => ({
    status: { isRunning: false },
    isStarting: false,
    loadComfyUIStatus: vi.fn(),
    setStarting: vi.fn(),
    startComfyUI: vi.fn(),
  })
}))

vi.mock('@/stores/useEnvStore', () => ({
  useEnvStore: () => ({
    environments: [],
    currentEnvId: null,
    fetchEnvironments: vi.fn(),
    switchEnvironment: vi.fn(),
    deleteEnvironment: vi.fn(),
    createEnvironment: vi.fn(),
  })
}))

vi.mock('@/contexts/EnvSwitchGuardContext', () => ({
  useEnvSwitchGuard: () => ({
    checkBeforeSwitch: vi.fn(),
  })
}))

vi.mock('@/hooks/useToast', () => ({
  useToast: () => ({
    success: vi.fn(),
    error: vi.fn(),
  })
}))

// 主题/语言切换依赖 ThemeProvider 与完整 i18n 实例，这里只验证标题栏窗口控制逻辑
vi.mock('@/components/common/ThemeToggle', () => ({
  ThemeToggle: () => null,
}))

vi.mock('@/components/common/LanguageToggle', () => ({
  LanguageToggle: () => null,
}))

describe('TitleBar - 最大化功能', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('应该渲染最大化按钮', () => {
    render(<TitleBar />)
    
    const maximizeButton = screen.getByLabelText('最大化')
    expect(maximizeButton).toBeDefined()
  })

  it('点击最大化按钮应该调用 maximizeApp', async () => {
    const mockMaximizeApp = vi.fn().mockResolvedValue(undefined)
    vi.mocked(bridgeService.maximizeApp).mockImplementation(mockMaximizeApp)
    
    render(<TitleBar />)
    
    const maximizeButton = screen.getByLabelText('最大化')
    fireEvent.click(maximizeButton)
    
    await waitFor(() => {
      expect(mockMaximizeApp).toHaveBeenCalledTimes(1)
    })
  })

  it('最大化后按钮应该显示还原图标', async () => {
    const mockMaximizeApp = vi.fn().mockResolvedValue(undefined)
    vi.mocked(bridgeService.maximizeApp).mockImplementation(mockMaximizeApp)
    
    render(<TitleBar />)
    
    // 第一次点击 - 最大化
    const maximizeButton = screen.getByLabelText('最大化')
    fireEvent.click(maximizeButton)
    
    await waitFor(() => {
      const restoreButton = screen.getByLabelText('还原')
      expect(restoreButton).toBeDefined()
    })
  })

  it('最大化功能应该独立于全屏功能', async () => {
    const mockMaximizeApp = vi.fn().mockResolvedValue(undefined)
    const mockToggleFullscreen = vi.fn().mockResolvedValue(undefined)
    
    vi.mocked(bridgeService.maximizeApp).mockImplementation(mockMaximizeApp)
    vi.mocked(bridgeService.toggleFullscreen).mockImplementation(mockToggleFullscreen)
    
    render(<TitleBar />)
    
    // 点击最大化按钮
    const maximizeButton = screen.getByLabelText('最大化')
    fireEvent.click(maximizeButton)
    
    await waitFor(() => {
      expect(mockMaximizeApp).toHaveBeenCalledTimes(1)
      expect(mockToggleFullscreen).not.toHaveBeenCalled()
    })
  })

  it('标题栏拖动区域不再使用 pywebview 的 JS 模拟拖动', () => {
    const { container } = render(<TitleBar />)

    expect(container.querySelector('.pywebview-drag-region')).toBeNull()
    expect(container.querySelectorAll('.app-drag-region').length).toBeGreaterThan(0)
  })

  it('在标题栏拖动区域按下并移动超过阈值时调用 beginWindowDrag', async () => {
    const mockBeginWindowDrag = vi.fn().mockResolvedValue({ success: true })
    vi.mocked(bridgeService.beginWindowDrag).mockImplementation(mockBeginWindowDrag)
    const { container } = render(<TitleBar />)

    const dragRegion = container.querySelector('.app-drag-region') as HTMLElement
    expect(dragRegion).not.toBeNull()

    fireEvent.mouseDown(dragRegion, { button: 0, screenX: 100, screenY: 100 })
    fireEvent.mouseMove(document, { screenX: 120, screenY: 100 })

    await waitFor(() => {
      expect(mockBeginWindowDrag).toHaveBeenCalledTimes(1)
    })
  })

  it('双击标题栏拖动区域触发最大化', async () => {
    const mockMaximizeApp = vi.fn().mockResolvedValue(undefined)
    vi.mocked(bridgeService.maximizeApp).mockImplementation(mockMaximizeApp)
    const { container } = render(<TitleBar />)

    const dragRegion = container.querySelector('.app-drag-region') as HTMLElement
    fireEvent.doubleClick(dragRegion)

    await waitFor(() => {
      expect(mockMaximizeApp).toHaveBeenCalledTimes(1)
    })
  })
})
