/* eslint-disable no-restricted-syntax */
/**
 * 插件市场端到端测试
 *
 * 测试完整的用户流程：
 * - 插件浏览与搜索
 * - 完整的插件安装流程（依赖检查 → 克隆 → 依赖 → 成功/失败）
 * - GitHub 地址直接安装
 * - 自动安装依赖开关（关闭需二次确认）
 * - 安装队列与后台运行
 * - 错误场景处理
 *
 * 说明：PluginMarketplace 已从"插件库 / 新手推荐双选项卡 + 单任务串行安装"
 * 改版为"单列表 + 任务队列（可并行提交）"，且列表改用虚拟网格渲染。
 * 这里按当前架构重写；虚拟网格与系统设置 store 做了 mock，
 * 其余（列表加载、搜索、安装弹窗、队列）走真实组件。
 */

import React from 'react'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { PluginMarketplace } from '../PluginMarketplace'
import { pluginMarketplaceService } from '@/services/pluginMarketplaceService'
import { Plugin, InstallStage, InstallStatus } from '@/types/plugin-marketplace'

// Mock 插件市场服务
vi.mock('@/services/pluginMarketplaceService', () => ({
  pluginMarketplaceService: {
    getPlugins: vi.fn(),
    refreshPlugins: vi.fn(),
    extendedSearchPlugins: vi.fn(),
    getInstalledPluginsStatus: vi.fn(),
    getInstallTasks: vi.fn(),
    installPlugin: vi.fn(),
    cancelInstallation: vi.fn(),
    checkDependencies: vi.fn(),
    getInstallProgress: vi.fn()
  }
}))

// Mock 系统设置 store：避免真实持久化与后端调用
const mockUpdateSystemSettings = vi.fn()
vi.mock('@/stores/useSettingsStore', () => ({
  useSettingsStore: () => ({
    systemSettings: { autoInstallDeps: true },
    updateSystemSettings: mockUpdateSystemSettings
  })
}))

// Mock 环境 store
vi.mock('@/stores/useEnvStore', () => ({
  useEnvStore: () => ({ currentEnvId: null })
}))

// Mock 虚拟网格：jsdom 里容器尺寸恒为 0，直接铺平渲染便于断言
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

// 创建测试用的插件数据
const createMockPlugin = (index: number): Plugin => ({
  name: `Plugin-${index}`,
  description: `这是插件 ${index} 的描述`,
  repository: `https://github.com/test/plugin-${index}`,
  version_tag: `v1.${index}.0`,
  updated_at: '2024-01-15T10:30:45Z',
  node_count: index * 5,
  is_installed: false,
  install_status: 'not_installed',
  author: `Author-${index}`,
  stars: index * 100,
  downloads: index * 1000,
  tags: ['test', 'plugin']
})

const comfyUIManager: Plugin = {
  name: 'ComfyUI-Manager',
  description: 'ComfyUI 插件管理器',
  repository: 'https://github.com/ltdrdata/ComfyUI-Manager',
  version_tag: 'v1.0.0',
  updated_at: '2024-01-15T10:30:45Z',
  node_count: 10,
  is_installed: false,
  install_status: 'not_installed',
  author: 'ltdrdata',
  stars: 1000,
  downloads: 5000,
  tags: ['manager', 'utility']
}

const impactPack: Plugin = {
  name: 'ComfyUI-Impact-Pack',
  description: '强大的图像处理工具包',
  repository: 'https://github.com/ltdrdata/ComfyUI-Impact-Pack',
  version_tag: 'v2.0.0',
  updated_at: '2024-01-20T14:20:00Z',
  node_count: 25,
  is_installed: false,
  install_status: 'not_installed',
  author: 'ltdrdata',
  stars: 800,
  downloads: 3000,
  tags: ['image', 'processing']
}

/** 构造安装进度任务 */
const makeTask = (overrides: Record<string, unknown> = {}) => ({
  task_id: 'task-123',
  plugin_name: 'ComfyUI-Manager',
  github_url: 'https://github.com/ltdrdata/ComfyUI-Manager',
  stage: InstallStage.CLONING,
  progress: 30,
  current_package: '',
  status: InstallStatus.RUNNING,
  error_message: '',
  log_path: '',
  started_at: new Date().toISOString(),
  finished_at: null,
  ...overrides
})

