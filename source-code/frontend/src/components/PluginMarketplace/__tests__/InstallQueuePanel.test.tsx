/**
 * InstallQueuePanel 单元测试
 *
 * 覆盖：收起胶囊、面板汇总、排队中/运行中/成功/失败/取消状态展示、
 * 取消任务与查看日志回调。
 */

import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { InstallQueuePanel } from '../InstallQueuePanel'
import { InstallStage, InstallStatus, InstallTask } from '@/types/plugin-marketplace'

const createTask = (overrides: Partial<InstallTask> = {}): InstallTask => ({
  task_id: 'task-1',
  plugin_name: 'PluginA',
  github_url: 'https://github.com/test/PluginA',
  stage: InstallStage.CLONING,
  progress: 0,
  current_package: '',
  status: InstallStatus.RUNNING,
  error_message: '',
  log_path: '',
  started_at: new Date().toISOString(),
  finished_at: null,
  ...overrides
})

const baseProps = {
  tasks: [] as InstallTask[],
  running: 0,
  queued: 0,
  maxWorkers: 3,
  isOpen: true,
  onToggle: vi.fn(),
  onCancelTask: vi.fn(),
  cancellingTaskId: null,
  onOpenLog: vi.fn()
}

describe('InstallQueuePanel', () => {
  it('收起且没有活动任务时不渲染', () => {
    const { container } = render(
      <InstallQueuePanel {...baseProps} isOpen={false} tasks={[createTask({ status: InstallStatus.SUCCESS })]} />
    )
    expect(container).toBeEmptyDOMElement()
  })

  it('收起但存在活动任务时显示可展开的胶囊', () => {
    const onToggle = vi.fn()
    render(
      <InstallQueuePanel
        {...baseProps}
        isOpen={false}
        running={1}
        queued={2}
        onToggle={onToggle}
      />
    )

    const chip = screen.getByTestId('install-queue-chip')
    expect(chip).toHaveTextContent('1 进行中')
    expect(chip).toHaveTextContent('2 排队')
    fireEvent.click(chip)
    expect(onToggle).toHaveBeenCalled()
  })

  it('展开后展示队列汇总、并行上限与空状态', () => {
    render(<InstallQueuePanel {...baseProps} />)
    expect(screen.getByTestId('install-queue-panel')).toBeInTheDocument()
    expect(screen.getByTestId('install-queue-summary')).toHaveTextContent('0 进行中 · 0 排队')
    expect(screen.getByText('克隆最多并行 3 个，依赖安装串行执行')).toBeInTheDocument()
    expect(screen.getByText('暂无安装任务')).toBeInTheDocument()
  })

  it('展示排队中与运行中的任务进度', () => {
    const tasks = [
      createTask({
        task_id: 'running-1',
        plugin_name: 'PluginRunning',
        status: InstallStatus.RUNNING,
        stage: InstallStage.INSTALLING_DEPS,
        progress: 75,
        current_package: 'numpy'
      }),
      createTask({
        task_id: 'pending-1',
        plugin_name: 'PluginQueued',
        status: InstallStatus.PENDING,
        stage: InstallStage.CLONING,
        progress: 0
      })
    ]

    render(<InstallQueuePanel {...baseProps} tasks={tasks} running={1} queued={1} />)

    expect(screen.getByTestId('install-queue-status-PluginRunning')).toHaveTextContent('正在安装依赖...')
    expect(screen.getByText('numpy')).toBeInTheDocument()
    expect(screen.getByText('75%')).toBeInTheDocument()
    expect(screen.getByTestId('install-queue-status-PluginQueued')).toHaveTextContent('排队中')
    expect(screen.getByTestId('install-queue-item-PluginQueued')).toBeInTheDocument()
  })

  it('点击取消按钮回调任务 ID，并在取消中禁用按钮', () => {
    const onCancelTask = vi.fn()
    const tasks = [createTask({ task_id: 'task-cancel', plugin_name: 'PluginCancel' })]
    const { rerender } = render(
      <InstallQueuePanel {...baseProps} tasks={tasks} running={1} onCancelTask={onCancelTask} />
    )

    fireEvent.click(screen.getByTestId('install-queue-cancel-PluginCancel'))
    expect(onCancelTask).toHaveBeenCalledWith('task-cancel')

    rerender(
      <InstallQueuePanel
        {...baseProps}
        tasks={tasks}
        running={1}
        onCancelTask={onCancelTask}
        cancellingTaskId="task-cancel"
      />
    )
    expect(screen.getByTestId('install-queue-cancel-PluginCancel')).toBeDisabled()
    expect(screen.getByTestId('install-queue-cancel-PluginCancel')).toHaveTextContent('取消中...')
  })

  it('应展示更新等统一任务的操作标签与状态；运行中的更新任务不显示取消按钮', () => {
    const tasks = [
      createTask({
        task_id: 'update-1',
        plugin_name: 'PluginUpdating',
        operation: 'update',
        status: InstallStatus.RUNNING,
        stage: InstallStage.UPDATING,
        progress: 40
      } as Partial<InstallTask>),
      createTask({
        task_id: 'update-2',
        plugin_name: 'PluginUpdateQueued',
        operation: 'update',
        status: InstallStatus.PENDING,
        stage: InstallStage.UPDATING,
        progress: 0
      } as Partial<InstallTask>)
    ]

    render(<InstallQueuePanel {...baseProps} tasks={tasks} running={1} queued={1} />)

    expect(screen.getByTestId('install-queue-operation-PluginUpdating')).toHaveTextContent('更新')
    expect(screen.getByTestId('install-queue-status-PluginUpdating')).toHaveTextContent('正在更新插件...')
    expect(screen.queryByTestId('install-queue-cancel-PluginUpdating')).not.toBeInTheDocument()
    // 排队中的更新任务仍可取消
    expect(screen.getByTestId('install-queue-status-PluginUpdateQueued')).toHaveTextContent('排队中')
    expect(screen.getByTestId('install-queue-cancel-PluginUpdateQueued')).toBeInTheDocument()
  })

  it('区分失败、主动取消与成功状态，并支持打开日志', () => {
    const onOpenLog = vi.fn()
    const tasks = [
      createTask({
        task_id: 'failed-1',
        plugin_name: 'PluginFailed',
        status: InstallStatus.FAILED,
        stage: InstallStage.FAILED,
        error_message: 'Git 克隆失败',
        log_path: '/logs/failed.log'
      }),
      createTask({
        task_id: 'cancel-1',
        plugin_name: 'PluginCancelled',
        status: InstallStatus.FAILED,
        stage: InstallStage.FAILED,
        error_message: '安装已被用户取消'
      }),
      createTask({
        task_id: 'ok-1',
        plugin_name: 'PluginOk',
        status: InstallStatus.SUCCESS,
        stage: InstallStage.SUCCESS,
        progress: 100
      })
    ]

    render(
      <InstallQueuePanel
        {...baseProps}
        tasks={tasks}
        onOpenLog={onOpenLog}
      />
    )

    expect(screen.getByTestId('install-queue-status-PluginFailed')).toHaveTextContent('Git 克隆失败')
    expect(screen.getByTestId('install-queue-status-PluginCancelled')).toHaveTextContent('已取消')
    expect(screen.getByTestId('install-queue-status-PluginOk')).toHaveTextContent('安装成功')

    // 只有失败且未取消的任务展示日志按钮
    expect(screen.queryByTestId('install-queue-cancel-PluginFailed')).not.toBeInTheDocument()
    expect(screen.queryByTestId('install-queue-log-PluginCancelled')).not.toBeInTheDocument()
    fireEvent.click(screen.getByTestId('install-queue-log-PluginFailed'))
    expect(onOpenLog).toHaveBeenCalledWith(tasks[0])
  })
})
