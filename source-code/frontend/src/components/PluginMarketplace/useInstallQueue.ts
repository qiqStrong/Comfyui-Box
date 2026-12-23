/**
 * 安装队列轮询 Hook
 *
 * 定期从后端获取安装任务池快照（运行中 / 排队中 / 最近完成），
 * 并在任务刚刚结束时通知调用方刷新已安装插件状态。
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { pluginMarketplaceService } from '@/services/pluginMarketplaceService'
import { InstallStatus, InstallTask, InstallTasksResponse } from '@/types/plugin-marketplace'

const ACTIVE_POLL_INTERVAL_MS = 500
const IDLE_POLL_INTERVAL_MS = 1200

export interface InstallQueueState {
  tasks: InstallTask[]
  running: number
  queued: number
  maxWorkers: number
}

export interface UseInstallQueueOptions {
  /** 任务从进行中变为成功/失败时触发（每个任务只触发一次） */
  onTaskFinished?: (task: InstallTask) => void
  /** 自定义任务列表来源（默认插件市场服务；插件管理页传入 pluginAPI） */
  fetchTasks?: () => Promise<InstallTasksResponse>
  /** 自定义取消任务实现（默认插件市场服务） */
  cancelTask?: (taskId: string) => Promise<{ success: boolean; message?: string; error_message?: string }>
}

export function useInstallQueue(options: UseInstallQueueOptions = {}) {
  const [queue, setQueue] = useState<InstallQueueState>({
    tasks: [],
    running: 0,
    queued: 0,
    maxWorkers: 0
  })

  const onTaskFinishedRef = useRef(options.onTaskFinished)
  onTaskFinishedRef.current = options.onTaskFinished
  const fetchTasksRef = useRef(options.fetchTasks)
  fetchTasksRef.current = options.fetchTasks
  const cancelTaskRef = useRef(options.cancelTask)
  cancelTaskRef.current = options.cancelTask

  // 记录曾经处于进行中的任务，避免首次加载历史已完成任务时误触发完成通知
  const activeTasksRef = useRef<Set<string>>(new Set())
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const disposedRef = useRef(false)

  const refresh = useCallback(async () => {
    try {
      const fetchImpl = fetchTasksRef.current
      if (fetchImpl) {
        // 自定义任务来源（插件管理页）
      } else if (typeof pluginMarketplaceService.getInstallTasks !== 'function') {
        return
      }
      const response = fetchImpl
        ? await fetchImpl()
        : await pluginMarketplaceService.getInstallTasks()
      if (disposedRef.current || !response?.success) {
        return
      }

      const tasks = response.tasks || []
      const activeIds = new Set<string>()
      for (const task of tasks) {
        const isActive = task.status === InstallStatus.PENDING || task.status === InstallStatus.RUNNING
        if (isActive) {
          activeIds.add(task.task_id)
          activeTasksRef.current.add(task.task_id)
        } else if (activeTasksRef.current.has(task.task_id)) {
          activeTasksRef.current.delete(task.task_id)
          onTaskFinishedRef.current?.(task)
        }
      }
      // 队列里已经消失的任务不再跟踪（例如被清理）
      for (const trackedId of Array.from(activeTasksRef.current)) {
        if (!tasks.some(task => task.task_id === trackedId)) {
          activeTasksRef.current.delete(trackedId)
        }
      }

      setQueue({
        tasks,
        running: response.running || 0,
        queued: response.queued || 0,
        maxWorkers: response.max_workers || 0
      })
    } catch (error) {
      console.debug('[useInstallQueue] 获取安装队列失败:', error)
    }
  }, [])

  useEffect(() => {
    disposedRef.current = false

    const scheduleNext = (hasActive: boolean) => {
      if (disposedRef.current) return
      timerRef.current = setTimeout(async () => {
        await refresh()
        const active = activeTasksRef.current.size > 0
        scheduleNext(active)
      }, hasActive ? ACTIVE_POLL_INTERVAL_MS : IDLE_POLL_INTERVAL_MS)
    }

    refresh().finally(() => {
      if (!disposedRef.current) {
        scheduleNext(activeTasksRef.current.size > 0)
      }
    })

    return () => {
      disposedRef.current = true
      if (timerRef.current) {
        clearTimeout(timerRef.current)
        timerRef.current = null
      }
    }
  }, [refresh])

  const cancelTask = useCallback(async (taskId: string) => {
    const cancelImpl = cancelTaskRef.current
    const result = cancelImpl
      ? await cancelImpl(taskId)
      : await pluginMarketplaceService.cancelInstallation(taskId)
    await refresh()
    return result
  }, [refresh])

  return {
    ...queue,
    refresh,
    cancelTask
  }
}
