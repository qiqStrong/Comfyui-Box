/**
 * SideBar 两级菜单渲染与交互测试
 * 覆盖：分组渲染、分组折叠/展开、当前路由分组自动展开、菜单导航、折叠为图标模式
 */

import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { SideBar } from '@/components/layout/SideBar'
import { SIDEBAR_GROUP_STORAGE_KEY } from '@/components/layout/sidebarMenuConfig'

const markAsViewedMock = vi.hoisted(() => vi.fn())
const reorderModulesMock = vi.hoisted(() => vi.fn())
const saveConfigMock = vi.hoisted(() => vi.fn().mockResolvedValue(true))

vi.mock('@/services/bridge', () => ({
  bridgeService: {
    // 版本号请求保持 pending，避免测试结束后的异步 setState 触发 act 警告
    getAppVersion: vi.fn().mockReturnValue(new Promise(() => {})),
    beginWindowDrag: vi.fn().mockResolvedValue(undefined),
  },
}))

vi.mock('@/hooks/useWindowDrag', () => ({
  useWindowDrag: () => ({ onMouseDown: vi.fn() }),
}))

vi.mock('@/hooks/useToast', () => ({
  useToast: () => ({ success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() }),
}))

vi.mock('@/stores/useModuleConfigStore', () => ({
  useModuleConfigStore: () => ({
    isModuleEnabled: () => true,
    modules: {},
    reorderModules: reorderModulesMock,
    saveConfig: saveConfigMock,
  }),
}))

vi.mock('@/stores/useEnvStore', () => ({
  useEnvStore: () => ({ currentEnvId: 'env-1' }),
}))

vi.mock('@/stores/usePluginUpdateBadgeStore', () => ({
  usePluginUpdateBadgeStore: (selector: (state: Record<string, unknown>) => unknown) =>
    selector({ markAsViewed: markAsViewedMock, badgeEnabled: false, badgeStates: {} }),
}))

vi.mock('@/stores/useAppUpdateStore', () => ({
  useAppUpdateStore: () => ({
    hasUpdate: false,
    hasViewed: false,
    markAsViewed: vi.fn(),
  }),
}))

vi.mock('@/stores/useProcessStore', () => ({
  useProcessStore: () => ({
    showWorkspaceIframe: false,
    setShowWorkspaceIframe: vi.fn(),
  }),
}))

function LocationProbe() {
  const location = useLocation()
  return <div data-testid="current-path">{location.pathname}</div>
}

function renderSideBar(initialPath = '/') {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <SideBar />
      <LocationProbe />
    </MemoryRouter>
  )
}

describe('SideBar - 两级分组菜单', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    saveConfigMock.mockResolvedValue(true)
    vi.mocked(window.localStorage.getItem).mockReturnValue(null)
    vi.mocked(window.localStorage.setItem).mockImplementation(() => {})
  })

  it('渲染一级分组标题与二级菜单项', () => {
    renderSideBar()

    expect(screen.getByText('环境与依赖')).toBeInTheDocument()
    expect(screen.getByText('插件')).toBeInTheDocument()
    expect(screen.getByText('创作')).toBeInTheDocument()
    expect(screen.getByText('监控')).toBeInTheDocument()

    expect(screen.getByText('核心管理')).toBeInTheDocument()
    expect(screen.getByText('插件市场')).toBeInTheDocument()
    expect(screen.getByText('提示词库')).toBeInTheDocument()
    expect(screen.getByText('监控中心')).toBeInTheDocument()
  })

  it('点击分组标题可以折叠和展开该分组', () => {
    renderSideBar()

    const pluginsTrigger = screen.getByRole('button', { name: '插件' })
    expect(screen.getByText('插件市场')).toBeInTheDocument()

    fireEvent.click(pluginsTrigger)
    expect(screen.queryByText('插件市场')).not.toBeInTheDocument()
    expect(screen.getByText('核心管理')).toBeInTheDocument()
    expect(window.localStorage.setItem).toHaveBeenCalledWith(
      SIDEBAR_GROUP_STORAGE_KEY,
      expect.stringContaining('"plugins":false')
    )

    fireEvent.click(pluginsTrigger)
    expect(screen.getByText('插件市场')).toBeInTheDocument()
  })

  it('当前路由所在分组被折叠时自动展开', async () => {
    vi.mocked(window.localStorage.getItem).mockReturnValue(JSON.stringify({ plugins: false }))

    renderSideBar('/plugin-market')

    expect(await screen.findByText('插件市场')).toBeInTheDocument()
    await waitFor(() => {
      expect(window.localStorage.setItem).toHaveBeenCalledWith(
        SIDEBAR_GROUP_STORAGE_KEY,
        expect.stringContaining('"plugins":true')
      )
    })
  })

  it('点击菜单项导航到对应路由，并标记插件更新已读', () => {
    renderSideBar('/')

    fireEvent.click(screen.getByText('插件管理'))
    expect(screen.getByTestId('current-path').textContent).toBe('/plugin')
    expect(markAsViewedMock).toHaveBeenCalledWith('env-1')

    fireEvent.click(screen.getByText('资产库'))
    expect(screen.getByTestId('current-path').textContent).toBe('/gallery')
  })

  it('折叠侧边栏后切换为图标模式并保留菜单项可点击', () => {
    const { container } = renderSideBar()

    fireEvent.click(screen.getByTitle('收缩侧边栏'))

    const sidebar = container.querySelector('aside[data-slot="sidebar"]')
    expect(sidebar).toHaveAttribute('data-state', 'collapsed')
    expect(sidebar).toHaveAttribute('data-collapsible', 'icon')
    // 折叠态不渲染文字标签
    expect(screen.queryByText('插件市场')).not.toBeInTheDocument()

    const pluginLink = container.querySelector('a[href="/plugin-market"]')
    expect(pluginLink).not.toBeNull()
    fireEvent.click(pluginLink!)
    expect(screen.getByTestId('current-path').textContent).toBe('/plugin-market')
  })
})
