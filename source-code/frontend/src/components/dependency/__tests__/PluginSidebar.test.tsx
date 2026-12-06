/**
 * 依赖管理 · 插件列表侧栏测试
 *
 * 这个侧栏此前没有测试，本次接入统一外壳（SidebarShell）：
 * 调宽、检索、滚动都归外壳，这里锁住「固定选项始终保留」「按插件名模糊筛」
 * 「选中项回调」三件事。
 */

import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import PluginSidebar, { type Plugin } from '../PluginSidebar'

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) =>
      options?.query ? `${key}:${String(options.query)}` : key,
    i18n: { language: 'zh-CN' }
  })
}))

const PLUGINS: Plugin[] = [
  { name: 'ComfyUI-Impact-Pack', path: '/a', hasRequirements: true, dependencyCount: 3 },
  { name: 'ComfyUI-WD14-Tagger', path: '/b', hasRequirements: true, dependencyCount: 1 },
  { name: 'rgthree-comfy', path: '/c', hasRequirements: false, dependencyCount: 0 }
]

function renderSidebar(overrides: Partial<React.ComponentProps<typeof PluginSidebar>> = {}) {
  const onSelect = vi.fn()
  const utils = render(
    <PluginSidebar
      plugins={PLUGINS}
      selectedPlugin={null}
      onSelect={onSelect}
      dependencyCounts={{ core: 12, all: 30 }}
      {...overrides}
    />
  )
  return { ...utils, onSelect }
}

describe('PluginSidebar', () => {
  it('展示标题、固定选项与全部插件', () => {
    const { container } = renderSidebar()

    expect(screen.getByText('dependency.pluginList.title')).toBeTruthy()
    expect(screen.getByText('dependency.pluginList.core')).toBeTruthy()
    expect(screen.getByText('dependency.pluginList.all')).toBeTruthy()
    expect(container.textContent).toContain('ComfyUI-Impact-Pack')
    expect(container.textContent).toContain('rgthree-comfy')
  })

  it('按插件名模糊筛选', () => {
    const { container } = renderSidebar()
    fireEvent.change(screen.getByPlaceholderText('dependency.pluginList.searchPlaceholder'), {
      target: { value: 'impact' }
    })

    expect(container.textContent).toContain('ComfyUI-Impact-Pack')
    expect(container.textContent).not.toContain('rgthree-comfy')
  })

  it('检索时固定选项（核心 / 全部）仍然保留', () => {
    renderSidebar()
    fireEvent.change(screen.getByPlaceholderText('dependency.pluginList.searchPlaceholder'), {
      target: { value: 'zzz' }
    })

    expect(screen.getByText('dependency.pluginList.core')).toBeTruthy()
    expect(screen.getByText('dependency.pluginList.all')).toBeTruthy()
  })

  it('无匹配时给提示', () => {
    renderSidebar()
    fireEvent.change(screen.getByPlaceholderText('dependency.pluginList.searchPlaceholder'), {
      target: { value: 'zzz' }
    })

    expect(screen.getByText('dependency.pluginList.noMatch:zzz')).toBeTruthy()
  })

  it('点击插件与固定选项都会回调', () => {
    const { onSelect, container } = renderSidebar()

    const pluginButton = Array.from(container.querySelectorAll('button')).find((btn) =>
      btn.textContent?.includes('ComfyUI-Impact-Pack')
    )
    fireEvent.click(pluginButton as HTMLElement)
    expect(onSelect).toHaveBeenCalledWith('ComfyUI-Impact-Pack')

    fireEvent.click(screen.getByText('dependency.pluginList.core'))
    expect(onSelect).toHaveBeenCalledWith('core')
  })

  it('加载中不显示插件项', () => {
    const { container } = renderSidebar({ loading: true })

    expect(screen.getByText('dependency.pluginList.loading')).toBeTruthy()
    expect(container.textContent).not.toContain('rgthree-comfy')
  })

  it('列表挂在可滚动容器里', () => {
    const { container } = renderSidebar()
    const scroll = container.querySelector('.overflow-auto')
    expect(scroll?.className).toContain('min-h-0')
  })
})
