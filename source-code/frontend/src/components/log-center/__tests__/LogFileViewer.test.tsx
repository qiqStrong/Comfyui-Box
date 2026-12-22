/**
 * 日志文件查看器测试：列表加载、自动选中、切换读取、截断提示、ComfyUI 入口
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { LogFileViewer } from '../LogFileViewer'

const systemFiles = [
  {
    path: 'C:/logs/comfyui-box_20261222_214719.log',
    name: 'comfyui-box_20261222_214719.log',
    size: 1024,
    size_formatted: '1.0 KB',
    created_time: '2026-12-22 21:47:19',
    modified_time: '2026-12-22 21:50:00',
    is_current: true,
  },
  {
    path: 'C:/logs/comfyui-box_20261221_170937.log',
    name: 'comfyui-box_20261221_170937.log',
    size: 2048,
    size_formatted: '2.0 KB',
    created_time: '2026-12-21 17:09:37',
    modified_time: '2026-12-21 17:30:00',
    is_current: false,
  },
]

function createApi() {
  return {
    list_system_log_files: vi.fn().mockResolvedValue({
      success: true,
      directory: 'C:/logs',
      log_files: systemFiles,
      total_size: 3072,
      total_size_formatted: '3.0 KB',
    }),
    read_system_log_file: vi.fn().mockImplementation(async (filePath: string) => ({
      success: true,
      name: filePath.split('/').pop(),
      size_formatted: '1.0 KB',
      truncated: false,
      content: filePath.includes('214719') ? 'current log content' : 'older log content',
    })),
    list_comfyui_log_files: vi.fn().mockResolvedValue({
      success: true,
      directory: 'C:/logs/comfyui',
      log_files: [
        {
          path: 'C:/logs/comfyui/comfyui_20261222_214800.log',
          name: 'comfyui_20261222_214800.log',
          size: 4096,
          size_formatted: '4.0 KB',
          created_time: '2026-12-22 21:48:00',
          modified_time: '2026-12-22 21:50:00',
          is_current: false,
        },
      ],
      total_size: 4096,
      total_size_formatted: '4.0 KB',
    }),
    read_comfyui_log_file: vi.fn().mockResolvedValue({
      success: true,
      name: 'comfyui_20261222_214800.log',
      size_formatted: '4.0 KB',
      truncated: true,
      content: 'comfyui log content',
    }),
  }
}

function renderViewer(kind: 'system' | 'comfyui' = 'system') {
  return render(
    <MemoryRouter initialEntries={['/logs']}>
      <LogFileViewer kind={kind} />
    </MemoryRouter>
  )
}

describe('LogFileViewer 组件', () => {
  let api: ReturnType<typeof createApi>

  beforeEach(() => {
    api = createApi()
    ;(window as any).pywebview = { api }
  })

  afterEach(() => {
    delete (window as any).pywebview
  })

  it('加载系统日志列表并自动选中当前日志', async () => {
    renderViewer('system')

    await waitFor(() => {
      expect(screen.getAllByText('comfyui-box_20261222_214719.log').length).toBeGreaterThan(0)
    })
    expect(screen.getByText('comfyui-box_20261221_170937.log')).toBeInTheDocument()
    expect(screen.getByText('当前')).toBeInTheDocument()
    expect(api.list_system_log_files).toHaveBeenCalled()
    expect(api.read_system_log_file).toHaveBeenCalledWith(systemFiles[0].path)

    await waitFor(() => {
      expect(screen.getByText('current log content')).toBeInTheDocument()
    })
    expect(screen.getByText(/共 2 个文件/)).toBeInTheDocument()
    expect(screen.getByText('C:/logs')).toBeInTheDocument()
  })

  it('点击历史日志文件时读取对应内容', async () => {
    renderViewer('system')

    const olderFile = await screen.findByText('comfyui-box_20261221_170937.log')
    fireEvent.click(olderFile)

    await waitFor(() => {
      expect(api.read_system_log_file).toHaveBeenCalledWith(systemFiles[1].path)
      expect(screen.getByText('older log content')).toBeInTheDocument()
    })
  })

  it('ComfyUI 日志显示截断提示与实时终端入口', async () => {
    renderViewer('comfyui')

    await waitFor(() => {
      expect(api.list_comfyui_log_files).toHaveBeenCalled()
    })
    expect(api.read_comfyui_log_file).toHaveBeenCalledWith(
      'C:/logs/comfyui/comfyui_20261222_214800.log'
    )

    await waitFor(() => {
      expect(screen.getByText('comfyui log content')).toBeInTheDocument()
    })
    expect(screen.getByText(/仅显示末尾/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /打开实时终端/ })).toBeInTheDocument()
  })

  it('API 不可用时显示空状态', async () => {
    delete (window as any).pywebview
    renderViewer('system')

    await waitFor(() => {
      expect(screen.getAllByText('暂无日志文件').length).toBeGreaterThan(0)
    })
  })
})
