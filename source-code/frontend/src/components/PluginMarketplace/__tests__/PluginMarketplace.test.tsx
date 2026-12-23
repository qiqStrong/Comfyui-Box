/* eslint-disable no-restricted-syntax */
/**
 * 插件市场主容器组件单元测试
 *
 * 覆盖：
 * - 基础渲染与安装弹窗流程
 * - 队列化安装：已有任务运行时仍可提交其他插件
 * - 安装队列入口、面板与取消任务
 * - 任务完成后刷新已安装插件状态
 * - 重复提交同一插件的错误提示
 */

import React from 'react'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { PluginMarketplace } from '../PluginMarketplace'
import { pluginMarketplaceService } from '@/services/pluginMarketplaceService'
import { InstallStage, InstallStatus, InstallTask, Plugin } from '@/types/plugin-marketplace'

const refMocks = vi.hoisted(() => ({
  refresh: vi.fn(),
  updateInstallationStatus: vi.fn()
}))

vi.mock('@/services/pluginMarketplaceService', () => ({
  pluginMarketplaceService: {
    getPlugins: vi.fn(),
    getRecommendedPlugins: vi.fn(),
    refreshPlugins: vi.fn(),
    installPlugin: vi.fn(),
    checkDependencies: vi.fn(),
    getInstallProgress: vi.fn(),
    getInstallTasks: vi.fn(),
    cancelInstallation: vi.fn()
  }
}))

const mockPluginA: Plugin = {
  name: 'PluginA',
  description: '插件 A',
  repository: 'https://github.com/test/PluginA',
  version_tag: 'v1.0.0',
  updated_at: '2024-01-01T00:00:00Z',
  node_count: 10,
  is_installed: false,
  author: 'tester',
  stars: 100,
  downloads: 500,
  tags: ['test']
}

const mockPluginB: Plugin = {
  ...mockPluginA,
  name: 'PluginB',
  repository: 'https://github.com/test/PluginB'
}

vi.mock('../PluginLibraryTab', () => ({
  PluginLibraryTab: React.forwardRef(({
    onInstallStart,
    installingPluginNames
  }: any, ref: any) => {
    React.useImperativeHandle(ref, () => ({
      refresh: refMocks.refresh,
      updateInstallationStatus: refMocks.updateInstallationStatus
    }))
    return (
      <div data-testid="plugin-library-tab">
        <button
          data-testid="install-plugin-btn"
          onClick={() => onInstallStart(mockPluginA)}
        >
          安装插件A
        </button>
        <button
          data-testid="install-plugin-btn-2"
          onClick={() => onInstallStart(mockPluginB)}
        >
          安装插件B
        </button>
        <div data-testid="installing-names">{installingPluginNames.join(',')}</div>
      </div>
    )
  })
}))

vi.mock('../InstallProgressModal', () => ({
  InstallProgressModal: ({ isOpen, pluginName, onClose, onMinimize, onTaskSubmitted }: any) => (
    isOpen ? (
      <div data-testid="install-progress-modal">
        <div>安装进度: {pluginName}</div>
        <button data-testid="close-modal-btn" onClick={onClose}>关闭</button>
        <button data-testid="minimize-modal-btn" onClick={onMinimize}>后台运行</button>
        <button
          data-testid="submit-task-btn"
          onClick={() => onTaskSubmitted?.('task-abc', pluginName)}
        >
          提交任务
        </button>
      </div>
    ) : null
  )
}))

const makeTask = (overrides: Partial<InstallTask> = {}): InstallTask => ({
  task_id: 'task-abc',
  plugin_name: 'PluginA',
  github_url: 'https://github.com/test/PluginA',
  stage: InstallStage.CLONING,
  progress: 30,
  current_package: '',
  status: InstallStatus.RUNNING,
  error_message: '',
  log_path: '',
  started_at: '2026-12-23T10:00:00',
  finished_at: null,
  ...overrides
})

