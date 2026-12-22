/**
 * 日志设置组件测试
 *
 * 覆盖日志级别渲染、级别说明、日志规则展示与日志中心入口
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { LoggingSettings } from '../LoggingSettings'

function renderWithRouter(ui: React.ReactElement) {
  return render(<MemoryRouter initialEntries={['/settings']}>{ui}</MemoryRouter>)
}

describe('LoggingSettings 组件', () => {
  const mockOnLevelChange = vi.fn()

  beforeEach(() => {
    mockOnLevelChange.mockClear()
  })

  it('应该渲染日志级别选择器与当前级别说明', () => {
    renderWithRouter(
      <LoggingSettings currentLevel="INFO" onLevelChange={mockOnLevelChange} />
    )

    expect(screen.getByText('日志级别')).toBeInTheDocument()
    expect(screen.getByRole('combobox')).toBeInTheDocument()
    expect(screen.getByText(/输出重要的业务操作信息/)).toBeInTheDocument()
  })

  it('展开下拉框应显示所有日志级别选项', async () => {
    renderWithRouter(
      <LoggingSettings currentLevel="INFO" onLevelChange={mockOnLevelChange} />
    )

    const trigger = screen.getByRole('combobox')
    fireEvent.pointerDown(trigger)
    fireEvent.click(trigger)

    await waitFor(() => {
      expect(screen.getByRole('option', { name: 'DEBUG（调试）' })).toBeInTheDocument()
    })
    expect(screen.getByRole('option', { name: 'INFO（信息）' })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: 'DEV（开发）' })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: 'WARNING（警告）' })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: 'ERROR（错误）' })).toBeInTheDocument()
  })

  it('切换日志级别时应该调用回调函数', async () => {
    renderWithRouter(
      <LoggingSettings currentLevel="INFO" onLevelChange={mockOnLevelChange} />
    )

    const trigger = screen.getByRole('combobox')
    fireEvent.pointerDown(trigger)
    fireEvent.click(trigger)

    const debugOption = await screen.findByRole('option', { name: 'DEBUG（调试）' })
    fireEvent.click(debugOption)

    await waitFor(() => {
      expect(mockOnLevelChange).toHaveBeenCalledWith('DEBUG')
    })
  })

  it('外部更新 currentLevel 时应同步当前级别说明', () => {
    const { rerender } = renderWithRouter(
      <LoggingSettings currentLevel="INFO" onLevelChange={mockOnLevelChange} />
    )
    expect(screen.getByText(/输出重要的业务操作信息/)).toBeInTheDocument()

    rerender(
      <MemoryRouter initialEntries={['/settings']}>
        <LoggingSettings currentLevel="ERROR" onLevelChange={mockOnLevelChange} />
      </MemoryRouter>
    )
    expect(screen.getByText(/只输出错误信息/)).toBeInTheDocument()
  })

  it('应该展示完整日志规则（含轮转大小、保留天数、文件数、备份）', () => {
    renderWithRouter(
      <LoggingSettings
        currentLevel="INFO"
        onLevelChange={mockOnLevelChange}
        ruleValues={{
          maxFileSize: 50 * 1024 * 1024,
          keepDays: 7,
          maxFiles: 5,
          autoCleanup: true,
          cleanupIntervalHours: 12,
          autoBackup: true,
          backupKeepCount: 3,
        }}
      />
    )

    expect(screen.getByText('日志规则')).toBeInTheDocument()
    expect(screen.getByText(/50\.0 MB/)).toBeInTheDocument()
    expect(screen.getByText(/超过 7 天/)).toBeInTheDocument()
    expect(screen.getByText(/最多保留 5 个文件/)).toBeInTheDocument()
    expect(screen.getByText(/每 12 小时执行一次/)).toBeInTheDocument()
    expect(screen.getByText(/最多保留 3 份 zip/)).toBeInTheDocument()
  })

  it('应该提供日志中心入口', () => {
    renderWithRouter(
      <LoggingSettings currentLevel="INFO" onLevelChange={mockOnLevelChange} />
    )

    expect(screen.getByRole('button', { name: /打开日志中心/ })).toBeInTheDocument()
  })
})
