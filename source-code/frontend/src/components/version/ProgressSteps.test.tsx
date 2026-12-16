/**
 * ProgressSteps / VersionSwitchCard 日志框测试
 *
 * 需求（2026-12-16）：四个步骤横向放平，下面固定高度可滚动日志框，只显示版本切换日志。
 */

import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { ProgressSteps } from './ProgressSteps'
import { VersionSwitchCard } from './VersionSwitchCard'
import type { SwitchProgress } from '@/types/version'

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const translations: Record<string, string> = {
        'common.title.versionSwitch': '版本切换',
        'version.switchCoreVersion': '切换 ComfyUI 核心版本',
        'common.close': '关闭',
        'common.cancel': '取消',
      }
      return translations[key] || key
    },
  }),
}))

const baseProgress: SwitchProgress = {
  currentStep: 'dependency-install',
  steps: {
    git: { status: 'success', message: 'Git 切换成功' },
    dependencyCheck: { status: 'success', message: '检测到依赖变更' },
    dependencyInstall: { status: 'running', message: '正在安装依赖...' },
    restart: { status: 'pending', message: '等待中' },
  },
  success: null,
  message: '',
  logs: ['[17:00:01] 开始切换版本: v0.49.0 → v0.49.1', 'Collecting torch'],
}

const versionInfo = {
  id: 'abc1234',
  tag: 'v0.49.1',
  timestamp: '2026-12-16',
  message: 'test',
  type: 'stable',
} as const

describe('ProgressSteps', () => {
  it('四个步骤横向排列（一行四列）', () => {
    const { container } = render(<ProgressSteps progress={baseProgress} />)
    const grid = container.firstElementChild as HTMLElement
    expect(grid.className).toContain('grid-cols-4')
    expect(screen.getByText('Git 切换')).toBeInTheDocument()
    expect(screen.getByText('依赖检测')).toBeInTheDocument()
    expect(screen.getByText('依赖安装')).toBeInTheDocument()
    expect(screen.getByText('进程重启')).toBeInTheDocument()
  })
})

describe('VersionSwitchCard 日志框', () => {
  const renderCard = (progress: SwitchProgress) =>
    render(
      <VersionSwitchCard
        open
        onClose={vi.fn()}
        currentVersion={{ ...versionInfo, id: 'old', tag: 'v0.49.0' }}
        targetVersion={{ ...versionInfo }}
        progress={progress}
        switching
        onConfirm={vi.fn()}
      />
    )

  it('显示切换日志，且日志框固定高度可滚动', () => {
    renderCard(baseProgress)
    const box = screen.getByTestId('switch-log-box')
    expect(box.className).toContain('h-40')
    expect(box.className).toContain('overflow-y-auto')
    expect(screen.getByText('[17:00:01] 开始切换版本: v0.49.0 → v0.49.1')).toBeInTheDocument()
    expect(screen.getByText('Collecting torch')).toBeInTheDocument()
  })

  it('未开始切换且无日志时不显示日志框', () => {
    renderCard({
      ...baseProgress,
      currentStep: 'idle',
      logs: [],
    })
    expect(screen.queryByTestId('switch-log-box')).not.toBeInTheDocument()
  })
})
