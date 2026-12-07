/**
 * 后台下载更新的操作入口
 *
 * 下载不再是一个「点下去就等」的阻塞动作：`startDownload` 只负责把任务交给后端
 * 的后台线程，随后立刻返回。进度由根层的 `UpdateDownloadIndicator` 轮询渲染，
 * 用户可以在下载期间继续用软件，也可以关掉进度面板。
 */

import { useCallback } from 'react'
import { useTranslation } from 'react-i18next'
import { useAppUpdateStore } from '@/stores/useAppUpdateStore'
import { toast } from '@/utils/toast'

interface UpdateApi {
  start_background_download?: () => Promise<{ success: boolean; state?: string; error?: string }>
  get_download_status?: () => Promise<Record<string, unknown>>
  cancel_download?: () => Promise<{ success: boolean; message?: string }>
  apply_update?: () => Promise<{ success: boolean; message?: string }>
}

function getUpdateApi(): UpdateApi | null {
  const api = (window as any).pywebview?.api
  return api ?? null
}

export function useUpdateDownload() {
  const { t } = useTranslation()
  const setDownloadStatus = useAppUpdateStore((state) => state.setDownloadStatus)
  const resetDownload = useAppUpdateStore((state) => state.resetDownload)

  /** 启动后台下载。返回是否成功启动（不代表下载完成）。 */
  const startDownload = useCallback(async (): Promise<boolean> => {
    const api = getUpdateApi()

    if (!api?.start_background_download) {
      toast.error(t('update.downloadError'))
      return false
    }

    try {
      const result = await api.start_background_download()

      if (!result?.success) {
        toast.error(result?.error || t('update.downloadError'))
        return false
      }

      // 先把状态切到 downloading，让进度面板立刻出现，
      // 不用等第一次轮询（否则会有最多一个轮询周期的空窗）
      setDownloadStatus({
        state: result.state || 'downloading',
        downloaded: 0,
        total: 0,
        percentage: 0,
        speed_bps: 0,
        eta_seconds: null,
        error: null
      })
      return true
    } catch (error) {
      const message = error instanceof Error ? error.message : t('update.downloadError')
      toast.error(message)
      return false
    }
  }, [setDownloadStatus, t])

  /** 取消下载。已下载的部分会保留，下次可以续传。 */
  const cancelDownload = useCallback(async () => {
    const api = getUpdateApi()

    try {
      await api?.cancel_download?.()
    } catch (error) {
      console.warn('[UpdateDownload] 取消下载失败:', error)
    }

    resetDownload()
  }, [resetDownload])

  /** 应用更新（启动更新器并退出主程序）。成功后进程会直接退出，Promise 可能不会 resolve。 */
  const applyUpdate = useCallback(async (): Promise<boolean> => {
    const api = getUpdateApi()

    if (!api?.apply_update) {
      toast.error(t('update.updateError'))
      return false
    }

    try {
      const result = await api.apply_update()

      if (!result?.success) {
        toast.error(result?.message || t('update.updateError'))
        return false
      }

      return true
    } catch (error) {
      const message = error instanceof Error ? error.message : t('update.updateError')
      toast.error(message)
      return false
    }
  }, [t])

  return { startDownload, cancelDownload, applyUpdate }
}

export default useUpdateDownload
