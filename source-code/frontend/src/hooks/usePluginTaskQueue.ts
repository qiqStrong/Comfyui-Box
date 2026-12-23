/**
 * 插件管理页统一任务队列 Hook
 *
 * 复用环形队列轮询逻辑，数据源切换为插件管理 API 的统一任务池。
 */
import { useInstallQueue, UseInstallQueueOptions } from '@/components/PluginMarketplace/useInstallQueue'
import { pluginAPI } from '@/services/PluginAPIService'

export function usePluginTaskQueue(options: Omit<UseInstallQueueOptions, 'fetchTasks' | 'cancelTask'> = {}) {
  return useInstallQueue({
    ...options,
    fetchTasks: () => pluginAPI.getPluginTasks(),
    cancelTask: (taskId: string) => pluginAPI.cancelPluginTask(taskId),
  })
}
