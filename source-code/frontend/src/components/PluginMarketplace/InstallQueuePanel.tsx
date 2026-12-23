/**
 * 安装队列面板
 *
 * 以右下角浮层展示安装任务池的实时状态：
 * - 运行中 / 排队中的任务及进度
 * - 取消排队中或运行中的任务
 * - 查看失败任务日志
 * 面板收起时保留一个紧凑胶囊，点击即可重新展开。
 */

import React from 'react'
import { useTranslation } from 'react-i18next'
import { CheckCircle2, ChevronDown, ChevronUp, FileText, Loader2, X, XCircle } from 'lucide-react'
import { cn } from '@/lib/utils'
import { InstallStage, InstallStatus, InstallTask } from '@/types/plugin-marketplace'

/** 与后端 constants.ERROR_INSTALL_CANCELLED 保持一致 */
export const INSTALL_CANCELLED_MESSAGE = '操作已被用户取消'

export interface InstallQueuePanelProps {
  tasks: InstallTask[]
  running: number
  queued: number
  maxWorkers: number
  isOpen: boolean
  onToggle: () => void
  onCancelTask: (taskId: string) => void
  cancellingTaskId?: string | null
  onOpenLog?: (task: InstallTask) => void
}

function isActiveTask(task: InstallTask): boolean {
  return task.status === InstallStatus.PENDING || task.status === InstallStatus.RUNNING
}