describe('PluginMarketplace', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    refMocks.updateInstallationStatus.mockReset()
    vi.mocked(pluginMarketplaceService.getPlugins).mockResolvedValue({
      success: true,
      plugins: [mockPluginA, mockPluginB]
    })
    vi.mocked(pluginMarketplaceService.getRecommendedPlugins).mockResolvedValue({
      success: true,
      plugins: []
    })
    vi.mocked(pluginMarketplaceService.refreshPlugins).mockResolvedValue({
      success: true,
      message: '刷新成功'
    })
    vi.mocked(pluginMarketplaceService.getInstallTasks).mockResolvedValue({
      success: true,
      tasks: [],
      running: 0,
      queued: 0,
      max_workers: 3
    })
    vi.mocked(pluginMarketplaceService.cancelInstallation).mockResolvedValue({
      success: true,
      message: '已取消'
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('应该正确渲染主容器、自动安装依赖开关与安装队列入口', () => {
    render(<PluginMarketplace />)
    expect(screen.getByText('插件市场')).toBeInTheDocument()
    expect(screen.getByRole('switch')).toBeChecked()
    expect(screen.getByTestId('install-queue-toggle')).toBeInTheDocument()
    expect(screen.getByTestId('plugin-library-tab')).toBeInTheDocument()
  })

  it('应该能够打开并关闭安装进度弹窗', async () => {
    render(<PluginMarketplace />)

    fireEvent.click(screen.getByTestId('install-plugin-btn'))
    await waitFor(() => {
      expect(screen.getByTestId('install-progress-modal')).toBeInTheDocument()
    })
    expect(screen.getByText('安装进度: PluginA')).toBeInTheDocument()

    fireEvent.click(screen.getByTestId('close-modal-btn'))
    await waitFor(() => {
      expect(screen.queryByTestId('install-progress-modal')).not.toBeInTheDocument()
    })
  })

  it('已有任务运行时仍应允许提交其他插件，不再有全局安装锁', async () => {
    vi.mocked(pluginMarketplaceService.getInstallTasks).mockResolvedValue({
      success: true,
      tasks: [makeTask({ task_id: 'running-a', plugin_name: 'PluginA' })],
      running: 1,
      queued: 0,
      max_workers: 3
    })

    render(<PluginMarketplace />)

    await waitFor(() => {
      expect(screen.getByTestId('installing-names')).toHaveTextContent('PluginA')
    })

    // 安装其他插件不受正在运行任务阻止
    fireEvent.click(screen.getByTestId('install-plugin-btn-2'))
    await waitFor(() => {
      expect(screen.getByTestId('install-progress-modal')).toBeInTheDocument()
    })
    expect(screen.getByText('安装进度: PluginB')).toBeInTheDocument()

    // 排序、刷新、开关等操作也不再因安装被全局禁用
    expect(screen.getByRole('switch')).not.toBeDisabled()
    expect(screen.getByText('刷新列表').closest('button')).not.toBeDisabled()
  })

  it('重复提交队列中已有的插件应该提示错误而不是打开弹窗', async () => {
    vi.mocked(pluginMarketplaceService.getInstallTasks).mockResolvedValue({
      success: true,
      tasks: [makeTask({ task_id: 'running-a', plugin_name: 'PluginA' })],
      running: 1,
      queued: 0,
      max_workers: 3
    })

    render(<PluginMarketplace />)
    await waitFor(() => {
      expect(screen.getByTestId('installing-names')).toHaveTextContent('PluginA')
    })

    fireEvent.click(screen.getByTestId('install-plugin-btn'))
    await waitFor(() => {
      expect(screen.getByText('该插件已在安装队列中')).toBeInTheDocument()
    })
    expect(screen.queryByTestId('install-progress-modal')).not.toBeInTheDocument()
  })

  it('顶部队列徽标应显示活动任务数，最小化后展开队列面板', async () => {
    vi.mocked(pluginMarketplaceService.getInstallTasks).mockResolvedValue({
      success: true,
      tasks: [makeTask({ task_id: 'running-a', plugin_name: 'PluginA' })],
      running: 1,
      queued: 0,
      max_workers: 3
    })

    render(<PluginMarketplace />)
    await waitFor(() => {
      expect(screen.getByTestId('install-queue-badge')).toHaveTextContent('1')
    })

    fireEvent.click(screen.getByTestId('install-plugin-btn-2'))
    fireEvent.click(await screen.findByTestId('minimize-modal-btn'))

    await waitFor(() => {
      expect(screen.getByTestId('install-queue-panel')).toBeInTheDocument()
    })
    expect(screen.queryByTestId('install-progress-modal')).not.toBeInTheDocument()
  })

  it('队列面板取消任务应该调用取消接口', async () => {
    vi.mocked(pluginMarketplaceService.getInstallTasks).mockResolvedValue({
      success: true,
      tasks: [makeTask({ task_id: 'running-a', plugin_name: 'PluginA' })],
      running: 1,
      queued: 0,
      max_workers: 3
    })

    render(<PluginMarketplace />)
    await waitFor(() => {
      expect(screen.getByTestId('install-queue-badge')).toHaveTextContent('1')
    })

    fireEvent.click(screen.getByTestId('install-queue-toggle'))
    await waitFor(() => {
      expect(screen.getByTestId('install-queue-panel')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByTestId('install-queue-cancel-PluginA'))
    await waitFor(() => {
      expect(pluginMarketplaceService.cancelInstallation).toHaveBeenCalledWith('running-a')
    })
  })

  it('安装队列：提交后显示进行中状态，任务完成后刷新已安装列表', async () => {
    render(<PluginMarketplace />)
    await waitFor(() => {
      expect(pluginMarketplaceService.getInstallTasks).toHaveBeenCalled()
    })

    vi.mocked(pluginMarketplaceService.getInstallTasks).mockResolvedValue({
      success: true,
      tasks: [makeTask({ task_id: 'task-abc', plugin_name: 'PluginA', status: InstallStatus.RUNNING })],
      running: 1,
      queued: 0,
      max_workers: 3
    })

    fireEvent.click(screen.getByTestId('install-plugin-btn'))
    fireEvent.click(await screen.findByTestId('submit-task-btn'))

    await waitFor(() => {
      expect(screen.getByTestId('installing-names')).toHaveTextContent('PluginA')
    })

    vi.mocked(pluginMarketplaceService.getInstallTasks).mockResolvedValue({
      success: true,
      tasks: [makeTask({
        task_id: 'task-abc',
        plugin_name: 'PluginA',
        status: InstallStatus.SUCCESS,
        stage: InstallStage.SUCCESS,
        progress: 100,
        finished_at: '2026-12-23T10:01:00'
      })],
      running: 0,
      queued: 0,
      max_workers: 3
    })
    // 再次提交相同 task_id 触发父组件刷新队列快照
    fireEvent.click(screen.getByTestId('submit-task-btn'))

    await waitFor(() => {
      expect(refMocks.updateInstallationStatus).toHaveBeenCalled()
    })
  })

  it('自动安装依赖开关关闭前应该弹出确认对话框', async () => {
    render(<PluginMarketplace />)
    const switchEl = screen.getByRole('switch')
    fireEvent.click(switchEl)
    await waitFor(() => {
      expect(screen.getByText('确认关闭自动安装依赖')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByText('确认关闭'))
    await waitFor(() => {
      expect(screen.getByRole('switch')).not.toBeChecked()
    })
  })
})
