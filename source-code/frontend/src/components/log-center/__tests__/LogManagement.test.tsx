/**
 * 日志管理组件测试：规则展示、保存设置、立即备份、备份列表
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { LogManagement } from '../LogManagement'
import { useSettingsStore } from '@/stores/useSettingsStore'

vi.mock('@/utils/toast', () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    info: vi.fn(),
    warning: vi.fn(),
  },
}))

function createApi() {
  return {
    get_settings: vi.fn().mockResolvedValue({ success: false }),
    update_settings: vi.fn().mockResolvedValue({ success: true, message: 'ok' }),
    list_system_log_files: vi.fn().mockResolvedValue({
      success: true,
      total_size: 1024 * 1024,
      total_size_formatted: '1.0 MB',
    }),
    list_comfyui_log_files: vi.fn().mockResolvedValue({
      success: true,
      total_size: 2 * 1024 * 1024,
      total_size_formatted: '2.0 MB',
    }),
    list_log_backups: vi.fn().mockResolvedValue({
      success: true,
      backup_directory: 'C:/backups/logs',
      backups: [
        {
          path: 'C:/backups/logs/logs_backup_20261222_220000.zip',
          name: 'logs_backup_20261222_220000.zip',
          size: 2048,
          size_formatted: '2.0 KB',
          created_time: '2026-12-22 22:00:00',
        },
      ],
    }),
    create_log_backup: vi.fn().mockResolvedValue({
      success: true,
      backup: { name: 'logs_backup_20261222_220100.zip', file_count: 3 },
    }),
    cleanup_logs: vi.fn().mockResolvedValue({ success: true, total_deleted: 2 }),
    delete_log_backup: vi.fn().mockResolvedValue({ success: true }),
  }
}

describe('LogManagement 组件', () => {
  let api: ReturnType<typeof createApi>

  beforeEach(() => {
    api = createApi()
    ;(window as any).pywebview = { api }
    useSettingsStore.setState({
      systemSettings: {
        ...useSettingsStore.getState().systemSettings,
        logMaxFileSize: 100 * 1024 * 1024,
        logKeepDays: 30,
        logMaxFiles: 10,
        logAutoCleanup: true,
        logCleanupIntervalHours: 24,
        logAutoBackup: false,
        logBackupKeepCount: 10,
      },
    })
  })

  afterEach(() => {
    delete (window as any).pywebview
  })

  it('展示日志规则、占用统计与备份列表', async () => {
    render(<LogManagement />)

    expect(screen.getByText('日志规则（原先隐藏的规则现已全部展示）')).toBeInTheDocument()
    expect(screen.getByText(/100\.0 MB/)).toBeInTheDocument()
    expect(screen.getByText(/超过 30 天/)).toBeInTheDocument()
    expect(screen.getByText(/最多保留 10 个文件/)).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByText(/系统日志 1\.0 MB/)).toBeInTheDocument()
      expect(screen.getByText(/ComfyUI 日志 2\.0 MB/)).toBeInTheDocument()
    })
    expect(screen.getByText('logs_backup_20261222_220000.zip')).toBeInTheDocument()
    expect(screen.getByText('C:/backups/logs')).toBeInTheDocument()
  })

  it('保存日志设置时把全部日志管理字段提交到后端', async () => {
    render(<LogManagement />)

    const spinbuttons = screen.getAllByRole('spinbutton')
    fireEvent.change(spinbuttons[0], { target: { value: '7' } })
    fireEvent.change(spinbuttons[1], { target: { value: '5' } })

    fireEvent.click(screen.getByRole('button', { name: /保存日志设置/ }))

    await waitFor(() => {
      expect(api.update_settings).toHaveBeenCalled()
    })
    const payload = api.update_settings.mock.calls[0][0]
    expect(payload.logging).toMatchObject({
      keepDays: 7,
      maxFiles: 5,
      maxFileSize: 100 * 1024 * 1024,
      autoCleanup: true,
      cleanupIntervalHours: 24,
      autoBackup: false,
      backupKeepCount: 10,
    })
  })

  it('立即备份会调用后端并刷新备份列表', async () => {
    render(<LogManagement />)

    await waitFor(() => {
      expect(api.list_log_backups).toHaveBeenCalled()
    })
    const callsBefore = api.list_log_backups.mock.calls.length

    fireEvent.click(screen.getByRole('button', { name: /立即备份/ }))

    await waitFor(() => {
      expect(api.create_log_backup).toHaveBeenCalled()
      expect(api.list_log_backups.mock.calls.length).toBeGreaterThan(callsBefore)
    })
  })

  it('单文件上限支持手写 MB 数值并在保存时换算为字节', async () => {
    render(<LogManagement />)

    const sizeInput = screen.getByRole('spinbutton', { name: '单文件大小上限' })
    expect(sizeInput).toHaveValue(100)
    // 固定单位 MB 与 5 个快捷预设标签
    expect(screen.getByText('MB')).toBeInTheDocument()
    for (const preset of ['10', '50', '100', '200', '500']) {
      expect(screen.getByRole('button', { name: preset })).toBeInTheDocument()
    }

    fireEvent.change(sizeInput, { target: { value: '320' } })
    fireEvent.click(screen.getByRole('button', { name: /保存日志设置/ }))

    await waitFor(() => {
      expect(api.update_settings).toHaveBeenCalled()
    })
    const payload = api.update_settings.mock.calls[0][0]
    expect(payload.logging.maxFileSize).toBe(320 * 1024 * 1024)
  })

  it('点击单文件上限预设标签自动填入对应 MB 数值', async () => {
    render(<LogManagement />)

    fireEvent.click(screen.getByRole('button', { name: '500' }))
    expect(screen.getByRole('spinbutton', { name: '单文件大小上限' })).toHaveValue(500)

    fireEvent.click(screen.getByRole('button', { name: /保存日志设置/ }))
    await waitFor(() => {
      expect(api.update_settings).toHaveBeenCalled()
    })
    expect(api.update_settings.mock.calls[0][0].logging.maxFileSize).toBe(500 * 1024 * 1024)
  })
})