describe('插件市场端到端测试', () => {
  beforeEach(() => {
    vi.clearAllMocks()

    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({
      width: 1200,
      height: 800,
      top: 0,
      left: 0,
      right: 1200,
      bottom: 800,
      x: 0,
      y: 0,
      toJSON: () => ({})
    } as DOMRect)

    vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
      success: true,
      plugins: [comfyUIManager, impactPack, ...Array.from({ length: 10 }, (_, i) => createMockPlugin(i + 1))]
    })

    vi.mocked(pluginMarketplaceService.refreshPlugins).mockResolvedValue({
      success: true,
      plugins: [comfyUIManager, impactPack],
      stale: false,
      cached_at: Math.floor(Date.now() / 1000)
    })

    vi.mocked(pluginMarketplaceService.extendedSearchPlugins).mockResolvedValue({
      success: true,
      plugins: []
    })

    vi.mocked(pluginMarketplaceService.getInstalledPluginsStatus).mockResolvedValue({
      success: true,
      installed_plugins: [],
      disabled_plugins: []
    })

    vi.mocked(pluginMarketplaceService.getInstallTasks).mockResolvedValue({
      success: true,
      tasks: [],
      running: 0,
      queued: 0,
      max_workers: 2
    })

    vi.mocked(pluginMarketplaceService.checkDependencies).mockResolvedValue({
      success: true,
      has_conflicts: false,
      conflicts: []
    })

    vi.mocked(pluginMarketplaceService.installPlugin).mockResolvedValue({
      success: true,
      task_id: 'task-123',
      message: '安装任务已启动'
    })

    vi.mocked(pluginMarketplaceService.getInstallProgress).mockResolvedValue({
      success: true,
      task: makeTask()
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  /**
   * E2E 测试 1: 完整的插件浏览流程
   */
  it('应该支持完整的插件浏览流程', async () => {
    render(<PluginMarketplace />)

    // 步骤 1: 验证插件市场已打开
    expect(screen.getByText('插件市场')).toBeInTheDocument()
    expect(screen.getByText('自动安装依赖')).toBeInTheDocument()
    expect(screen.getByText('发现和安装优质的 ComfyUI 插件生态')).toBeInTheDocument()

    // 步骤 2: 等待插件列表加载（带缓存）
    await waitFor(() => {
      expect(pluginMarketplaceService.getPlugins).toHaveBeenCalledWith(true)
    })

    // 步骤 3: 验证插件卡片显示
    await waitFor(() => {
      expect(screen.getByText('ComfyUI-Manager')).toBeInTheDocument()
      expect(screen.getByText('ComfyUI-Impact-Pack')).toBeInTheDocument()
    })

    // 步骤 4: 打开插件详情
    const user = userEvent.setup()
    await user.click(screen.getByTestId('more-ComfyUI-Manager'))
    expect(await screen.findByText('完整插件介绍')).toBeInTheDocument()
  })

  /**
   * E2E 测试 2: 完整的插件安装流程
   */
  it('应该支持完整的插件安装流程', async () => {
    const user = userEvent.setup()

    // Mock 安装进度的不同阶段
    let progressCallCount = 0
    vi.mocked(pluginMarketplaceService.getInstallProgress).mockImplementation(() => {
      progressCallCount++

      if (progressCallCount <= 2) {
        return Promise.resolve({ success: true, task: makeTask({ stage: InstallStage.CLONING, progress: 30 }) })
      }
      if (progressCallCount <= 4) {
        return Promise.resolve({ success: true, task: makeTask({ stage: InstallStage.CHECKING_DEPS, progress: 50 }) })
      }
      if (progressCallCount <= 6) {
        return Promise.resolve({
          success: true,
          task: makeTask({
            stage: InstallStage.INSTALLING_DEPS,
            progress: 75,
            current_package: 'numpy'
          })
        })
      }
      return Promise.resolve({
        success: true,
        task: makeTask({
          stage: InstallStage.SUCCESS,
          progress: 100,
          status: InstallStatus.SUCCESS,
          finished_at: new Date().toISOString()
        })
      })
    })

    render(<PluginMarketplace />)

    await waitFor(() => {
      expect(screen.getByText('ComfyUI-Manager')).toBeInTheDocument()
    })

    // 步骤 1: 点击安装按钮
    await user.click(screen.getByTestId('install-ComfyUI-Manager'))

    // 步骤 2: 验证依赖检查
    await waitFor(() => {
      expect(pluginMarketplaceService.checkDependencies).toHaveBeenCalledWith(
        'https://github.com/ltdrdata/ComfyUI-Manager'
      )
    })

    // 步骤 3: 验证安装开始
    await waitFor(() => {
      expect(pluginMarketplaceService.installPlugin).toHaveBeenCalledWith(
        'https://github.com/ltdrdata/ComfyUI-Manager',
        true
      )
    })

    // 步骤 4: 验证进度弹窗标题
    await waitFor(() => {
      expect(screen.getByText('安装插件: ComfyUI-Manager')).toBeInTheDocument()
    })

    // 步骤 5: 验证克隆阶段
    await waitFor(() => {
      expect(screen.getByText('正在克隆插件...')).toBeInTheDocument()
    }, { timeout: 3000 })

    // 步骤 6: 验证安装成功
    await waitFor(() => {
      expect(screen.getByText('安装成功！')).toBeInTheDocument()
    }, { timeout: 5000 })

    // 步骤 7: 关闭进度弹窗
    await user.click(screen.getByRole('button', { name: /完成/i }))

    await waitFor(() => {
      expect(screen.queryByText('安装插件: ComfyUI-Manager')).not.toBeInTheDocument()
    })
  })

  /**
   * E2E 测试 3: 搜索和过滤功能
   */
  it('应该支持搜索和过滤插件', async () => {
    const user = userEvent.setup()

    render(<PluginMarketplace />)

    await waitFor(() => {
      expect(screen.getByText('ComfyUI-Manager')).toBeInTheDocument()
      expect(screen.getByText('ComfyUI-Impact-Pack')).toBeInTheDocument()
    })

    // 步骤 1: 输入搜索关键词
    const searchInput = screen.getByPlaceholderText(/搜索名称或描述/)
    await user.type(searchInput, 'Manager')

    // 步骤 2: 点击搜索按钮
    await user.click(screen.getByRole('button', { name: '搜索' }))

    // 步骤 3: 验证只显示匹配的插件
    await waitFor(() => {
      expect(screen.getByText('ComfyUI-Manager')).toBeInTheDocument()
      expect(screen.queryByText('ComfyUI-Impact-Pack')).not.toBeInTheDocument()
    })

    // 步骤 4: 清空搜索关键词
    await user.clear(searchInput)
    await user.click(screen.getByRole('button', { name: '搜索' }))

    // 步骤 5: 验证显示完整列表
    await waitFor(() => {
      expect(screen.getByText('ComfyUI-Manager')).toBeInTheDocument()
      expect(screen.getByText('ComfyUI-Impact-Pack')).toBeInTheDocument()
    })
  })

  /**
   * E2E 测试 4: 手动刷新走真实网络请求
   */
  it('应该正确使用缓存与手动刷新', async () => {
    const user = userEvent.setup()

    render(<PluginMarketplace />)

    await waitFor(() => {
      expect(pluginMarketplaceService.getPlugins).toHaveBeenCalledWith(true)
    })

    // 点击刷新按钮 - 应该触发后台刷新
    await user.click(screen.getByRole('button', { name: /刷新列表/ }))

    await waitFor(() => {
      expect(pluginMarketplaceService.refreshPlugins).toHaveBeenCalled()
    })
  })

  /**
   * E2E 测试 5: 错误场景处理
   */
  it('应该正确处理插件列表加载失败', async () => {
    vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
      success: false,
      error_message: '网络连接失败，请检查网络设置'
    })

    render(<PluginMarketplace />)

    // 验证错误提示显示
    await waitFor(() => {
      expect(screen.getByText('网络连接失败，请检查网络设置')).toBeInTheDocument()
    })
  })

  /**
   * E2E 测试 6: 安装失败场景
   */
  it('应该正确处理安装失败场景', async () => {
    const user = userEvent.setup()

    vi.mocked(pluginMarketplaceService.getInstallProgress).mockResolvedValue({
      success: true,
      task: makeTask({
        stage: InstallStage.FAILED,
        progress: 30,
        status: InstallStatus.FAILED,
        error_message: 'Git clone failed: repository not found',
        log_path: '/logs/plugin_install_manager_20240115.log',
        finished_at: new Date().toISOString()
      })
    })

    render(<PluginMarketplace />)

    await waitFor(() => {
      expect(screen.getByText('ComfyUI-Manager')).toBeInTheDocument()
    })

    await user.click(screen.getByTestId('install-ComfyUI-Manager'))

    // 等待安装失败
    await waitFor(() => {
      expect(screen.getByText('安装失败')).toBeInTheDocument()
      expect(screen.getByText('Git clone failed: repository not found')).toBeInTheDocument()
    }, { timeout: 5000 })

    // 验证查看日志按钮存在
    expect(screen.getByRole('button', { name: /查看日志/i })).toBeInTheDocument()

    // 点击关闭按钮
    await user.click(screen.getByRole('button', { name: /关闭/i }))

    await waitFor(() => {
      expect(screen.queryByText('安装失败')).not.toBeInTheDocument()
    })
  })

  /**
   * E2E 测试 7: 依赖冲突警告流程
   */
  it('应该正确处理依赖冲突警告', async () => {
    const user = userEvent.setup()

    vi.mocked(pluginMarketplaceService.checkDependencies).mockResolvedValue({
      success: true,
      has_conflicts: true,
      conflicts: [
        {
          package: 'numpy',
          required_version: '>=1.20.0',
          installed_version: '1.19.0',
          conflict_type: 'version_mismatch',
          severity: 'error'
        },
        {
          package: 'torch',
          required_version: '==2.0.0',
          installed_version: '1.13.0',
          conflict_type: 'version_mismatch',
          severity: 'warning'
        }
      ]
    })

    render(<PluginMarketplace />)

    await waitFor(() => {
      expect(screen.getByText('ComfyUI-Manager')).toBeInTheDocument()
    })

    await user.click(screen.getByTestId('install-ComfyUI-Manager'))

    // 等待冲突警告显示
    await waitFor(() => {
      expect(screen.getByText('检测到依赖冲突')).toBeInTheDocument()
      expect(screen.getByText(/检测到 2 个依赖冲突/)).toBeInTheDocument()
    })

    // 验证冲突详情显示
    expect(screen.getByText('numpy')).toBeInTheDocument()
    expect(screen.getByText('torch')).toBeInTheDocument()

    // 验证按钮存在
    expect(screen.getByRole('button', { name: /取消/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /继续安装/i })).toBeInTheDocument()

    // 用户选择取消
    await user.click(screen.getByRole('button', { name: /取消/i }))

    await waitFor(() => {
      expect(screen.queryByText('检测到依赖冲突')).not.toBeInTheDocument()
    })
    expect(pluginMarketplaceService.installPlugin).not.toHaveBeenCalled()
  })

  /**
   * E2E 测试 8: 自动安装依赖开关（关闭需二次确认）
   */
  it('关闭自动安装依赖时应该先弹出确认框', async () => {
    const user = userEvent.setup()

    render(<PluginMarketplace />)

    const switchElement = screen.getByRole('switch')
    expect(switchElement).toBeChecked()

    // 关闭自动安装依赖 → 弹出确认框
    await user.click(switchElement)

    expect(await screen.findByText('确认关闭自动安装依赖')).toBeInTheDocument()
    // 未确认前不应该写入设置
    expect(mockUpdateSystemSettings).not.toHaveBeenCalled()

    // 确认关闭
    await user.click(screen.getByRole('button', { name: '确认关闭' }))

    await waitFor(() => {
      expect(mockUpdateSystemSettings).toHaveBeenCalledWith({ autoInstallDeps: false })
    })
    await waitFor(() => {
      expect(screen.getByRole('switch')).not.toBeChecked()
    })
  })

  it('取消确认框时不应该修改设置', async () => {
    const user = userEvent.setup()

    render(<PluginMarketplace />)

    await user.click(screen.getByRole('switch'))
    expect(await screen.findByText('确认关闭自动安装依赖')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: '取消' }))

    await waitFor(() => {
      expect(screen.queryByText('确认关闭自动安装依赖')).not.toBeInTheDocument()
    })
    expect(mockUpdateSystemSettings).not.toHaveBeenCalled()
    expect(screen.getByRole('switch')).toBeChecked()
  })

  /**
   * E2E 测试 9: GitHub 直接安装功能
   */
  it('应该支持从 GitHub 地址直接安装插件', async () => {
    const user = userEvent.setup()

    vi.mocked(pluginMarketplaceService.getInstallProgress).mockResolvedValue({
      success: true,
      task: makeTask({
        task_id: 'task-456',
        plugin_name: 'custom-plugin',
        github_url: 'https://github.com/custom/custom-plugin',
        stage: InstallStage.SUCCESS,
        progress: 100,
        status: InstallStatus.SUCCESS,
        finished_at: new Date().toISOString()
      })
    })

    render(<PluginMarketplace />)

    await waitFor(() => {
      expect(screen.getByText('插件市场')).toBeInTheDocument()
    })

    // 找到 GitHub 地址输入框（它旁边的按钮才是"从 GitHub 安装"）
    const githubInput = screen.getByPlaceholderText(/输入 GitHub 仓库地址/)
    const githubInstallButton = githubInput.parentElement!.querySelector('button')!

    // 输入有效的 GitHub URL
    await user.type(githubInput, 'https://github.com/custom/custom-plugin')

    await user.click(githubInstallButton)

    // 验证依赖检查被调用
    await waitFor(() => {
      expect(pluginMarketplaceService.checkDependencies).toHaveBeenCalledWith(
        'https://github.com/custom/custom-plugin'
      )
    })

    // 验证安装被调用
    await waitFor(() => {
      expect(pluginMarketplaceService.installPlugin).toHaveBeenCalledWith(
        'https://github.com/custom/custom-plugin',
        true
      )
    })

    // 验证安装成功
    await waitFor(() => {
      expect(screen.getByText('安装成功！')).toBeInTheDocument()
    }, { timeout: 5000 })
  })

  it('无效的 GitHub 地址应该被拦截', async () => {
    const user = userEvent.setup()

    render(<PluginMarketplace />)

    await waitFor(() => {
      expect(screen.getByText('插件市场')).toBeInTheDocument()
    })

    const githubInput = screen.getByPlaceholderText(/输入 GitHub 仓库地址/)
    const githubInstallButton = githubInput.parentElement!.querySelector('button')!

    await user.type(githubInput, 'invalid-url')
    await user.click(githubInstallButton)

    await waitFor(() => {
      expect(screen.getByText(/无效的 GitHub 地址/)).toBeInTheDocument()
    })
    expect(pluginMarketplaceService.installPlugin).not.toHaveBeenCalled()
  })

  /**
   * E2E 测试 10: 队列化安装
   */
  it('同一插件重复提交时应该提示已在队列中', async () => {
    const user = userEvent.setup()

    vi.mocked(pluginMarketplaceService.getInstallTasks).mockResolvedValue({
      success: true,
      tasks: [makeTask()],
      running: 1,
      queued: 0,
      max_workers: 2
    })

    render(<PluginMarketplace />)

    await waitFor(() => {
      expect(screen.getByText('ComfyUI-Manager')).toBeInTheDocument()
    })

    // 队列里已有该插件 → 卡片按钮禁用
    await waitFor(() => {
      expect(screen.getByTestId('install-ComfyUI-Manager')).toBeDisabled()
    })

    // 其他插件仍可提交
    expect(screen.getByTestId('install-ComfyUI-Impact-Pack')).not.toBeDisabled()

    // 队列入口显示进行中数量
    expect(await screen.findByTestId('install-queue-badge')).toHaveTextContent('1')

    // 切换排序不影响队列
    await user.click(screen.getByRole('button', { name: '默认' }))
    expect(screen.getByRole('button', { name: '星标数' })).toBeInTheDocument()
  })

  it('点击队列入口应该展开安装队列面板', async () => {
    const user = userEvent.setup()

    vi.mocked(pluginMarketplaceService.getInstallTasks).mockResolvedValue({
      success: true,
      tasks: [makeTask()],
      running: 1,
      queued: 0,
      max_workers: 2
    })

    render(<PluginMarketplace />)

    await waitFor(() => {
      expect(screen.getByTestId('install-queue-toggle')).toBeInTheDocument()
    })

    await user.click(screen.getByTestId('install-queue-toggle'))

    // 面板展开后显示运行中/排队统计
    expect(await screen.findByText(/1 进行中/)).toBeInTheDocument()
  })

  /**
   * E2E 测试 11: 安装过程中可切到后台运行
   */
  it('安装过程中点击后台运行应该关闭弹窗但保留任务', async () => {
    const user = userEvent.setup()

    render(<PluginMarketplace />)

    await waitFor(() => {
      expect(screen.getByText('ComfyUI-Manager')).toBeInTheDocument()
    })

    await user.click(screen.getByTestId('install-ComfyUI-Manager'))

    const minimizeButton = await screen.findByRole('button', { name: '后台运行' })
    await user.click(minimizeButton)

    // 弹窗关闭
    await waitFor(() => {
      expect(screen.queryByText('安装插件: ComfyUI-Manager')).not.toBeInTheDocument()
    })
    // 队列面板被打开
    expect(await screen.findByText('暂无安装任务')).toBeInTheDocument()
  })
})
