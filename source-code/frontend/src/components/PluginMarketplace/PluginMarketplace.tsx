/**
 * 插件市场主容器组件
 *
 * 功能：
 * - 选项卡切换（插件库）
 * - 顶部功能区（手动刷新按钮、自动安装依赖开关、安装队列入口）
 * - 安装流程协调（多个插件可同时提交，由后端任务池排队执行）
 * - 错误处理
 *
 * 采用 Glassmorphism 风格
 */

import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { AlertCircle, ArrowUpDown, ListChecks, RefreshCw, ShoppingCart } from 'lucide-react'
import { PluginLibraryTab } from './PluginLibraryTab'
import { InstallProgressModal } from './InstallProgressModal'
import { InstallQueuePanel } from './InstallQueuePanel'
import { useInstallQueue } from './useInstallQueue'
import { InstallStatus, InstallTask, Plugin, PluginMarketplaceState, SortMode } from '@/types/plugin-marketplace'
import { useSettingsStore } from '@/stores/useSettingsStore'
import { eventBus, EVENTS } from '@/utils/eventBus'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/Button'
import { Switch } from '@/components/ui/Switch'

interface PendingSubmission {
  taskId: string
  pluginName: string
}

export const PluginMarketplace: React.FC = () => {
  const { t } = useTranslation()
  const { systemSettings, updateSystemSettings } = useSettingsStore()

  const [state, setState] = useState<PluginMarketplaceState>({
    activeTab: 'library',
    autoInstallDeps: systemSettings.autoInstallDeps,
    isRefreshing: false,
    showProgressModal: false
  })

  const [sortMode, setSortMode] = useState<SortMode>('default')

  const sortModeLabels: Record<SortMode, string> = {
    default: t('plugin.marketplace.sortDefault'),
    stars: t('plugin.marketplace.sortStars'),
    updated: t('plugin.marketplace.sortUpdated')
  }

  const [currentPlugin, setCurrentPlugin] = useState<Plugin | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [showConfirmDialog, setShowConfirmDialog] = useState<boolean>(false)
  const [isQueueOpen, setIsQueueOpen] = useState<boolean>(false)
  const [cancellingTaskId, setCancellingTaskId] = useState<string | null>(null)
  // 刚提交、尚未出现在队列快照中的任务（避免轮询空档期重复点击）
  const [pendingSubmissions, setPendingSubmissions] = useState<PendingSubmission[]>([])

  const pluginLibraryTabRef = useRef<{
    refresh: () => Promise<void>
    updateInstallationStatus: () => void
  } | null>(null)

  const handleTaskFinished = useCallback((_task: InstallTask) => {
    pluginLibraryTabRef.current?.updateInstallationStatus?.()
    eventBus.emit(EVENTS.PLUGIN_INSTALLED)
  }, [])

  const queue = useInstallQueue({ onTaskFinished: handleTaskFinished })
  const {
    tasks: queueTasks,
    running,
    queued,
    maxWorkers,
    refresh: refreshQueue,
    cancelTask
  } = queue

  // 队列快照已包含的任务不再需要本地占位
  useEffect(() => {
    if (pendingSubmissions.length === 0) return
    const knownIds = new Set(queueTasks.map(task => task.task_id))
    setPendingSubmissions(prev => {
      const remaining = prev.filter(item => !knownIds.has(item.taskId))
      return remaining.length === prev.length ? prev : remaining
    })
  }, [queueTasks, pendingSubmissions.length])

  const installingPluginNames = useMemo(() => {
    const names = new Set<string>()
    for (const task of queueTasks) {
      if (task.status === InstallStatus.PENDING || task.status === InstallStatus.RUNNING) {
        names.add(task.plugin_name)
      }
    }
    for (const item of pendingSubmissions) {
      names.add(item.pluginName)
    }
    return Array.from(names)
  }, [queueTasks, pendingSubmissions])

  useEffect(() => {
    setState(prev => ({
      ...prev,
      autoInstallDeps: systemSettings.autoInstallDeps
    }))
  }, [systemSettings.autoInstallDeps])

  const handleRefresh = useCallback(async () => {
    setState(prev => ({ ...prev, isRefreshing: true }))

    try {
      // 手动刷新走真实网络请求，完成后才收起转圈
      await pluginLibraryTabRef.current?.refresh()
    } finally {
      setState(prev => ({ ...prev, isRefreshing: false }))
    }
  }, [])

  const handleSortCycle = useCallback(() => {
    setSortMode(prev => {
      const cycle: SortMode[] = ['default', 'stars', 'updated']
      const idx = cycle.indexOf(prev)
      return cycle[(idx + 1) % cycle.length]
    })
  }, [])

  const handleAutoInstallDepsChange = useCallback((checked: boolean) => {
    if (!checked) {
      setShowConfirmDialog(true)
      return
    }

    setState(prev => ({ ...prev, autoInstallDeps: checked }))
    updateSystemSettings({ autoInstallDeps: checked })
  }, [updateSystemSettings])

  const handleConfirmDisableAutoInstall = useCallback(() => {
    setState(prev => ({ ...prev, autoInstallDeps: false }))
    updateSystemSettings({ autoInstallDeps: false })
    setShowConfirmDialog(false)
  }, [updateSystemSettings])

  const handleCancelDisableAutoInstall = useCallback(() => {
    setShowConfirmDialog(false)
  }, [])

  const handleInstallStart = useCallback((plugin: Plugin) => {
    if (installingPluginNames.includes(plugin.name)) {
      setError(t('pluginMarket.install.alreadyQueued'))
      return
    }

    setCurrentPlugin(plugin)
    setState(prev => ({
      ...prev,
      showProgressModal: true
    }))
    setError(null)
  }, [installingPluginNames, t])

  const handleTaskSubmitted = useCallback((taskId: string, pluginName: string) => {
    setPendingSubmissions(prev => [
      ...prev.filter(item => item.taskId !== taskId),
      { taskId, pluginName }
    ])
    void refreshQueue()
  }, [refreshQueue])

  const handleInstallComplete = useCallback((_success: boolean) => {
    void refreshQueue()
  }, [refreshQueue])

  const handleCloseProgressModal = useCallback(() => {
    setState(prev => ({
      ...prev,
      showProgressModal: false
    }))

    setCurrentPlugin(null)
    pluginLibraryTabRef.current?.updateInstallationStatus?.()
  }, [])

  const handleMinimizeProgressModal = useCallback(() => {
    handleCloseProgressModal()
    setIsQueueOpen(true)
  }, [handleCloseProgressModal])

  const handleToggleQueue = useCallback(() => {
    setIsQueueOpen(prev => !prev)
  }, [])

  const handleCancelTask = useCallback(async (taskId: string) => {
    setCancellingTaskId(taskId)
    try {
      const result = await cancelTask(taskId)
      if (result && result.success === false) {
        setError(result.error_message || t('pluginMarket.install.stage.failed'))
      }
    } finally {
      setCancellingTaskId(null)
    }
  }, [cancelTask, t])

  const handleOpenTaskLog = useCallback(async (task: InstallTask) => {
    if (!task.log_path || !window.pywebview?.api?.open_log_file) return
    try {
      const result = await window.pywebview.api.open_log_file(task.log_path)
      if (!result?.success) {
        console.error('[PluginMarketplace] 打开日志文件失败:', result?.message)
      }
    } catch (logError) {
      console.error('[PluginMarketplace] 打开日志文件异常:', logError)
    }
  }, [])

  useEffect(() => {
    if (error) {
      const timer = setTimeout(() => setError(null), 5000)
      return () => clearTimeout(timer)
    }
  }, [error])

  const activeQueueCount = running + queued

  return (
    <div className="flex size-full flex-col overflow-hidden bg-background">
      <div className="shrink-0 px-10 pb-6 pt-10">
        <div className="flex items-center justify-between gap-6">
          <div className="flex flex-col gap-1">
            <h1 className="flex items-center gap-3 text-2xl font-bold tracking-wide text-content-primary">
              <ShoppingCart className="size-7 text-primary" />
              {t('plugin.market')}
            </h1>
            <p className="text-sm text-content-secondary">{t("plugin.discoverAndInstall")}</p>
          </div>

          <div className="flex items-center gap-6">
            <Button
              onClick={handleSortCycle}
              variant="outline"
              size="sm"
              className="gap-1.5"
            >
              <ArrowUpDown className="size-3.5" />
              {sortModeLabels[sortMode]}
            </Button>

            <label className="flex cursor-pointer select-none items-center gap-2.5">
              <span className="text-sm font-medium text-content-secondary transition-colors hover:text-content-primary">
                {t('pluginMarket.autoInstallDeps')}
              </span>
              <Switch
                checked={state.autoInstallDeps}
                onCheckedChange={handleAutoInstallDepsChange}
              />
            </label>

            <Button
              onClick={handleToggleQueue}
              variant="outline"
              size="sm"
              className="gap-2"
              data-testid="install-queue-toggle"
            >
              <ListChecks className="size-4" />
              {t('pluginMarket.install.queue.title')}
              {activeQueueCount > 0 && (
                <span
                  data-testid="install-queue-badge"
                  className="rounded-full bg-primary/10 px-1.5 text-xs font-semibold text-primary"
                >
                  {activeQueueCount}
                </span>
              )}
            </Button>

            <Button
              onClick={handleRefresh}
              disabled={state.isRefreshing}
              variant="outline"
              className="gap-2"
            >
              <RefreshCw className={cn('w-4 h-4', state.isRefreshing && 'animate-spin')} />
              {t('pluginMarket.refreshList')}
            </Button>
          </div>
        </div>

        {error && (
          <div className="mt-4 flex items-center gap-2 rounded-lg border border-danger/20 bg-danger/10 p-3 text-danger">
            <AlertCircle className="size-4" />
            <span className="text-sm">{error}</span>
          </div>
        )}
      </div>

      <div className="flex min-h-0 flex-1 flex-col overflow-hidden px-10 pb-10">
        <PluginLibraryTab
          ref={pluginLibraryTabRef}
          autoInstallDeps={state.autoInstallDeps}
          onInstallStart={handleInstallStart}
          installingPluginNames={installingPluginNames}
          sortMode={sortMode}
        />
      </div>

      {currentPlugin && (
        <InstallProgressModal
          isOpen={state.showProgressModal}
          pluginName={currentPlugin.name}
          githubUrl={currentPlugin.repository}
          autoInstallDeps={state.autoInstallDeps}
          onClose={handleCloseProgressModal}
          onMinimize={handleMinimizeProgressModal}
          onTaskSubmitted={handleTaskSubmitted}
          onInstallComplete={handleInstallComplete}
        />
      )}

      <InstallQueuePanel
        tasks={queueTasks}
        running={running}
        queued={queued}
        maxWorkers={maxWorkers}
        isOpen={isQueueOpen}
        onToggle={handleToggleQueue}
        onCancelTask={handleCancelTask}
        cancellingTaskId={cancellingTaskId}
        onOpenLog={handleOpenTaskLog}
      />

      {showConfirmDialog && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center">
          <div className="fixed inset-0 bg-black/50" onClick={handleCancelDisableAutoInstall} />

          <div className="relative z-[60] w-full max-w-md rounded-xl border border-border bg-surface p-6 shadow-lg">
            <div className="mb-4 flex items-start gap-4">
              <div className="flex size-12 shrink-0 items-center justify-center rounded-full bg-warning/10">
                <AlertCircle className="size-6 text-warning" />
              </div>
              <div className="flex-1">
                <h3 className="mb-2 text-lg font-semibold text-content-primary">
                  {t('pluginMarket.confirmDisableAuto.title')}
                </h3>
                <div className="space-y-2 text-sm text-content-secondary">
                  <p>
                    {t('pluginMarket.confirmDisableAuto.description')}
                  </p>
                  <p className="font-medium text-warning">
                    ⚠️ {t('pluginMarket.confirmDisableAuto.warning')}
                  </p>
                </div>
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <Button
                onClick={handleCancelDisableAutoInstall}
                variant="outline"
              >
                {t('common.cancel')}
              </Button>
              <Button
                onClick={handleConfirmDisableAutoInstall}
                variant="destructive"
              >
                {t('pluginMarket.confirmDisableAuto.confirm')}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

PluginMarketplace.displayName = 'PluginMarketplace'

export default PluginMarketplace
