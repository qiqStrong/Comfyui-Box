/**
 * EnvManagePage 选项卡顺序测试
 *
 * Feature: environment-management-optimization
 * Property 1: 选项卡切换一致性
 * 验证需求：1.1, 1.2
 *
 * 说明：
 * - 测试环境（src/test/setup.ts）已把 i18n 锁定为 zh-CN，选项卡按钮渲染的是中文译文，
 *   而不是 i18n key。因此这里直接从 zh-CN.json 读取译文作为期望值，
 *   避免硬编码文案、也避免再次退化成「断言 key」。
 * - 选项卡由 NavIsland 渲染（Button variant="ghost"），激活态样式是
 *   `bg-foreground text-background shadow-sm`，不再使用 `border-blue-500`。
 * - NavIsland 的选项卡是纯文本按钮，不渲染任何图标。
 */

import { render, screen, fireEvent } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { BrowserRouter } from 'react-router-dom'
import EnvManagePage from '../EnvManagePage'
import { useEnvStore } from '@/stores/useEnvStore'
import zhCN from '@/i18n/locales/zh-CN.json'

// Mock useEnvStore
vi.mock('@/stores/useEnvStore')

// Mock NavigationGuardContext
vi.mock('@/contexts/NavigationGuardContext', () => ({
  useNavigationGuard: () => ({
    registerGuard: vi.fn(),
    unregisterGuard: vi.fn()
  })
}))

// Mock EnvSwitchGuardContext
vi.mock('@/contexts/EnvSwitchGuardContext', () => ({
  useEnvSwitchGuard: () => ({
    registerGuard: vi.fn(),
    unregisterGuard: vi.fn()
  })
}))

// Mock TabContainer
vi.mock('@/components/env/TabContainer', () => ({
  TabContainer: vi.fn(({ activeTab }) => (
    <div data-testid="tab-container">
      <div data-testid="active-tab">{activeTab}</div>
    </div>
  ))
}))

const TAB_LABELS = zhCN.env.tabs

// 实现（EnvManagePage.tsx）中 tabs 数组的顺序
const EXPECTED_TAB_ORDER = [
  TAB_LABELS.general,
  TAB_LABELS.acceleration,
  TAB_LABELS.modelPaths,
  TAB_LABELS.advancedEnv
] as const

describe('EnvManagePage - 选项卡顺序', () => {
  const mockEnvironment = {
    id: 'test-env-1',
    alias: '测试环境',
    general: {
      pythonPath: '/usr/bin/python',
      comfyuiPath: '/path/to/comfyui',
      version: 'main'
    },
    acceleration: {
      computeDevice: 'auto',
      vramStrategy: 'normal' as const,
      cpuOnly: false,
      gpuOnly: false,
      reserveVram: 0,
      unetPrecision: 'auto' as const,
      vaePrecision: 'fp32' as const,
      textEncPrecision: 'fp16' as const,
      attentionMode: 'flash' as const,
      disableXformers: false,
      disableSmartMemory: false,
      forceChannelsLast: false,
      cacheLru: 0,
      deterministic: false,
      fastMode: false,
      listenNetwork: false,
      listenAddress: '',
      port: 8188,
      enableCors: false,
      tlsKeyfile: '',
      tlsCertfile: '',
      baseDirectory: '',
      inputDirectory: '',
      outputDirectory: '',
      tempDirectory: '',
      userDirectory: '',
      extraModelPathsConfig: '',
      previewMethod: 'auto' as const,
      previewSize: 512,
      safeMode: false,
      enableManager: true,
      logLevel: 'INFO' as const,
      disableMetadata: false
    },
    modelPathConfigs: [],
    advancedEnvVars: '',
    createdAt: '2024-01-01T00:00:00Z',
    updatedAt: '2024-01-01T00:00:00Z'
  }

  const renderPage = () =>
    render(
      <BrowserRouter>
        <EnvManagePage />
      </BrowserRouter>
    )

  /** 按 DOM 顺序取出 NavIsland 里的选项卡按钮 */
  const getTabButtons = () => {
    const labelSet = new Set<string>(EXPECTED_TAB_ORDER)
    return screen
      .getAllByRole('button')
      .filter(button => labelSet.has(button.textContent?.trim() ?? ''))
  }

  beforeEach(() => {
    vi.mocked(useEnvStore).mockReturnValue({
      environments: [mockEnvironment],
      currentEnvId: 'test-env-1',
      loading: false,
      error: null,
      fetchEnvironments: vi.fn(),
      switchEnvironment: vi.fn(),
      saveEnvConfig: vi.fn(),
      getDependencies: vi.fn(),
      getEnvConfig: vi.fn()
    } as any)
  })

  it('应该按照正确的顺序显示选项卡：通用设置、加速与架构、模型路径、环境变量', () => {
    renderPage()

    const tabs = getTabButtons()

    // 验证选项卡数量
    expect(tabs.length).toBe(4)

    // 验证选项卡顺序（与 EnvManagePage 的 tabs 数组一致）
    expect(tabs.map(button => button.textContent?.trim())).toEqual([
      ...EXPECTED_TAB_ORDER
    ])
  })

  it('应该在点击选项卡时正确切换激活态样式', () => {
    renderPage()

    const generalTab = screen.getByRole('button', { name: TAB_LABELS.general })
    const modelPathsTab = screen.getByRole('button', { name: TAB_LABELS.modelPaths })
    const accelerationTab = screen.getByRole('button', { name: TAB_LABELS.acceleration })
    const advancedEnvTab = screen.getByRole('button', { name: TAB_LABELS.advancedEnv })

    // NavIsland 的激活态样式
    const ACTIVE = ['bg-foreground', 'text-background']
    const INACTIVE = ['text-muted-foreground']

    // 默认应该选中通用设置选项卡
    expect(generalTab).toHaveClass(...ACTIVE)
    expect(modelPathsTab).toHaveClass(...INACTIVE)

    // 点击模型路径选项卡
    fireEvent.click(modelPathsTab)
    expect(modelPathsTab).toHaveClass(...ACTIVE)
    expect(generalTab).toHaveClass(...INACTIVE)

    // 点击加速与架构选项卡
    fireEvent.click(accelerationTab)
    expect(accelerationTab).toHaveClass(...ACTIVE)
    expect(modelPathsTab).toHaveClass(...INACTIVE)

    // 点击环境变量选项卡
    fireEvent.click(advancedEnvTab)
    expect(advancedEnvTab).toHaveClass(...ACTIVE)
    expect(accelerationTab).toHaveClass(...INACTIVE)
  })

  it('选项卡按钮应该是纯文本导航（NavIsland 不渲染图标）', () => {
    renderPage()

    const tabs = getTabButtons()
    expect(tabs.length).toBe(4)

    // NavIsland 只渲染 tab.label 文本，没有任何 svg 图标
    tabs.forEach(tab => {
      expect(tab.querySelector('svg')).toBeNull()
      expect(tab.textContent?.trim()).not.toBe('')
    })
  })

  it('应该在切换选项卡时更新 TabContainer 的 activeTab 属性', () => {
    renderPage()

    // 获取 TabContainer
    const activeTabDisplay = screen.getByTestId('active-tab')

    // 默认应该是 general
    expect(activeTabDisplay.textContent).toBe('general')

    // 点击环境变量选项卡
    const advancedEnvTab = screen.getByRole('button', { name: TAB_LABELS.advancedEnv })
    fireEvent.click(advancedEnvTab)

    // 验证 activeTab 更新为 advancedEnv
    expect(activeTabDisplay.textContent).toBe('advancedEnv')
  })
})
