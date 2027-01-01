/**
 * VersionTabs 组件测试
 */

import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent, within } from '@testing-library/react'
import { VersionTabs } from './VersionTabs'

// Mock i18next
vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const translations: Record<string, string> = {
        'version.stable': '稳定版',
        'version.dev': '开发版',
      }
      return translations[key] || key
    },
  }),
}))

describe('VersionTabs', () => {
  it('应该渲染稳定版和开发版标签', () => {
    const onTabChange = vi.fn()
    render(
      <VersionTabs
        activeTab="stable"
        onTabChange={onTabChange}
      />
    )

    expect(screen.getByText('稳定版')).toBeInTheDocument()
    expect(screen.getByText('开发版')).toBeInTheDocument()
  })

  it('应该显示版本数量', () => {
    const onTabChange = vi.fn()
    render(
      <VersionTabs
        activeTab="stable"
        onTabChange={onTabChange}
        stableCount={10}
        devCount={5}
      />
    )

    // 数量以独立徽标渲染（无括号），激活项与未激活项样式不同
    const stableButton = screen.getByText('稳定版').closest('button') as HTMLElement
    const devButton = screen.getByText('开发版').closest('button') as HTMLElement
    expect(within(stableButton).getByText('10')).toBeInTheDocument()
    expect(within(devButton).getByText('5')).toBeInTheDocument()
  })

  it('应该高亮激活的标签', () => {
    const onTabChange = vi.fn()
    render(
      <VersionTabs
        activeTab="stable"
        onTabChange={onTabChange}
      />
    )

    const stableButton = screen.getByText('稳定版').closest('button')
    const devButton = screen.getByText('开发版').closest('button')
    // 激活态使用语义 token：primary 高亮；未激活项不应带该高亮类
    expect(stableButton).toHaveClass('text-primary')
    expect(devButton).not.toHaveClass('text-primary')
  })

  it('应该在点击标签时调用 onTabChange', () => {
    const onTabChange = vi.fn()
    render(
      <VersionTabs
        activeTab="stable"
        onTabChange={onTabChange}
      />
    )

    const devButton = screen.getByText('开发版')
    fireEvent.click(devButton)

    expect(onTabChange).toHaveBeenCalledWith('dev')
  })

  it('应该显示激活指示器', () => {
    const onTabChange = vi.fn()
    const { container } = render(
      <VersionTabs
        activeTab="stable"
        onTabChange={onTabChange}
      />
    )

    // 激活项的数量徽标使用 bg-primary，未激活项使用 bg-muted
    const indicators = container.querySelectorAll('.bg-primary')
    expect(indicators.length).toBe(1)
    expect(container.querySelectorAll('.bg-warning').length).toBe(0)
  })

  it('开发版标签应该使用黄色指示器', () => {
    const onTabChange = vi.fn()
    const { container } = render(
      <VersionTabs
        activeTab="dev"
        onTabChange={onTabChange}
      />
    )

    // 开发版激活态使用语义 warning token（替代旧的 bg-yellow-500）
    const indicator = container.querySelector('.bg-warning')
    expect(indicator).toBeInTheDocument()
    expect(container.querySelectorAll('.bg-primary').length).toBe(0)
  })
})
