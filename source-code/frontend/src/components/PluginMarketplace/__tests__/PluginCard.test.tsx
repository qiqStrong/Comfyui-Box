/* eslint-disable no-restricted-syntax */
/**
 * PluginCard 组件单元测试
 *
 * 测试插件卡片的渲染、安装状态显示和按钮交互
 * 验证需求：3.2, 3.3
 *
 * 说明：卡片已从 Card/Badge 组合改版为纯 div + Tailwind 布局，
 * 且安装状态改用 `install_status`（not_installed / installed / disabled），
 * 版本号、标签、下载量不再展示，因此这里按当前实现重写断言。
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { PluginCard } from '../PluginCard'
import type { Plugin, InstallStatusType } from '@/types/plugin-marketplace'

describe('PluginCard', () => {
  // 创建测试用的插件数据
  const createMockPlugin = (overrides?: Partial<Plugin>): Plugin => ({
    name: 'Test Plugin',
    description: 'This is a test plugin for unit testing',
    repository: 'https://github.com/test/test-plugin',
    version_tag: 'v1.0.0',
    updated_at: '2024-01-15T10:30:45Z',
    node_count: 5,
    is_installed: false,
    install_status: 'not_installed' as InstallStatusType,
    author: 'Test Author',
    stars: 100,
    downloads: 1000,
    tags: ['test', 'utility'],
    ...overrides,
  })

  const defaultProps = {
    plugin: createMockPlugin(),
    autoInstallDeps: true,
    onInstall: vi.fn(),
    isInstalling: false,
  }

  beforeEach(() => {
    vi.clearAllMocks()
  })

  describe('基础渲染 - 需求 3.2', () => {
    it('应该正确渲染插件名称', () => {
      render(<PluginCard {...defaultProps} />)

      const title = screen.getByRole('heading', { level: 3 })
      expect(title).toHaveTextContent('Test Plugin')
      // 超长名称用 title 属性兜底完整值
      expect(title).toHaveAttribute('title', 'Test Plugin')
    })

    it('名称不是字符串时应该回退为 JSON 文本', () => {
      const plugin = createMockPlugin({ name: { en: 'Test' } as any })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(screen.getByRole('heading', { level: 3 })).toHaveTextContent('{"en":"Test"}')
    })

    it('应该正确渲染插件简介', () => {
      render(<PluginCard {...defaultProps} />)

      expect(screen.getByText('This is a test plugin for unit testing')).toBeInTheDocument()
    })

    it('空简介应该回退为"暂无简介"', () => {
      const plugin = createMockPlugin({ description: '' })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(screen.getByText('暂无简介')).toBeInTheDocument()
    })

    it('应该提供"阅读详情"入口并回调 onShowMore', async () => {
      const user = userEvent.setup()
      const onShowMore = vi.fn()

      render(<PluginCard {...defaultProps} onShowMore={onShowMore} />)

      const moreButton = screen.getByRole('button', { name: /阅读详情/ })
      await user.click(moreButton)

      expect(onShowMore).toHaveBeenCalledTimes(1)
      expect(onShowMore).toHaveBeenCalledWith(defaultProps.plugin)
    })

    it('有仓库地址时应该渲染 GitHub 链接', () => {
      render(<PluginCard {...defaultProps} />)

      const link = screen.getByTitle('在 GitHub 上查看')
      expect(link).toHaveAttribute('href', 'https://github.com/test/test-plugin')
      expect(link).toHaveAttribute('target', '_blank')
    })

    it('没有仓库地址时不应该渲染 GitHub 链接', () => {
      const plugin = createMockPlugin({ repository: '' })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(screen.queryByTitle('在 GitHub 上查看')).not.toBeInTheDocument()
    })

    it('应该渲染分类与来源标记', () => {
      const plugin = createMockPlugin({ category: '图像处理', source: 'community' })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(screen.getByText('图像处理')).toBeInTheDocument()
      expect(screen.getByText('社区索引')).toBeInTheDocument()
    })

    it('拓展检索来源应该显示"拓展检索"标记', () => {
      const plugin = createMockPlugin({ source: 'extended' })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(screen.getByText('拓展检索')).toBeInTheDocument()
    })

    it('没有分类和来源时不应该渲染标记区', () => {
      const { container } = render(<PluginCard {...defaultProps} />)

      expect(container.textContent).not.toContain('社区索引')
      expect(container.textContent).not.toContain('拓展检索')
    })

    it('应该渲染节点数量', () => {
      const { container } = render(<PluginCard {...defaultProps} />)

      expect(container.textContent).toContain('节点: 5')
    })

    it('节点数量为 0 时应该显示 0', () => {
      const plugin = createMockPlugin({ node_count: 0 })
      const { container } = render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(container.textContent).toContain('节点: 0')
    })

    it('应该渲染作者信息', () => {
      const plugin = createMockPlugin({ author: 'ltdrdata' })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(screen.getByText('ltdrdata')).toBeInTheDocument()
    })

    it('超过 10 个字符的作者名应该被截断', () => {
      // 默认夹具里的 'Test Author' 正好 11 个字符
      render(<PluginCard {...defaultProps} />)

      expect(screen.getByText('Test Autho...')).toBeInTheDocument()
    })

    it('没有作者时应该渲染空文本而不是报错', () => {
      const plugin = createMockPlugin({ author: '' })
      const { container } = render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(container.textContent).toContain('节点: 5')
      expect(screen.queryByText('Test Autho...')).not.toBeInTheDocument()
    })

    it('过长的作者名应该被截断到 10 个字符', () => {
      const plugin = createMockPlugin({ author: 'Very Long Author Name That Should Be Truncated' })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      const truncated = screen.getByText('Very Long ...')
      expect(truncated).toBeInTheDocument()
    })

    it('应该渲染 GitHub Stars', () => {
      render(<PluginCard {...defaultProps} />)

      expect(screen.getByText('100')).toBeInTheDocument()
    })

    it('stars 为 0 时不应该显示 stars', () => {
      const plugin = createMockPlugin({ stars: 0 })
      const { container } = render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(container.querySelector('.text-warning')).toBeNull()
    })
  })

  describe('安装状态显示 - 需求 3.3', () => {
    it('未安装时按钮应该显示"安装"', () => {
      render(<PluginCard {...defaultProps} />)

      const button = screen.getByRole('button', { name: '安装' })
      expect(button).toBeInTheDocument()
      expect(button).not.toBeDisabled()
    })

    it('已安装时按钮应该显示"已安装"', () => {
      const plugin = createMockPlugin({
        is_installed: true,
        install_status: 'installed' as InstallStatusType,
      })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(screen.getByRole('button', { name: '已安装' })).toBeInTheDocument()
    })

    it('已禁用时按钮应该显示"已禁用"', () => {
      const plugin = createMockPlugin({
        is_installed: true,
        install_status: 'disabled' as InstallStatusType,
      })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(screen.getByRole('button', { name: '已禁用' })).toBeInTheDocument()
    })

    it('已安装的插件悬停按钮时应该切换为"重装"', async () => {
      const user = userEvent.setup()
      const plugin = createMockPlugin({
        is_installed: true,
        install_status: 'installed' as InstallStatusType,
      })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      const button = screen.getByRole('button', { name: '已安装' })
      await user.hover(button)

      expect(screen.getByRole('button', { name: '重装' })).toBeInTheDocument()
    })

    it('安装中时按钮应该显示"正在安装..."并禁用', () => {
      render(<PluginCard {...defaultProps} isInstalling={true} />)

      const button = screen.getByRole('button', { name: /正在安装/ })
      expect(button).toBeDisabled()
    })
  })

  describe('安装按钮交互 - 需求 3.2', () => {
    it('应该在点击安装按钮时调用 onInstall 回调', async () => {
      const user = userEvent.setup()
      const onInstall = vi.fn()

      render(<PluginCard {...defaultProps} onInstall={onInstall} />)

      await user.click(screen.getByRole('button', { name: '安装' }))

      expect(onInstall).toHaveBeenCalledTimes(1)
      expect(onInstall).toHaveBeenCalledWith(defaultProps.plugin)
    })

    it('安装中时不应该调用 onInstall', async () => {
      const user = userEvent.setup()
      const onInstall = vi.fn()

      render(<PluginCard {...defaultProps} onInstall={onInstall} isInstalling={true} />)

      await user.click(screen.getByRole('button', { name: /正在安装/ }))

      expect(onInstall).not.toHaveBeenCalled()
    })

    it('已安装的插件点击按钮应该触发重装回调', async () => {
      const user = userEvent.setup()
      const onInstall = vi.fn()
      const plugin = createMockPlugin({
        is_installed: true,
        install_status: 'installed' as InstallStatusType,
      })

      render(<PluginCard {...defaultProps} plugin={plugin} onInstall={onInstall} />)

      await user.click(screen.getByRole('button', { name: '已安装' }))

      expect(onInstall).toHaveBeenCalledWith(plugin)
    })
  })

  describe('时间格式化', () => {
    it('应该格式化为 YYYY-MM-DD', () => {
      const plugin = createMockPlugin({ updated_at: '2024-03-20T15:45:30Z' })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      // 断言到日期为止（时区会影响具体日，这里只校验年月）
      expect(screen.getByText(/^2024-03-2\d$/)).toBeInTheDocument()
    })

    it('应该处理带时区偏移的时间', () => {
      const plugin = createMockPlugin({ updated_at: '2024-03-20T15:45:30+08:00' })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(screen.getByText(/^2024-03-20$/)).toBeInTheDocument()
    })

    it('应该处理毫秒精度的时间', () => {
      const plugin = createMockPlugin({ updated_at: '2024-03-20T15:45:30.123Z' })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(screen.getByText(/^2024-03-2\d$/)).toBeInTheDocument()
    })

    it('空字符串时间应该显示"未知"', () => {
      const plugin = createMockPlugin({ updated_at: '' })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(screen.getByText('未知')).toBeInTheDocument()
    })

    it('无效时间应该显示"未知"', () => {
      const plugin = createMockPlugin({ updated_at: 'invalid-date' })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(screen.getByText('未知')).toBeInTheDocument()
    })

    it('null 时间应该显示"未知"而不是 1970-01-01', () => {
      const plugin = createMockPlugin({ updated_at: null as any })
      render(<PluginCard {...defaultProps} plugin={plugin} />)

      expect(screen.getByText('未知')).toBeInTheDocument()
      expect(screen.queryByText(/1970-01-01/)).not.toBeInTheDocument()
    })
  })

  describe('卡片样式和布局', () => {
    it('应该应用正确的卡片样式类', () => {
      const { container } = render(<PluginCard {...defaultProps} />)

      const card = container.firstElementChild as HTMLElement
      expect(card.className).toContain('flex')
      expect(card.className).toContain('flex-col')
      expect(card.className).toContain('h-full')
      expect(card.className).toContain('rounded-xl')
    })

    it('简介应该限制为两行（line-clamp-2）', () => {
      const plugin = createMockPlugin({ description: 'A'.repeat(200) })
      const { container } = render(<PluginCard {...defaultProps} plugin={plugin} />)

      const description = container.querySelector('p.line-clamp-2')
      expect(description).toBeInTheDocument()
      expect(description).toHaveTextContent('A'.repeat(200))
    })
  })

  describe('组件显示名称', () => {
    it('应该设置正确的 displayName', () => {
      expect(PluginCard.displayName).toBe('PluginCard')
    })
  })
})
