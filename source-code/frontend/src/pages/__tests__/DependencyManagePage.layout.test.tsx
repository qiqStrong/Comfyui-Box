/**
 * DependencyManagePage 布局和选项卡测试
 *
 * 测试依赖管理页面的布局结构和选项卡切换功能
 *
 * 验证需求: 2.4, 15.3, 15.4
 *
 * 注意：
 * 1. 页面在 environments 为空或 currentEnvId 为空时会渲染 EnvRequiredGuide，
 *    而不是页面主体，因此 store mock 必须提供至少一个环境。
 * 2. 页面现在有 4 个选项卡（新增「冲突分析」），且选项卡不再被禁用，
 *    因此「切换选项卡」的用例可以真正验证切换行为。
 * 3. 页面标题/描述/选项卡文案都走 i18n（测试环境锁定 zh-CN），
 *    断言使用中文译文。
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import DependencyManagePage from '../DependencyManagePage'
import { useDependencyStore } from '@/stores/useDependencyStore'
import { useEnvStore } from '@/stores/useEnvStore'

// Mock stores
vi.mock('@/stores/useDependencyStore')
vi.mock('@/stores/useEnvStore')

// Mock 子组件（只渲染占位，避免真实组件依赖更多 store / 桥接）
vi.mock('@/components/dependency/RuntimeEnvTab', () => ({
  default: () => <div data-testid="runtime-env-tab">运行环境选项卡</div>
}))

vi.mock('@/components/dependency/DependencyListTab', () => ({
  default: () => <div data-testid="dependency-list-tab">依赖列表选项卡</div>
}))

vi.mock('@/components/dependency/ConflictAnalysisTab', () => ({
  ConflictAnalysisTab: () => <div data-testid="conflict-analysis-tab">冲突分析选项卡</div>
}))

vi.mock('@/components/dependency/rescue/RescueTab', () => ({
  default: () => <div data-testid="rescue-tab">救援模式选项卡</div>
}))

describe('DependencyManagePage - 布局和选项卡', () => {
  const mockSetCurrentEnv = vi.fn()

  beforeEach(() => {
    mockSetCurrentEnv.mockClear()

    // Mock useEnvStore - 返回函数选择器
    // environments 必须非空，否则页面会渲染 EnvRequiredGuide 而非主体
    vi.mocked(useEnvStore).mockImplementation((selector: any) => {
      const state = {
        currentEnvId: 'test-env-1',
        environments: [{ id: 'test-env-1', name: '测试环境' }],
        loading: false,
        error: null
      }
      return selector ? selector(state) : state
    })

    // Mock useDependencyStore - 返回函数选择器
    vi.mocked(useDependencyStore).mockImplementation((selector: any) => {
      const state = {
        currentEnvId: null,
        logs: [],
        isExecuting: false,
        envInfo: null,
        setCurrentEnv: mockSetCurrentEnv
      }
      return selector ? selector(state) : state
    })
  })

  describe('页面结构 (需求 2.4)', () => {
    it('应该渲染页面标题和图标', () => {
      render(<DependencyManagePage />)

      // 验证标题与描述（i18n zh-CN 译文）
      expect(screen.getByText('依赖管理')).toBeInTheDocument()
      expect(screen.getByText('Python 包管理和环境配置')).toBeInTheDocument()

      // 验证图标（lucide Package 图标，替代了旧的 📦 emoji）
      expect(document.querySelector('.lucide-package')).toBeInTheDocument()
    })

    it('应该渲染四个选项卡按钮', () => {
      render(<DependencyManagePage />)

      // 验证选项卡按钮
      expect(screen.getByRole('tab', { name: '运行环境' })).toBeInTheDocument()
      expect(screen.getByRole('tab', { name: '依赖列表' })).toBeInTheDocument()
      expect(screen.getByRole('tab', { name: '冲突分析' })).toBeInTheDocument()
      expect(screen.getByRole('tab', { name: '救援模式' })).toBeInTheDocument()
    })

    it('应该默认显示运行环境选项卡', () => {
      render(<DependencyManagePage />)

      // 验证运行环境选项卡被激活
      const runtimeTab = screen.getByRole('tab', { name: '运行环境' })
      expect(runtimeTab).toHaveAttribute('data-state', 'active')

      // 验证运行环境内容显示
      expect(screen.getByTestId('runtime-env-tab')).toBeInTheDocument()
    })

    it('所有选项卡都应该可点击', () => {
      render(<DependencyManagePage />)

      // 选项卡不再被禁用，可以自由切换
      const listTab = screen.getByRole('tab', { name: '依赖列表' })
      const conflictTab = screen.getByRole('tab', { name: '冲突分析' })
      const rescueTab = screen.getByRole('tab', { name: '救援模式' })

      expect(listTab).not.toBeDisabled()
      expect(conflictTab).not.toBeDisabled()
      expect(rescueTab).not.toBeDisabled()
    })
  })

  describe('选项卡切换 (需求 15.3, 15.4)', () => {
    it('应该在点击选项卡时切换内容', async () => {
      const user = userEvent.setup()
      render(<DependencyManagePage />)

      // 默认显示运行环境
      expect(screen.getByTestId('runtime-env-tab')).toBeInTheDocument()

      // 切换到依赖列表
      await user.click(screen.getByRole('tab', { name: '依赖列表' }))
      expect(screen.getByTestId('dependency-list-tab')).toBeInTheDocument()
      expect(screen.queryByTestId('runtime-env-tab')).not.toBeInTheDocument()

      // 切换到冲突分析
      await user.click(screen.getByRole('tab', { name: '冲突分析' }))
      expect(screen.getByTestId('conflict-analysis-tab')).toBeInTheDocument()

      // 切换到救援模式
      await user.click(screen.getByRole('tab', { name: '救援模式' }))
      expect(screen.getByTestId('rescue-tab')).toBeInTheDocument()
    })

    it('应该高亮显示当前激活的选项卡', async () => {
      const user = userEvent.setup()
      render(<DependencyManagePage />)

      const runtimeTab = screen.getByRole('tab', { name: '运行环境' })

      // 验证激活状态
      expect(runtimeTab).toHaveAttribute('data-state', 'active')

      // 切换后高亮应跟随
      const listTab = screen.getByRole('tab', { name: '依赖列表' })
      await user.click(listTab)

      expect(listTab).toHaveAttribute('data-state', 'active')
      expect(runtimeTab).toHaveAttribute('data-state', 'inactive')
    })

    it('未激活的选项卡不应该有激活状态', () => {
      render(<DependencyManagePage />)

      const listTab = screen.getByRole('tab', { name: '依赖列表' })
      const conflictTab = screen.getByRole('tab', { name: '冲突分析' })
      const rescueTab = screen.getByRole('tab', { name: '救援模式' })

      // 验证非激活状态
      expect(listTab).toHaveAttribute('data-state', 'inactive')
      expect(conflictTab).toHaveAttribute('data-state', 'inactive')
      expect(rescueTab).toHaveAttribute('data-state', 'inactive')
    })
  })

  describe('环境绑定 (需求 2.4)', () => {
    it('应该在环境切换时更新依赖管理状态', () => {
      render(<DependencyManagePage />)

      // 验证 setCurrentEnv 被调用
      expect(mockSetCurrentEnv).toHaveBeenCalledWith('test-env-1')
    })

    it('环境 ID 为空时不应该更新依赖管理状态', () => {
      mockSetCurrentEnv.mockClear()

      // Mock useEnvStore 返回空的 currentEnvId（此时页面渲染 EnvRequiredGuide）
      vi.mocked(useEnvStore).mockImplementation((selector: any) => {
        const state = {
          currentEnvId: null,
          environments: [{ id: 'test-env-1', name: '测试环境' }],
          loading: false,
          error: null
        }
        return selector ? selector(state) : state
      })

      render(<DependencyManagePage />)

      // 验证 setCurrentEnv 未被调用
      expect(mockSetCurrentEnv).not.toHaveBeenCalled()
    })
  })

  describe('响应式布局 (需求 2.4)', () => {
    it('应该使用 flex 布局', () => {
      const { container } = render(<DependencyManagePage />)

      const mainContainer = container.firstChild as HTMLElement
      expect(mainContainer).toHaveClass('flex', 'flex-col')
    })

    it('应该设置正确的高度和溢出处理', () => {
      const { container } = render(<DependencyManagePage />)

      // 实现使用 size-full（同时约束宽高）而非 h-full
      const mainContainer = container.firstChild as HTMLElement
      expect(mainContainer).toHaveClass('size-full', 'overflow-hidden')
    })

    it('选项卡内容区域应该可滚动', () => {
      render(<DependencyManagePage />)

      // 查找选项卡内容容器
      const tabContent = screen.getByTestId('runtime-env-tab').parentElement
      expect(tabContent).toHaveClass('overflow-hidden')
    })
  })
})
