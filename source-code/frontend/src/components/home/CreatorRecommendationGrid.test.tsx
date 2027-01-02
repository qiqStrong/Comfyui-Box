/**
 * CreatorRecommendationGrid 组件测试
 */

import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import { CreatorRecommendationGrid } from './CreatorRecommendationGrid'

/** 组件内置的推荐创作者名单（与 CreatorRecommendationGrid.tsx 保持一致） */
const EXPECTED_CREATORS = [
  '诶-阿伟哥',
  '乔巴大战Comfyui',
  '早点睡觉',
  '六斤 AIGC',
  '初阳AIAgent',
  'ComfyUI 官方',
  'Civitai',
  'Hugging Face',
]

describe('CreatorRecommendationGrid', () => {
  // 基本渲染测试
  describe('基本渲染', () => {
    it('应该正确渲染组件', () => {
      const { container } = render(<CreatorRecommendationGrid />)

      // 组件本身不再渲染标题（标题已上移到 HomePage），只渲染创作者网格
      const grid = container.firstChild as HTMLElement
      expect(grid).toBeInTheDocument()
      expect(grid.className).toContain('grid')
      expect(screen.getByText('诶-阿伟哥')).toBeInTheDocument()
    })

    it('应该渲染全部 8 位创作者', () => {
      render(<CreatorRecommendationGrid />)

      EXPECTED_CREATORS.forEach(name => {
        expect(screen.getByText(name)).toBeInTheDocument()
      })
    })

    it('每张卡片应该渲染平台图标', () => {
      const { container } = render(<CreatorRecommendationGrid />)

      // 每位创作者至少有一个平台图标 svg
      const svgs = container.querySelectorAll('svg')
      expect(svgs.length).toBeGreaterThanOrEqual(EXPECTED_CREATORS.length)
    })
  })

  // 数据展示测试
  describe('数据展示', () => {
    it('应该展示全部创作者名称', () => {
      render(<CreatorRecommendationGrid />)

      expect(screen.getByText('诶-阿伟哥')).toBeInTheDocument()
      expect(screen.getByText('乔巴大战Comfyui')).toBeInTheDocument()
      expect(screen.getByText('ComfyUI 官方')).toBeInTheDocument()
      expect(screen.getByText('Civitai')).toBeInTheDocument()
      expect(screen.getByText('Hugging Face')).toBeInTheDocument()
    })

    it('应该正确渲染每个创作者的信息', () => {
      render(<CreatorRecommendationGrid />)

      // 验证第一个创作者的完整信息
      expect(screen.getByText('诶-阿伟哥')).toBeInTheDocument()
      expect(screen.getByText('ComfyUI最好用的提示词插件作者')).toBeInTheDocument()

      // 验证头像
      const avatar = screen.getByAltText('诶-阿伟哥')
      expect(avatar).toBeInTheDocument()
      expect(avatar).toHaveAttribute('src', '/avatars/weige.jpg')
    })
  })

  // 布局测试
  describe('布局测试', () => {
    it('应该使用网格布局', () => {
      const { container } = render(<CreatorRecommendationGrid />)

      // 查找网格容器
      const gridContainer = container.querySelector('.grid')
      expect(gridContainer).toBeInTheDocument()
    })

    it('应该有正确的响应式类名', () => {
      const { container } = render(<CreatorRecommendationGrid />)

      // 组件当前为固定 5 列 Bento 布局
      const gridContainer = container.querySelector('.grid')
      expect(gridContainer).toHaveClass('grid-cols-5')
    })

    it('应该有正确的间距', () => {
      const { container } = render(<CreatorRecommendationGrid />)

      // 验证网格间距（横向 gap-x-4 / 纵向 gap-y-5）
      const gridContainer = container.querySelector('.grid')
      expect(gridContainer).toHaveClass('gap-x-4')
      expect(gridContainer).toHaveClass('gap-y-5')
    })
  })

  // 样式测试
  describe('样式测试', () => {
    it('应该支持自定义 className', () => {
      const { container } = render(<CreatorRecommendationGrid className="custom-class" />)

      // 网格容器应该有自定义类名
      const card = container.firstChild
      expect(card).toHaveClass('custom-class')
    })

    it('应该处理空 className', () => {
      const { container } = render(<CreatorRecommendationGrid className="" />)

      // 应该正常渲染，且仍保留内置网格类
      const grid = container.firstChild as HTMLElement
      expect(grid).toHaveClass('grid', 'grid-cols-5')
      expect(screen.getByText('诶-阿伟哥')).toBeInTheDocument()
    })

    it('应该处理未定义的 className', () => {
      const { container } = render(<CreatorRecommendationGrid />)

      const grid = container.firstChild as HTMLElement
      expect(grid).toHaveClass('grid', 'grid-cols-5')
      expect(screen.getByText('诶-阿伟哥')).toBeInTheDocument()
    })
  })

  // 组件集成测试
  describe('组件集成', () => {
    it('应该正确集成 CreatorCard 组件', () => {
      render(<CreatorRecommendationGrid />)

      // 验证 CreatorCard 的关键元素存在
      // 每个创作者应该有头像、名称、描述
      const avatars = screen.getAllByRole('img')
      expect(avatars).toHaveLength(EXPECTED_CREATORS.length)
    })

    it('每个创作者卡片应该可点击', () => {
      const { container } = render(<CreatorRecommendationGrid />)

      // 查找所有可点击的创作者卡片
      const clickableCards = container.querySelectorAll('[role="button"], .cursor-pointer')
      expect(clickableCards.length).toBeGreaterThanOrEqual(EXPECTED_CREATORS.length)
    })
  })

  // 深色主题测试
  describe('深色主题', () => {
    it('应该使用语义化主题色（深浅色自适应）', () => {
      const { container } = render(<CreatorRecommendationGrid />)

      // 组件不再使用 dark: 前缀类，卡片改用随主题切换的语义 token
      const card = container.querySelector('.bg-surface-hover')
      expect(card).toBeInTheDocument()
      expect(container.querySelector('[class*="dark:"]')).not.toBeInTheDocument()
    })
  })
})
