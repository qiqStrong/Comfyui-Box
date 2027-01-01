/**
 * HomePage 组件单元测试
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { HomePage } from './HomePage'
import { useProcessStore } from '@/stores/useProcessStore'
import { useFolderShortcutStore } from '@/stores/useFolderShortcutStore'

// Mock 重型子组件（依赖 dnd-kit / 创作者数据），WelcomeBanner 与 StatusCard 保留真实实现
vi.mock('./FolderShortcutBar', () => ({
  FolderShortcutBar: () => <div data-testid="folder-shortcut-bar">FolderShortcutBar</div>
}))

vi.mock('./CreatorRecommendationGrid', () => ({
  CreatorRecommendationGrid: () => (
    <div data-testid="creator-recommendation-grid">CreatorRecommendationGrid</div>
  )
}))

// Mock Store
vi.mock('@/stores/useProcessStore')
vi.mock('@/stores/useFolderShortcutStore')

/** HomePage 内的 WelcomeBanner 使用 useNavigate，必须包 Router */
const renderHomePage = (ui: React.ReactElement = <HomePage />) =>
  render(<MemoryRouter>{ui}</MemoryRouter>)

describe('HomePage', () => {
  // Mock Store 方法
  const mockLoadComfyUIStatus = vi.fn()
  const mockLoadShortcuts = vi.fn()

  beforeEach(() => {
    // 重置 Mock
    vi.clearAllMocks()

    // 设置 Store Mock 返回值
    vi.mocked(useProcessStore).mockReturnValue({
      loadComfyUIStatus: mockLoadComfyUIStatus,
      comfyUIStatus: null,
      status: { isRunning: false, uptime: 0 },
      logs: [],
      loading: false,
      isStarting: false,
      setStatus: vi.fn(),
      setLogs: vi.fn(),
      addLog: vi.fn(),
      clearLogs: vi.fn(),
      setLoading: vi.fn(),
      openComfyUI: vi.fn(),
      startComfyUI: vi.fn(),
    } as any)

    vi.mocked(useFolderShortcutStore).mockReturnValue({
      loadShortcuts: mockLoadShortcuts,
      shortcuts: [],
      loading: false,
      error: null,
      saveShortcuts: vi.fn(),
      addShortcut: vi.fn(),
      deleteShortcut: vi.fn(),
      updateShortcut: vi.fn(),
      reorderShortcuts: vi.fn(),
      syncDefaultPaths: vi.fn(),
    } as any)

    // Mock 返回成功的 Promise
    mockLoadComfyUIStatus.mockResolvedValue(undefined)
    mockLoadShortcuts.mockResolvedValue(undefined)
  })

  afterEach(() => {
    vi.clearAllMocks()
  })

  describe('组件渲染', () => {
    it('应该正确渲染欢迎横幅', async () => {
      renderHomePage()

      // 欢迎语由时间段决定，但「灵感正在路上」与描述文案是固定的
      expect(screen.getByText('灵感正在路上')).toBeInTheDocument()
      expect(
        screen.getByText(
          '开始你的 ComfyUI 创作之旅，随时唤醒沉睡的模型。让一切依赖和环境都在掌控之中。'
        )
      ).toBeInTheDocument()

      // 等待异步加载结束，避免 act 警告
      await waitFor(() => {
        expect(mockLoadShortcuts).toHaveBeenCalled()
      })
    })

    it('应该正确渲染所有子组件', () => {
      renderHomePage()

      // 真实渲染的 WelcomeBanner / StatusCard
      expect(screen.getByText('运行状态')).toBeInTheDocument()
      expect(screen.getByTestId('folder-shortcut-bar')).toBeInTheDocument()
      expect(screen.getByTestId('creator-recommendation-grid')).toBeInTheDocument()
      // 推荐关注标题由 HomePage 自己渲染
      expect(screen.getByText('推荐关注')).toBeInTheDocument()
    })

    it('应该支持自定义 className', () => {
      const { container } = renderHomePage(<HomePage className="custom-class" />)
      const mainDiv = container.firstChild as HTMLElement

      expect(mainDiv).toHaveClass('custom-class')
    })
  })

  describe('数据加载', () => {
    it('应该在组件挂载时并行加载所有数据', async () => {
      renderHomePage()

      // HomePage 只加载 ComfyUI 状态与文件夹快捷方式（监控数据由子组件自行轮询）
      await waitFor(() => {
        expect(mockLoadComfyUIStatus).toHaveBeenCalledTimes(1)
        expect(mockLoadShortcuts).toHaveBeenCalledTimes(1)
      })
    })

    it('应该在加载时显示加载指示器', async () => {
      // 让加载方法延迟完成
      let resolveLoad: () => void = () => {}
      const pending = new Promise<void>(resolve => {
        resolveLoad = resolve
      })
      mockLoadComfyUIStatus.mockReturnValue(pending)
      mockLoadShortcuts.mockReturnValue(pending)

      renderHomePage()

      // 应该显示加载指示器
      await waitFor(() => {
        expect(screen.getByText('加载中...')).toBeInTheDocument()
      })

      // 加载完成后指示器消失
      resolveLoad()
      await waitFor(() => {
        expect(screen.queryByText('加载中...')).not.toBeInTheDocument()
      })
    })

    it('应该处理部分数据加载失败的情况', async () => {
      // 模拟其中一个加载失败
      mockLoadComfyUIStatus.mockRejectedValue(new Error('加载失败'))

      renderHomePage()

      // 等待加载完成（不应该抛出错误）
      await waitFor(() => {
        expect(mockLoadComfyUIStatus).toHaveBeenCalled()
        expect(mockLoadShortcuts).toHaveBeenCalled()
      })

      // 页面应该正常渲染
      expect(screen.getByText('灵感正在路上')).toBeInTheDocument()
    })

    it('应该处理所有数据加载失败的情况', async () => {
      // 模拟所有加载失败
      mockLoadComfyUIStatus.mockRejectedValue(new Error('加载失败'))
      mockLoadShortcuts.mockRejectedValue(new Error('加载失败'))

      renderHomePage()

      // 等待加载完成（不应该抛出错误）
      await waitFor(() => {
        expect(mockLoadComfyUIStatus).toHaveBeenCalled()
      })

      // 页面应该正常渲染
      expect(screen.getByText('灵感正在路上')).toBeInTheDocument()
    })
  })

  describe('响应式布局', () => {
    it('应该应用正确的响应式类名', () => {
      const { container } = renderHomePage()

      // 检查主容器类名
      const mainDiv = container.firstChild as HTMLElement
      expect(mainDiv).toHaveClass('p-[21px]', 'space-y-5', 'max-w-[1200px]', 'mx-auto')

      // 检查首行分栏布局类名（欢迎横幅跨 3 列 + 状态卡片跨 1 列）
      const gridDiv = mainDiv.querySelector('.grid')
      expect(gridDiv).toHaveClass('grid-cols-4', 'gap-5')
    })
  })

  describe('深色主题', () => {
    it('应该使用语义化主题色（深浅色自适应）', () => {
      const { container } = renderHomePage()

      // 组件不再使用 dark: 前缀类，改用随主题切换的语义 token
      expect(container.querySelector('[class*="dark:"]')).not.toBeInTheDocument()
      expect(container.querySelector('.bg-surface')).toBeInTheDocument()
      expect(container.querySelector('.text-foreground')).toBeInTheDocument()
    })
  })

  describe('性能优化', () => {
    it('应该使用 React.memo 包装组件', async () => {
      // 检查默认导出是否为 memo 包装的组件
      const module = await import('./HomePage')
      const DefaultExport = module.default

      // React.memo 包装的组件 $$typeof 为 Symbol.for('react.memo')
      expect(DefaultExport).toBeDefined()
      expect((DefaultExport as any).$$typeof).toBe(Symbol.for('react.memo'))

      // 简单验证组件可以正常渲染即可
      renderHomePage(<DefaultExport />)
      expect(screen.getByText('灵感正在路上')).toBeInTheDocument()
    })
  })
})
