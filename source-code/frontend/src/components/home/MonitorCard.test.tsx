/**
 * MonitorCard 组件单元测试
 */

import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import { Cpu } from 'lucide-react'
import { MonitorCard, MonitorCardProps } from './MonitorCard'

/**
 * 数值与单位渲染在两个相邻节点里（{value}<span>{unit}</span>），
 * getByText 无法匹配拼接文本，因此直接读取数值容器的 textContent 断言。
 */
const getValueText = (container: HTMLElement): string => {
  const valueEl = container.querySelector('.text-2xl')
  return valueEl?.textContent ?? ''
}

/** 进度条轨道（组件使用语义色 bg-border-subtle，高度 h-1.5） */
const PROGRESS_TRACK_SELECTOR = '.h-1\\.5.bg-border-subtle'

describe('MonitorCard 组件', () => {
  describe('基本渲染', () => {
    it('应该正确渲染标签和数值', () => {
      const { container } = render(
        <MonitorCard
          label="CPU占用"
          value={75}
          unit="%"
          color="green"
          icon={Cpu}
        />
      )
      
      expect(screen.getByText('CPU占用')).toBeInTheDocument()
      expect(getValueText(container)).toBe('75%')
    })

    it('当数值为 null 时应该显示 "--"', () => {
      render(
        <MonitorCard
          label="GPU温度"
          value={null}
          unit="°C"
          color="red"
          icon={Cpu}
        />
      )
      
      expect(screen.getByText('GPU温度')).toBeInTheDocument()
      expect(screen.getByText('--')).toBeInTheDocument()
    })

    it('应该渲染图标', () => {
      const { container } = render(
        <MonitorCard
          label="内存"
          value={50}
          unit="%"
          color="blue"
          icon={Cpu}
        />
      )
      
      // 验证 SVG 图标存在
      const icon = container.querySelector('svg')
      expect(icon).toBeInTheDocument()
    })
  })

  describe('进度条', () => {
    it('默认应该显示进度条', () => {
      const { container } = render(
        <MonitorCard
          label="CPU占用"
          value={75}
          unit="%"
          color="green"
          icon={Cpu}
        />
      )
      
      // 查找进度条容器
      const progressContainer = container.querySelector(PROGRESS_TRACK_SELECTOR)
      expect(progressContainer).toBeInTheDocument()
    })

    it('当 showProgressBar 为 false 时不应该显示进度条', () => {
      const { container } = render(
        <MonitorCard
          label="CPU温度"
          value={75}
          unit="°C"
          color="green"
          icon={Cpu}
          showProgressBar={false}
        />
      )
      
      const progressContainer = container.querySelector(PROGRESS_TRACK_SELECTOR)
      expect(progressContainer).not.toBeInTheDocument()
    })

    it('当数值为 null 时不应该显示进度条', () => {
      const { container } = render(
        <MonitorCard
          label="GPU占用"
          value={null}
          unit="%"
          color="green"
          icon={Cpu}
        />
      )
      
      const progressContainer = container.querySelector(PROGRESS_TRACK_SELECTOR)
      expect(progressContainer).not.toBeInTheDocument()
    })

    it('进度条宽度应该正确反映数值', () => {
      const { container } = render(
        <MonitorCard
          label="CPU占用"
          value={75}
          unit="%"
          color="green"
          icon={Cpu}
        />
      )
      
      const progressBar = container.querySelector('.h-full')
      expect(progressBar).toHaveStyle({ width: '75%' })
    })

    it('进度条宽度不应该超过 100%', () => {
      const { container } = render(
        <MonitorCard
          label="CPU占用"
          value={150}
          unit="%"
          color="green"
          icon={Cpu}
        />
      )
      
      const progressBar = container.querySelector('.h-full')
      expect(progressBar).toHaveStyle({ width: '100%' })
    })
  })

  describe('样式类', () => {
    it('卡片应该有悬停效果类', () => {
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
      expect(card.className).toContain('hover:shadow-lg')
      expect(card.className).toContain('hover:scale-105')
      expect(card.className).toContain('transition-all')
    })

    it('应该使用语义化主题色（深浅色自适应）', () => {
      const { container } = render(
        <MonitorCard
          label="CPU占用"
          value={75}
          unit="%"
          color="green"
          icon={Cpu}
        />
      )
      
      // 组件不再使用 dark: 前缀类，改用随主题切换的语义 token
      const card = container.firstChild as HTMLElement
      expect(card.className).toContain('bg-surface')
      expect(card.className).toContain('border-border-subtle')
      expect(card.className).not.toContain('dark:')
    })
  })

  describe('不同单位', () => {
    it('应该正确显示百分比单位', () => {
      const { container } = render(
        <MonitorCard
          label="CPU占用"
          value={75}
          unit="%"
          color="green"
          icon={Cpu}
        />
      )
      
      expect(getValueText(container)).toBe('75%')
    })

    it('应该正确显示功率单位', () => {
      const { container } = render(
        <MonitorCard
          label="CPU功率"
          value={65}
          unit="W"
          color="yellow"
          icon={Cpu}
        />
      )
      
      expect(getValueText(container)).toBe('65W')
    })

    it('应该正确显示温度单位', () => {
      const { container } = render(
        <MonitorCard
          label="CPU温度"
          value={72}
          unit="°C"
          color="orange"
          icon={Cpu}
        />
      )
      
      expect(getValueText(container)).toBe('72°C')
    })
  })

  describe('边界情况', () => {
    it('应该处理数值为 0', () => {
      const { container } = render(
        <MonitorCard
          label="CPU占用"
          value={0}
          unit="%"
          color="green"
          icon={Cpu}
        />
      )
      
      expect(getValueText(container)).toBe('0%')
    })

    it('应该处理小数值', () => {
      const { container } = render(
        <MonitorCard
          label="CPU占用"
          value={75.5}
          unit="%"
          color="green"
          icon={Cpu}
        />
      )
      
      expect(getValueText(container)).toBe('75.5%')
    })

    it('应该处理极大的数值', () => {
      const { container } = render(
        <MonitorCard
          label="CPU占用"
          value={999}
          unit="%"
          color="green"
          icon={Cpu}
        />
      )
      
      expect(getValueText(container)).toBe('999%')
    })
  })
})
