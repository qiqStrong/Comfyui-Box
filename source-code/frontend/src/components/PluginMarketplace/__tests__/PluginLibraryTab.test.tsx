/* eslint-disable no-restricted-syntax */
/**
 * PluginLibraryTab 组件单元测试
 *
 * 测试内容：
 * - 插件列表加载
 * - 搜索功能（含相关性排序）
 * - 拓展检索
 * - 分页
 * - GitHub 直接安装
 * - 详情弹窗
 * - 错误处理
 *
 * 验证需求：1.1, 4.2, 4.3, 3.4, 3.5
 *
 * 说明：组件已从"无限滚动 + 直接渲染 PluginCard"改版为
 * "虚拟网格（VirtualPluginGrid）+ 显式分页"，因此这里 mock 掉虚拟网格，
 * 让 jsdom 里也能断言卡片数量与安装按钮状态。
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { PluginLibraryTab } from '../PluginLibraryTab'
import { pluginMarketplaceService } from '@/services/pluginMarketplaceService'
import type { Plugin } from '@/types/plugin-marketplace'

// Mock pluginMarketplaceService
vi.mock('@/services/pluginMarketplaceService', () => ({
  pluginMarketplaceService: {
    getPlugins: vi.fn(),
    refreshPlugins: vi.fn(),
    extendedSearchPlugins: vi.fn(),
    getInstalledPluginsStatus: vi.fn(),
  }
}))

// Mock 环境 store，避免真实 store 触发后端调用
vi.mock('@/stores/useEnvStore', () => ({
  useEnvStore: () => ({ currentEnvId: null })
}))

// Mock 虚拟网格：直接铺平渲染，便于断言数量与安装按钮状态
vi.mock('../VirtualPluginGrid', () => ({
  VirtualPluginGrid: ({ plugins, onInstall, installingPluginNames, onShowMore }: any) => (
    <div data-testid="plugin-grid">
      {plugins.map((plugin: any) => {
        const isInstalling = (installingPluginNames || []).includes(plugin.name)
        return (
          <div key={plugin.name} data-testid="plugin-card" data-plugin-name={plugin.name}>
            <h3>{plugin.name}</h3>
            <p>{plugin.description}</p>
            <button
              data-testid={`install-${plugin.name}`}
              onClick={() => onInstall(plugin)}
              disabled={isInstalling}
            >
              {isInstalling ? '正在安装...' : '安装'}
            </button>
            <button data-testid={`more-${plugin.name}`} onClick={() => onShowMore?.(plugin)}>
              阅读详情
            </button>
          </div>
        )
      })}
    </div>
  )
}))

describe('PluginLibraryTab', () => {
  // 创建测试用的插件数据
  const createMockPlugin = (index: number): Plugin => ({
    name: `Plugin ${index}`,
    description: `Description for plugin ${index}`,
    repository: `https://github.com/test/plugin-${index}`,
    version_tag: `v1.${index}.0`,
    updated_at: '2024-01-15T10:30:45Z',
    node_count: index,
    is_installed: false,
    install_status: 'not_installed',
    author: `Author ${index}`,
    stars: index * 10,
    downloads: index * 100,
    tags: ['test'],
  })

  // 创建多个插件用于测试分页
  const createMockPlugins = (count: number): Plugin[] => {
    return Array.from({ length: count }, (_, i) => createMockPlugin(i + 1))
  }

  const defaultProps = {
    autoInstallDeps: true,
    onInstallStart: vi.fn(),
    installingPluginNames: [] as string[],
  }

  /** 搜索框 / GitHub 输入框 */
  const getSearchInput = () => screen.getByPlaceholderText(/搜索名称或描述/)
  const getGithubInput = () => screen.getByPlaceholderText(/输入 GitHub 仓库地址/)

  beforeEach(() => {
    vi.clearAllMocks()

    // jsdom 未实现 Element.scrollTo，翻页时组件会调用它
    if (!Element.prototype.scrollTo) {
      Element.prototype.scrollTo = vi.fn() as any
    }

    // jsdom 的 getBoundingClientRect 恒为 0，会让组件一直停在"测量容器"阶段，
    // 这里给一个固定尺寸让虚拟网格渲染出来
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({
      width: 1200,
      height: 800,
      top: 0,
      left: 0,
      right: 1200,
      bottom: 800,
      x: 0,
      y: 0,
      toJSON: () => ({}),
    } as DOMRect)

    vi.mocked(pluginMarketplaceService.getInstalledPluginsStatus).mockResolvedValue({
      success: true,
      installed_plugins: [],
      disabled_plugins: [],
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  describe('插件列表加载 - 需求 1.1', () => {
    it('应该在组件挂载时自动加载插件列表', async () => {
      const mockPlugins = createMockPlugins(10)
      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: true,
        plugins: mockPlugins,
      })

      render(<PluginLibraryTab {...defaultProps} />)

      // 应该调用 API 获取插件列表
      await waitFor(() => {
        expect(pluginMarketplaceService.getPlugins).toHaveBeenCalledWith(true)
      })

      // 应该显示插件卡片
      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(10)
      })
    })

    it('应该在加载时显示加载指示器', async () => {
      // 延迟响应以测试加载状态
      vi.mocked(pluginMarketplaceService.getPlugins).mockImplementation(
        () => new Promise(resolve => {
          setTimeout(() => {
            resolve({
              success: true,
              plugins: [],
            })
          }, 100)
        })
      )

      render(<PluginLibraryTab {...defaultProps} />)

      // 应该显示加载指示器
      expect(screen.getByText('加载插件列表中...')).toBeInTheDocument()

      // 等待加载完成
      await waitFor(() => {
        expect(screen.queryByText('加载插件列表中...')).not.toBeInTheDocument()
      }, { timeout: 500 })
    })

    it('应该在加载失败时显示错误提示', async () => {
      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: false,
        error_message: '网络连接失败',
      })

      render(<PluginLibraryTab {...defaultProps} />)

      // 应该显示后端回传的错误信息
      await waitFor(() => {
        expect(screen.getByText('网络连接失败')).toBeInTheDocument()
      })
    })

    it('加载失败但没有错误信息时应该回退到默认文案', async () => {
      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: false,
      })

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getByText('加载插件列表失败')).toBeInTheDocument()
      })
    })

    it('应该在插件列表为空时显示提示信息', async () => {
      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: true,
        plugins: [],
      })

      render(<PluginLibraryTab {...defaultProps} />)

      // 应该显示空列表提示
      await waitFor(() => {
        expect(screen.getByText('暂无插件数据')).toBeInTheDocument()
        expect(screen.getByText('请稍后重试或检查网络连接')).toBeInTheDocument()
      })
    })

    it('应该在 API 抛出异常时显示错误提示', async () => {
      vi.mocked(pluginMarketplaceService.getPlugins).mockRejectedValue(
        new Error('Network error')
      )

      render(<PluginLibraryTab {...defaultProps} />)

      // 应该显示错误提示
      await waitFor(() => {
        expect(screen.getByText('加载插件列表失败，请稍后重试')).toBeInTheDocument()
      })
    })

    it('缓存过期时应该先展示旧列表再后台刷新', async () => {
      const cached = createMockPlugins(3)
      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: true,
        plugins: cached,
        stale: true,
        cached_at: Math.floor(Date.now() / 1000) - 3600,
      })
      vi.mocked(pluginMarketplaceService.refreshPlugins).mockResolvedValue({
        success: true,
        plugins: createMockPlugins(4),
        stale: false,
        cached_at: Math.floor(Date.now() / 1000),
      })

      render(<PluginLibraryTab {...defaultProps} />)

      // 缓存过期会触发一次静默的后台刷新
      await waitFor(() => {
        expect(pluginMarketplaceService.refreshPlugins).toHaveBeenCalled()
      })
      // 后台刷新完成后列表被替换为最新数据
      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(4)
      })
    })
  })

  describe('搜索功能 - 需求 4.2', () => {
    const mockPlugins = [
      createMockPlugin(1),
      { ...createMockPlugin(2), name: 'ComfyUI-Manager', description: 'Plugin manager' },
      { ...createMockPlugin(3), name: 'Impact Pack', description: 'Impact tools for ComfyUI' },
      { ...createMockPlugin(4), name: 'Custom Nodes', description: 'Additional nodes' },
    ]

    beforeEach(() => {
      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: true,
        plugins: mockPlugins,
      })
    })

    it('应该根据插件名称过滤插件', async () => {
      const user = userEvent.setup()

      render(<PluginLibraryTab {...defaultProps} />)

      // 等待插件加载完成
      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(4)
      })

      // 输入搜索关键词并点击搜索按钮
      await user.type(getSearchInput(), 'ComfyUI')
      await user.click(screen.getByRole('button', { name: '搜索' }))

      // 应该只显示匹配的插件
      await waitFor(() => {
        const cards = screen.getAllByTestId('plugin-card')
        expect(cards).toHaveLength(2) // ComfyUI-Manager 和 Impact Pack
      })
    })

    it('应该根据插件简介过滤插件', async () => {
      const user = userEvent.setup()

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(4)
      })

      await user.type(getSearchInput(), 'manager')
      await user.click(screen.getByRole('button', { name: '搜索' }))

      // 应该只显示匹配的插件
      await waitFor(() => {
        const cards = screen.getAllByTestId('plugin-card')
        expect(cards).toHaveLength(1) // ComfyUI-Manager
        expect(cards[0]).toHaveAttribute('data-plugin-name', 'ComfyUI-Manager')
      })
    })

    it('应该支持按作者和标签搜索', async () => {
      const user = userEvent.setup()

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(4)
      })

      await user.type(getSearchInput(), 'Author 4')
      await user.click(screen.getByRole('button', { name: '搜索' }))

      await waitFor(() => {
        const cards = screen.getAllByTestId('plugin-card')
        expect(cards).toHaveLength(1)
        expect(cards[0]).toHaveAttribute('data-plugin-name', 'Custom Nodes')
      })
    })

    it('应该支持不区分大小写的搜索', async () => {
      const user = userEvent.setup()

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(4)
      })

      // 输入小写搜索关键词
      await user.type(getSearchInput(), 'comfyui')
      await user.click(screen.getByRole('button', { name: '搜索' }))

      // 应该匹配到大写的 ComfyUI
      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card').length).toBeGreaterThan(0)
      })
    })

    it('应该按相关性排序（名称匹配优先于简介匹配）', async () => {
      const user = userEvent.setup()

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(4)
      })

      await user.type(getSearchInput(), 'ComfyUI')
      await user.click(screen.getByRole('button', { name: '搜索' }))

      await waitFor(() => {
        const cards = screen.getAllByTestId('plugin-card')
        // 名称包含 ComfyUI 的排在只在简介里命中的前面
        expect(cards[0]).toHaveAttribute('data-plugin-name', 'ComfyUI-Manager')
      })
    })

    it('应该在搜索结果为空时显示提示 - 需求 4.3', async () => {
      const user = userEvent.setup()

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(4)
      })

      // 输入不存在的关键词
      await user.type(getSearchInput(), 'nonexistent')
      await user.click(screen.getByRole('button', { name: '搜索' }))

      // 应该显示"未找到匹配的插件"提示 + 拓展检索引导
      await waitFor(() => {
        expect(screen.getByText('未找到匹配的插件')).toBeInTheDocument()
        expect(
          screen.getByText('初步检索无结果，可点击右上角「拓展检索」按钮去 GitHub 搜索更多。')
        ).toBeInTheDocument()
      })
    })

    it('应该在清空搜索关键词后显示所有插件', async () => {
      const user = userEvent.setup()

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(4)
      })

      await user.type(getSearchInput(), 'ComfyUI')
      await user.click(screen.getByRole('button', { name: '搜索' }))

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card').length).toBeLessThan(4)
      })

      // 清空搜索框后再次搜索
      await user.clear(getSearchInput())
      await user.click(screen.getByRole('button', { name: '搜索' }))

      // 应该显示所有插件
      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(4)
      })
    })

    it('点击"取消搜索"应该清空关键词并恢复全部插件', async () => {
      const user = userEvent.setup()

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(4)
      })

      await user.type(getSearchInput(), 'ComfyUI')
      await user.click(screen.getByRole('button', { name: '搜索' }))

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card').length).toBeLessThan(4)
      })

      await user.click(screen.getByRole('button', { name: '取消搜索' }))

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(4)
      })
      expect(getSearchInput()).toHaveValue('')
    })

    it('应该支持回车键触发搜索', async () => {
      const user = userEvent.setup()

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(4)
      })

      // 输入搜索关键词并按回车
      await user.type(getSearchInput(), 'manager{Enter}')

      // 应该触发搜索
      await waitFor(() => {
        const cards = screen.getAllByTestId('plugin-card')
        expect(cards).toHaveLength(1)
      })
    })
  })

  describe('拓展检索', () => {
    beforeEach(() => {
      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: true,
        plugins: [createMockPlugin(1)],
      })
    })

    it('点击拓展检索应该调用 GitHub 搜索并展示未收录插件', async () => {
      const user = userEvent.setup()
      vi.mocked(pluginMarketplaceService.extendedSearchPlugins).mockResolvedValue({
        success: true,
        plugins: [
          {
            ...createMockPlugin(99),
            name: 'Extended-Plugin',
            source: 'extended',
          },
        ],
      })

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(1)
      })

      await user.type(getSearchInput(), 'anything')
      await user.click(screen.getByRole('button', { name: /拓展检索/ }))

      await waitFor(() => {
        expect(pluginMarketplaceService.extendedSearchPlugins).toHaveBeenCalledWith('anything')
      })

      await waitFor(() => {
        expect(screen.getByText('Extended-Plugin')).toBeInTheDocument()
      })
      expect(screen.getByText('拓展检索结果（市场未收录）')).toBeInTheDocument()
    })

    it('拓展检索无结果时应该显示空状态', async () => {
      const user = userEvent.setup()
      vi.mocked(pluginMarketplaceService.extendedSearchPlugins).mockResolvedValue({
        success: true,
        plugins: [],
      })

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(1)
      })

      await user.type(getSearchInput(), 'anything')
      await user.click(screen.getByRole('button', { name: /拓展检索/ }))

      await waitFor(() => {
        expect(screen.getByText('没有更多插件了')).toBeInTheDocument()
      })
    })

    it('没有搜索词时不应该出现拓展检索按钮', async () => {
      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(1)
      })

      expect(screen.queryByRole('button', { name: /拓展检索/ })).not.toBeInTheDocument()
    })
  })

  describe('分页 - 需求 3.4, 3.5', () => {
    it('应该每页显示 20 个插件', async () => {
      const mockPlugins = createMockPlugins(50)
      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: true,
        plugins: mockPlugins,
      })

      render(<PluginLibraryTab {...defaultProps} />)

      // 等待插件加载完成
      await waitFor(() => {
        const cards = screen.getAllByTestId('plugin-card')
        expect(cards).toHaveLength(20) // 第一页显示 20 个
      })
    })

    it('应该显示总数与页码信息', async () => {
      const mockPlugins = createMockPlugins(50)
      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: true,
        plugins: mockPlugins,
      })

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getByText(/共 50 个插件/)).toBeInTheDocument()
        expect(screen.getByText(/第 1 \/ 3 页/)).toBeInTheDocument()
      })
    })

    it('点击页码应该切换到对应页', async () => {
      const user = userEvent.setup()
      const mockPlugins = createMockPlugins(50)
      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: true,
        plugins: mockPlugins,
      })

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(20)
      })

      await user.click(screen.getByRole('button', { name: '2' }))

      await waitFor(() => {
        const cards = screen.getAllByTestId('plugin-card')
        expect(cards).toHaveLength(20)
        expect(cards[0]).toHaveAttribute('data-plugin-name', 'Plugin 21')
      })
    })

    it('只有一页时不应该显示分页栏', async () => {
      const mockPlugins = createMockPlugins(20)
      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: true,
        plugins: mockPlugins,
      })

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(20)
      })

      expect(screen.queryByText(/共 20 个插件/)).not.toBeInTheDocument()
    })

    it('搜索后应该回到第一页', async () => {
      const user = userEvent.setup()
      const mockPlugins = createMockPlugins(50)
      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: true,
        plugins: mockPlugins,
      })

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(20)
      })

      await user.click(screen.getByRole('button', { name: '2' }))
      await waitFor(() => {
        expect(screen.getByText(/第 2 \/ 3 页/)).toBeInTheDocument()
      })

      await user.type(getSearchInput(), 'Plugin 1')
      await user.click(screen.getByRole('button', { name: '搜索' }))

      // 过滤后只剩一页（≤20 个），分页栏消失，且从第一页的结果开始展示
      await waitFor(() => {
        expect(screen.queryByText(/第 2 \/ 3 页/)).not.toBeInTheDocument()
      })
      const cards = screen.getAllByTestId('plugin-card')
      expect(cards.length).toBeGreaterThan(0)
      expect(cards.length).toBeLessThanOrEqual(20)
      expect(cards[0]).toHaveAttribute('data-plugin-name', 'Plugin 1')
    })
  })

  describe('GitHub 直接安装 - 需求 4.5', () => {
    beforeEach(() => {
      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: true,
        plugins: [],
      })
    })

    it('应该验证 GitHub URL 格式', async () => {
      const user = userEvent.setup()

      render(<PluginLibraryTab {...defaultProps} />)

      // 等待加载完成
      await waitFor(() => {
        expect(screen.getByText('暂无插件数据')).toBeInTheDocument()
      })

      // 输入无效的 URL
      await user.type(getGithubInput(), 'invalid-url')

      // 点击安装按钮
      await user.click(screen.getByRole('button', { name: '安装' }))

      // 应该显示错误提示
      await waitFor(() => {
        expect(screen.getByText(/无效的 GitHub 地址/)).toBeInTheDocument()
      })
    })

    it('应该在输入为空时禁用安装按钮', async () => {
      render(<PluginLibraryTab {...defaultProps} />)

      // 等待加载完成
      await waitFor(() => {
        expect(screen.getByText('暂无插件数据')).toBeInTheDocument()
      })

      // GitHub 安装按钮应该被禁用（因为输入为空）
      const installButton = screen.getByRole('button', { name: '安装' })
      expect(installButton).toBeDisabled()
    })

    it('应该在输入有效 URL 时触发安装', async () => {
      const user = userEvent.setup()
      const onInstallStart = vi.fn()

      render(<PluginLibraryTab {...defaultProps} onInstallStart={onInstallStart} />)

      await waitFor(() => {
        expect(screen.getByText('暂无插件数据')).toBeInTheDocument()
      })

      // 输入有效的 GitHub URL
      await user.type(getGithubInput(), 'https://github.com/test/test-plugin')

      await user.click(screen.getByRole('button', { name: '安装' }))

      // 应该调用 onInstallStart
      await waitFor(() => {
        expect(onInstallStart).toHaveBeenCalledTimes(1)
        const plugin = onInstallStart.mock.calls[0][0]
        expect(plugin.repository).toBe('https://github.com/test/test-plugin')
        expect(plugin.name).toBe('test-plugin')
      })
    })

    it('应该在安装后清空输入框', async () => {
      const user = userEvent.setup()

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getByText('暂无插件数据')).toBeInTheDocument()
      })

      await user.type(getGithubInput(), 'https://github.com/test/test-plugin')
      await user.click(screen.getByRole('button', { name: '安装' }))

      // 输入框应该被清空
      await waitFor(() => {
        expect(getGithubInput()).toHaveValue('')
      })
    })

    it('有插件正在安装时仍允许从 GitHub 地址提交其他插件', async () => {
      const user = userEvent.setup()

      render(<PluginLibraryTab {...defaultProps} installingPluginNames={['Some Plugin']} />)

      await waitFor(() => {
        expect(screen.getByText('暂无插件数据')).toBeInTheDocument()
      })

      await user.type(getGithubInput(), 'https://github.com/owner/AnotherPlugin')

      const installButton = screen.getByRole('button', { name: '安装' })
      expect(installButton).not.toBeDisabled()
    })
  })

  describe('插件卡片交互', () => {
    it('应该在点击插件卡片的安装按钮时触发安装', async () => {
      const user = userEvent.setup()
      const onInstallStart = vi.fn()
      const mockPlugins = createMockPlugins(5)

      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: true,
        plugins: mockPlugins,
      })

      render(<PluginLibraryTab {...defaultProps} onInstallStart={onInstallStart} />)

      // 等待插件加载完成
      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(5)
      })

      // 点击第一个插件的安装按钮
      await user.click(screen.getByTestId('install-Plugin 1'))

      // 应该调用 onInstallStart
      expect(onInstallStart).toHaveBeenCalledTimes(1)
      expect(onInstallStart).toHaveBeenCalledWith(mockPlugins[0])
    })

    it('应该在安装中时禁用对应插件的安装按钮', async () => {
      const mockPlugins = createMockPlugins(5)

      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: true,
        plugins: mockPlugins,
      })

      render(<PluginLibraryTab {...defaultProps} installingPluginNames={['Plugin 1']} />)

      // 等待插件加载完成
      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(5)
      })

      // 第一个插件的安装按钮应该被禁用
      const installButton = screen.getByTestId('install-Plugin 1')
      expect(installButton).toBeDisabled()
      expect(installButton).toHaveTextContent('正在安装...')

      // 其他插件的安装按钮应该可用
      const installButton2 = screen.getByTestId('install-Plugin 2')
      expect(installButton2).not.toBeDisabled()
    })

    it('点击"阅读详情"应该打开详情弹窗并可关闭', async () => {
      const user = userEvent.setup()
      const mockPlugins = createMockPlugins(2)

      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: true,
        plugins: mockPlugins,
      })

      render(<PluginLibraryTab {...defaultProps} />)

      await waitFor(() => {
        expect(screen.getAllByTestId('plugin-card')).toHaveLength(2)
      })

      await user.click(screen.getByTestId('more-Plugin 1'))

      // 详情弹窗：标题 + 完整介绍 + 元信息
      expect(await screen.findByText('完整插件介绍')).toBeInTheDocument()
      // 简介同时出现在卡片和弹窗里
      expect(screen.getAllByText('Description for plugin 1').length).toBeGreaterThan(1)
      expect(screen.getByText('Author 1')).toBeInTheDocument()

      // 关闭弹窗
      await user.click(screen.getByLabelText('关闭'))

      await waitFor(() => {
        expect(screen.queryByText('完整插件介绍')).not.toBeInTheDocument()
      })
    })
  })

  describe('错误处理', () => {
    it('应该在加载时禁用搜索按钮', async () => {
      // 延迟响应以测试加载状态
      vi.mocked(pluginMarketplaceService.getPlugins).mockImplementation(
        () => new Promise(resolve => {
          setTimeout(() => {
            resolve({
              success: true,
              plugins: [],
            })
          }, 100)
        })
      )

      render(<PluginLibraryTab {...defaultProps} />)

      // 搜索按钮应该被禁用
      const searchButton = screen.getByRole('button', { name: '搜索' })
      expect(searchButton).toBeDisabled()

      // 等待加载完成
      await waitFor(() => {
        expect(searchButton).not.toBeDisabled()
      }, { timeout: 500 })
    })

    it('应该在显示错误后允许重新搜索', async () => {
      const user = userEvent.setup()

      vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
        success: false,
        error_message: '网络错误',
      })

      render(<PluginLibraryTab {...defaultProps} />)

      // 等待错误显示
      await waitFor(() => {
        expect(screen.getByText('网络错误')).toBeInTheDocument()
      })

      // 输入搜索关键词
      await user.type(getSearchInput(), 'test')

      // 搜索按钮应该可用
      const searchButton = screen.getByRole('button', { name: '搜索' })
      expect(searchButton).not.toBeDisabled()
    })
  })

  describe('组件显示名称', () => {
    it('应该设置正确的 displayName', () => {
      expect(PluginLibraryTab.displayName).toBe('PluginLibraryTab')
    })
  })
})