export const InstallQueuePanel: React.FC<InstallQueuePanelProps> = ({
  tasks,
  running,
  queued,
  maxWorkers,
  isOpen,
  onToggle,
  onCancelTask,
  cancellingTaskId = null,
  onOpenLog
}) => {
  const { t } = useTranslation()
  const activeCount = running + queued

  const getOperationLabel = (task: InstallTask): string => {
    const operation = task.operation || 'install'
    return t(`pluginMarket.install.queue.operation.${operation}`, { defaultValue: t('pluginMarket.install.queue.operation.install') })
  }

  const getStatusText = (task: InstallTask): string => {
    if (task.status === InstallStatus.PENDING) {
      return t('pluginMarket.install.queue.statusQueued')
    }
    if (task.status === InstallStatus.SUCCESS) {
      return t('pluginMarket.install.queue.statusSuccess')
    }
    if (task.status === InstallStatus.FAILED) {
      if (task.error_message === INSTALL_CANCELLED_MESSAGE || task.error_message === '安装已被用户取消') {
        return t('pluginMarket.install.queue.statusCancelled')
      }
      return task.error_message || t('pluginMarket.install.queue.statusFailed')
    }
    switch (task.operation) {
      case 'update':
        return t('pluginMarket.install.queue.statusUpdating')
      case 'switch_branch':
      case 'switch_version':
        return t('pluginMarket.install.queue.statusSwitching')
      case 'uninstall':
        return t('pluginMarket.install.queue.statusUninstalling')
      case 'toggle':
        return t('pluginMarket.install.queue.statusToggling')
      case 'install_dependency':
        return t('pluginMarket.install.queue.statusInstallingDependency')
      default:
        break
    }
    switch (task.stage) {
      case InstallStage.CLONING:
        return t('pluginMarket.install.queue.statusCloning')
      case InstallStage.CHECKING_DEPS:
        return t('pluginMarket.install.queue.statusCheckingDeps')
      case InstallStage.INSTALLING_DEPS:
        return t('pluginMarket.install.queue.statusInstallingDeps')
      default:
        return t('pluginMarket.install.queue.statusPreparing')
    }
  }

  if (!isOpen && activeCount === 0) {
    return null
  }

  if (!isOpen) {
    return (
      <button
        type="button"
        data-testid="install-queue-chip"
        onClick={onToggle}
        className="fixed bottom-6 right-6 z-50 flex items-center gap-2 rounded-full border border-primary/30 bg-surface px-4 py-2 text-sm font-medium text-content-primary shadow-lg transition-colors hover:border-primary/60"
      >
        <Loader2 className="size-4 animate-spin text-primary" />
        <span>{t('pluginMarket.install.queue.chip', { running, queued })}</span>
        <ChevronUp className="size-4 text-content-secondary" />
      </button>
    )
  }

  return (
    <div
      data-testid="install-queue-panel"
      className="fixed bottom-6 right-6 z-50 flex w-[380px] max-w-[calc(100vw-3rem)] flex-col overflow-hidden rounded-xl border border-border bg-surface shadow-2xl"
    >
      <div className="flex items-center justify-between gap-2 border-b border-border px-4 py-3">
        <div className="flex min-w-0 flex-col">
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold text-content-primary">
              {t('pluginMarket.install.queue.title')}
            </span>
            <span
              data-testid="install-queue-summary"
              className="rounded-full bg-primary/10 px-2 py-0.5 text-xs font-medium text-primary"
            >
              {t('pluginMarket.install.queue.summary', { running, queued })}
            </span>
          </div>
          {maxWorkers > 0 && (
            <span className="mt-0.5 text-xs text-content-secondary">
              {t('pluginMarket.install.queue.maxParallel', { count: maxWorkers })}
            </span>
          )}
        </div>
        <button
          type="button"
          aria-label={t('pluginMarket.install.queue.collapse')}
          onClick={onToggle}
          className="flex size-7 shrink-0 items-center justify-center rounded-md text-content-muted transition-colors hover:bg-muted hover:text-content-primary"
        >
          <ChevronDown className="size-4" />
        </button>
      </div>

      <div className="max-h-[360px] space-y-2 overflow-y-auto p-3">
        {tasks.length === 0 ? (
          <div className="py-8 text-center text-sm text-content-secondary">
            {t('pluginMarket.install.queue.empty')}
          </div>
        ) : (
          tasks.map(task => {
            const active = isActiveTask(task)
            const cancelled = task.status === InstallStatus.FAILED &&
              (task.error_message === INSTALL_CANCELLED_MESSAGE || task.error_message === '安装已被用户取消')
            const isCancelling = cancellingTaskId === task.task_id
            const isInstallTask = !task.operation || task.operation === 'install'
            const canCancel = task.status === InstallStatus.PENDING || (task.status === InstallStatus.RUNNING && isInstallTask)
            const percent = Math.round(Math.min(100, Math.max(0, task.progress)))
            return (
              <div
                key={task.task_id}
                data-testid={`install-queue-item-${task.plugin_name}`}
                className={cn(
                  'rounded-lg border border-border bg-background/60 p-3',
                  task.status === InstallStatus.SUCCESS && 'border-success/30',
                  task.status === InstallStatus.FAILED && !cancelled && 'border-danger/30'
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-2">
                    {task.status === InstallStatus.SUCCESS ? (
                      <CheckCircle2 className="size-4 shrink-0 text-success" />
                    ) : task.status === InstallStatus.FAILED ? (
                      <XCircle className={cn('size-4 shrink-0', cancelled ? 'text-content-muted' : 'text-danger')} />
                    ) : (
                      <Loader2 className="size-4 shrink-0 animate-spin text-primary" />
                    )}
                    <span
                      className="shrink-0 rounded bg-primary/10 px-1.5 py-0.5 text-[11px] font-medium text-primary"
                      data-testid={`install-queue-operation-${task.plugin_name}`}
                    >
                      {getOperationLabel(task)}
                    </span>
                    <span className="truncate text-sm font-medium text-content-primary" title={task.plugin_name}>
                      {task.plugin_name}
                    </span>
                  </div>
                  <div className="flex shrink-0 items-center gap-1">
                    {canCancel && (
                      <button
                        type="button"
                        data-testid={`install-queue-cancel-${task.plugin_name}`}
                        disabled={isCancelling}
                        onClick={() => onCancelTask(task.task_id)}
                        className="flex items-center gap-1 rounded px-1.5 py-1 text-xs text-content-secondary transition-colors hover:bg-danger/10 hover:text-danger disabled:opacity-50"
                      >
                        {isCancelling ? (
                          <Loader2 className="size-3 animate-spin" />
                        ) : (
                          <X className="size-3" />
                        )}
                        {isCancelling
                          ? t('pluginMarket.install.queue.cancelling')
                          : t('pluginMarket.install.queue.cancel')}
                      </button>
                    )}
                    {task.status === InstallStatus.FAILED && task.log_path && onOpenLog && (
                      <button
                        type="button"
                        data-testid={`install-queue-log-${task.plugin_name}`}
                        onClick={() => onOpenLog(task)}
                        className="flex items-center gap-1 rounded px-1.5 py-1 text-xs text-content-secondary transition-colors hover:bg-muted hover:text-content-primary"
                      >
                        <FileText className="size-3" />
                        {t('pluginMarket.install.queue.openLog')}
                      </button>
                    )}
                  </div>
                </div>

                <div className="mt-2 flex items-center justify-between gap-2 text-xs text-content-secondary">
                  <span className="break-all" data-testid={`install-queue-status-${task.plugin_name}`}>
                    {getStatusText(task)}
                  </span>
                  {active && <span className="shrink-0 font-mono">{percent}%</span>}
                </div>

                {active && (
                  <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-muted">
                    <div
                      className="h-full rounded-full bg-primary transition-all duration-300"
                      style={{ width: `${percent}%` }}
                    />
                  </div>
                )}

                {active && task.current_package && task.stage === InstallStage.INSTALLING_DEPS && (
                  <p className="mt-1.5 break-all text-xs text-primary">{task.current_package}</p>
                )}
              </div>
            )
          })
        )}
      </div>

      {activeCount > 0 && (
        <div className="flex items-center gap-1.5 border-t border-border px-4 py-2 text-xs text-content-secondary">
          <span>{t('pluginMarket.install.queue.backgroundHint')}</span>
        </div>
      )}
    </div>
  )
}

export default InstallQueuePanel
