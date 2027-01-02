/**
 * 深色主题测试
 * 验证所有首页组件在深色主题下的显示效果
 *
 * 说明：项目已从 Tailwind `dark:` 前缀类迁移到 CSS 变量驱动的语义 token
 * （bg-surface / text-foreground / text-muted-foreground / border-border-subtle 等），
 * 语义 token 会随主题自动切换，因此这里断言的是「使用语义 token 且不残留 dark: 前缀类」。
 */

import { describe, it, expect } from 'vitest'
import { render } from '@testing-library/react'
import { MonitorCard } from './MonitorCard'
import { FolderShortcutCard } from './FolderShortcutCard'
import { CreatorCard } from './CreatorCard'
import { Cpu } from 'lucide-react'
import type { FolderShortcut, Creator } from '@/types/home'

describe('深色主题样式测试', () => {
  describe('MonitorCard 深色主题样式', () => {
    it('卡片背景与边框应该使用语义 token', () => {
      const { container } = render(
        <MonitorCard
          label="CPU占用"
          value={75}
          unit="%"
          color="green"
          icon={Cpu}
        />
      )

      const card = container.firstChild as HTMLElement
      expect(card.className).toContain('bg-surface')
      expect(card.className).toContain('border-border-subtle')
    })

    it('标签文本应该使用语义前景色', () => {
      const { container } = render(
        <MonitorCard
          label="CPU温度"
          value={85}
          unit="°C"
          color="orange"
          icon={Cpu}
        />
      )

      // 标签使用 text-muted-foreground，数值使用语义色 text-danger / text-warning / text-success
      const label = container.querySelector('.text-muted-foreground')
      expect(label).toBeInTheDocument()
      expect(container.querySelector('.text-danger, .text-warning, .text-success')).toBeInTheDocument()
    })

    it('进度条轨道应该使用语义边框色', () => {
      const { container } = render(
        <MonitorCard
          label="GPU占用"
          value={50}
          unit="%"
          color="blue"
          icon={Cpu}
        />
      )

      // 进度条轨道使用 bg-border-subtle
      const progressBg = container.querySelector('.h-1\\.5.bg-border-subtle')
      expect(progressBg).toBeInTheDocument()
    })
  })

  describe('FolderShortcutCard 深色主题样式', () => {
    const mockShortcut: FolderShortcut = {
      id: '1',
      name: '输入',
      path: '/path/to/input',
      icon: 'Folder',
      order: 0,
      isDefault: true,
    }

    it('卡片应该使用语义背景与悬停边框', () => {
      const { container } = render(<FolderShortcutCard shortcut={mockShortcut} />)

      const card = container.firstChild as HTMLElement
      expect(card.className).toContain('bg-surface-hover')
      expect(card.className).toContain('hover:border-border')
    })

    it('名称文本应该使用语义前景色', () => {
      const { container } = render(<FolderShortcutCard shortcut={mockShortcut} />)

      // 名称使用 text-foreground，路径使用 text-muted-foreground
      expect(container.querySelector('.text-foreground')).toBeInTheDocument()
      expect(container.querySelector('.text-muted-foreground')).toBeInTheDocument()
    })

    it('图标容器应该使用语义主色背景', () => {
      const { container } = render(<FolderShortcutCard shortcut={mockShortcut} />)

      // 图标容器使用 bg-primary/10 + border-primary/20
      const iconBg = container.querySelector('.bg-primary\\/10')
      expect(iconBg).toBeInTheDocument()
    })
  })

  describe('CreatorCard 深色主题样式', () => {
    const mockCreator: Creator = {
      id: 1,
      name: '测试创作者',
      avatar: '/avatars/test.jpg',
      description: '测试描述',
      link: 'https://example.com',
      platform: 'bilibili',
    }

    it('卡片应该使用语义悬停背景', () => {
      const { container } = render(<CreatorCard creator={mockCreator} />)

      const card = container.firstChild as HTMLElement
      expect(card.className).toContain('bg-surface-hover')
      expect(card.className).toContain('hover:bg-surface-hover/80')
    })

    it('名称文本应该使用语义前景色', () => {
      const { container } = render(<CreatorCard creator={mockCreator} />)

      expect(container.querySelector('.text-foreground')).toBeInTheDocument()
    })

    it('描述文本应该使用语义次要前景色', () => {
      const { container } = render(<CreatorCard creator={mockCreator} />)

      const secondaryText = container.querySelector('.text-muted-foreground')
      expect(secondaryText).toBeInTheDocument()
    })
  })

  describe('深色主题响应式测试', () => {
    it('MonitorCard 应该在所有断点下都使用语义 token', () => {
      const { container } = render(
        <MonitorCard
          label="测试"
          value={50}
          unit="%"
          color="blue"
          icon={Cpu}
        />
      )

      // 不应残留 Tailwind dark: 前缀类
      expect(container.querySelector('[class*="dark:"]')).not.toBeInTheDocument()
      expect(container.querySelector('.bg-surface')).toBeInTheDocument()
      expect(container.querySelector('.text-muted-foreground')).toBeInTheDocument()
    })
  })
})
