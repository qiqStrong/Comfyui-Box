/**
 * FolderShortcutCard 组件单元测试
 */

import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { DndContext } from '@dnd-kit/core'
import type { FolderShortcutCardProps } from './FolderShortcutCard'
import { FolderShortcutCard } from './FolderShortcutCard'
import type { FolderShortcut } from '@/types/home'

// 注意：不再 mock react-i18next，直接使用测试环境已锁定为 zh-CN 的真实 i18n，
// 这样断言的是真实译文，能及时发现 key 变更。

// Mock openFolder API
vi.mock('@/mocks/home', () => ({
  openFolder: vi.fn(),
}))

import { openFolder } from '@/mocks/home'

describe('FolderShortcutCard 组件', () => {
  const mockShortcut: FolderShortcut = {
    id: '1',
    name: '输入',
    path: '/path/to/input',
    icon: 'FolderInput',
    order: 0,
    isDefault: true,
  }

  // 包装组件以提供 DndContext
  const renderWithDnd = (props: FolderShortcutCardProps) => {
    return render(
      <DndContext>
        <FolderShortcutCard {...props} />
      </DndContext>
    )
  }

  describe('基本渲染', () => {
    it('应该正确渲染文件夹名称', () => {
      renderWithDnd({ shortcut: mockShortcut })
      expect(screen.getByText('输入')).toBeInTheDocument()
    })

    it('应该正确渲染文件夹路径', () => {
      renderWithDnd({ shortcut: mockShortcut })
      expect(screen.getByText('/path/to/input')).toBeInTheDocument()
    })

    it('应该渲染文件夹图标', () => {
      const { container } = renderWithDnd({ shortcut: mockShortcut })
      const icon = container.querySelector('svg')
      expect(icon).toBeInTheDocument()
    })

    it('当路径为空时应该显示"请先添加环境"提示', () => {
      const emptyPathShortcut = { ...mockShortcut, path: '' }
      renderWithDnd({ shortcut: emptyPathShortcut })
      // 组件用 home.folder.addEnvFirst 文案，而不是旧的"路径未设置"
      expect(screen.getByText('请先添加环境')).toBeInTheDocument()
    })
  })

  describe('图标映射', () => {
    it('应该正确渲染 FolderInput 图标', () => {
      const { container } = renderWithDnd({ shortcut: mockShortcut })
      expect(container.querySelector('svg')).toBeInTheDocument()
    })

    it('应该正确渲染 FolderOutput 图标', () => {
      const outputShortcut = { ...mockShortcut, icon: 'FolderOutput' }
      const { container } = renderWithDnd({ shortcut: outputShortcut })
      expect(container.querySelector('svg')).toBeInTheDocument()
    })

    it('应该正确渲染 FolderCog 图标', () => {
      const cogShortcut = { ...mockShortcut, icon: 'FolderCog' }
      const { container } = renderWithDnd({ shortcut: cogShortcut })
      expect(container.querySelector('svg')).toBeInTheDocument()
    })

    it('未知图标应该使用默认 Folder 图标', () => {
      const unknownShortcut = { ...mockShortcut, icon: 'UnknownIcon' }
      const { container } = renderWithDnd({ shortcut: unknownShortcut })
      expect(container.querySelector('svg')).toBeInTheDocument()
    })
  })

  describe('点击交互', () => {
    it('点击卡片应该调用 openFolder', async () => {
      const mockOpenFolder = vi.mocked(openFolder)
      mockOpenFolder.mockResolvedValue()

      renderWithDnd({ shortcut: mockShortcut })
      
      const card = screen.getByText('输入').closest('div')?.parentElement
      if (card) {
        fireEvent.click(card)
      }

      expect(mockOpenFolder).toHaveBeenCalledWith('/path/to/input')
    })

    it('路径为空时点击应该调用 onError', () => {
      const onError = vi.fn()
      const emptyPathShortcut = { ...mockShortcut, path: '' }
      
      renderWithDnd({ shortcut: emptyPathShortcut, onError })
      
      const card = screen.getByText('输入').closest('div')?.parentElement
      if (card) {
        fireEvent.click(card)
      }

      expect(onError).toHaveBeenCalledWith('请先添加环境')
    })

    it('打开文件夹失败时应该调用 onError', async () => {
      const mockOpenFolder = vi.mocked(openFolder)
      mockOpenFolder.mockRejectedValue(new Error('文件夹不存在'))

      const onError = vi.fn()
      renderWithDnd({ shortcut: mockShortcut, onError })
      
      const card = screen.getByText('输入').closest('div')?.parentElement
      if (card) {
        fireEvent.click(card)
      }

      // 等待异步操作完成
      await vi.waitFor(() => {
        expect(onError).toHaveBeenCalled()
      })
    })
  })

  describe('禁用状态', () => {
    it('路径为空时应该有禁用样式', () => {
      const emptyPathShortcut = { ...mockShortcut, path: '' }
      const { container } = renderWithDnd({ shortcut: emptyPathShortcut })
      
      const card = container.firstChild as HTMLElement
      expect(card.className).toContain('opacity-50')
      expect(card.className).toContain('cursor-not-allowed')
    })

    it('路径有效时不应该有禁用样式', () => {
      const { container } = renderWithDnd({ shortcut: mockShortcut })
      
      const card = container.firstChild as HTMLElement
      expect(card.className).not.toContain('cursor-not-allowed')
    })
  })

  describe('拖拽功能', () => {
    it('整张卡片应该作为拖拽手柄', () => {
      const { container } = renderWithDnd({ shortcut: mockShortcut })

      // 组件已移除独立的 GripVertical 图标，改为整卡可拖拽
      // @dnd-kit 会给卡片注入 role="button" 与 aria-roledescription="sortable"
      const card = container.firstChild as HTMLElement
      expect(card).toHaveAttribute('role', 'button')
      expect(card).toHaveAttribute('aria-roledescription', 'sortable')
      expect(container.querySelector('.lucide-grip-vertical')).not.toBeInTheDocument()
    })

    it('拖拽覆盖层也应该保持可拖拽语义', () => {
      const { container } = renderWithDnd({ 
        shortcut: mockShortcut, 
        isDragOverlay: true 
      })
      
      const card = container.firstChild as HTMLElement
      expect(card).toHaveAttribute('aria-roledescription', 'sortable')
    })

    it('拖拽覆盖层应该有特殊样式', () => {
      const { container } = renderWithDnd({ 
        shortcut: mockShortcut, 
        isDragOverlay: true 
      })
      
      const card = container.firstChild as HTMLElement
      expect(card.className).toContain('shadow-2xl')
      expect(card.className).toContain('ring-2')
    })
  })

  describe('样式类', () => {
    it('卡片应该有悬停效果', () => {
      const { container } = renderWithDnd({ shortcut: mockShortcut })
      
      const card = container.firstChild as HTMLElement
      expect(card.className).toContain('hover:shadow-lg')
      // 悬停边框改用语义 token hover:border-border
      expect(card.className).toContain('hover:border-border')
    })

    it('应该使用语义化主题色（深浅色自适应）', () => {
      const { container } = renderWithDnd({ shortcut: mockShortcut })
      
      // 组件不再使用 dark: 前缀类，改用随主题切换的语义 token
      const card = container.firstChild as HTMLElement
      expect(card.className).toContain('bg-surface-hover')
      expect(card.className).toContain('border-border-subtle')
      expect(card.className).not.toContain('dark:')
    })

    it('图标容器应该有悬停缩放效果', () => {
      const { container } = renderWithDnd({ shortcut: mockShortcut })
      
      const iconContainer = container.querySelector('.group-hover\\:scale-110')
      expect(iconContainer).toBeInTheDocument()
    })
  })

  describe('边界情况', () => {
    it('应该处理长路径', () => {
      const longPathShortcut = {
        ...mockShortcut,
        path: 'C:\\Users\\Username\\Documents\\Projects\\ComfyUI\\very\\long\\path\\to\\folder',
      }
      
      renderWithDnd({ shortcut: longPathShortcut })
      expect(screen.getByText(longPathShortcut.path)).toBeInTheDocument()
    })

    it('应该处理特殊字符路径', () => {
      const specialPathShortcut = {
        ...mockShortcut,
        path: 'C:\\Users\\用户名\\文档\\ComfyUI',
      }
      
      renderWithDnd({ shortcut: specialPathShortcut })
      expect(screen.getByText(specialPathShortcut.path)).toBeInTheDocument()
    })

    it('应该处理空名称', () => {
      const emptyNameShortcut = { ...mockShortcut, name: '' }
      renderWithDnd({ shortcut: emptyNameShortcut })
      
      // 组件应该正常渲染，不会崩溃
      expect(screen.getByText('/path/to/input')).toBeInTheDocument()
    })
  })
})
