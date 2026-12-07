/**
 * 后台更新下载指示器
 *
 * 挂在应用根层（main.tsx 的 AppInitializer），所以下载过程中用户切到任何页面
 * 都能看到进度，也可以继续使用软件。下载完成后若 ComfyUI 没在跑，会倒计时
 * 自动重启安装；ComfyUI 正在运行时只提示、不自动重启，避免打断生成任务。
 */

import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { AlertCircle, CheckCircle2, Download, RotateCcw, X } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { Progress } from '@/components/ui/progress'
import { useAppUpdateStore } from '@/stores/useAppUpdateStore'
import { useProcessStore } from '@/stores/useProcessStore'
import { useUpdateDownload } from '@/hooks/useUpdateDownload'

/** 轮询间隔。500ms 足够让进度条看起来是连续的，又不会把桥接层压满 */
const POLL_INTERVAL_MS = 500

/** 下载完成后自动重启的倒计时，给用户留出取消的机会 */
const AUTO_APPLY_SECONDS = 10

function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function formatSpeed(bytesPerSecond: number): string {
  if (!bytesPerSecond || bytesPerSecond <= 0) return ''
  if (bytesPerSecond < 1024 * 1024) return `${(bytesPerSecond / 1024).toFixed(0)} KB/s`
  return `${(bytesPerSecond / (1024 * 1024)).toFixed(1)} MB/s`
}

function formatEta(seconds: number | null): string {
  if (seconds === null || seconds === undefined || seconds < 0) return ''
  if (seconds < 60) return `${seconds}s`
  const minutes = Math.floor(seconds / 60)
  const rest = seconds % 60
  return `${minutes}:${String(rest).padStart(2, '0')}`
}

export function UpdateDownloadIndicator() {
  const { t } = useTranslation()
  const {
    downloadState,
    downloadProgress,
    downloadError,
    isDownloadPanelDismissed,
    updateInfo,
    setDownloadStatus,
    dismissDownloadPanel
  } = useAppUpdateStore()
  const isComfyRunning = useProcessStore((state) => state.status.isRunning)
  const { cancelDownload, applyUpdate, startDownload } = useUpdateDownload()

  const [autoApplyIn, setAutoApplyIn] = useState<number | null>(null)
  const [applyFailed, setApplyFailed] = useState(false)
  const appliedRef = useRef(false)

  // 下载中才轮询。状态一旦落到终态，effect 清理函数会停掉定时器。
  useEffect(() => {
    if (downloadState !== 'downloading') return

    const api = (window as any).pywebview?.api
    if (!api?.get_download_status) return

    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | null = null

    const tick = async () => {
      if (cancelled) return
      try {
        const status = await api.get_download_status()
        if (!cancelled && status?.success) {
          setDownloadStatus(status)
        }
      } catch (error) {
        // 单次轮询失败不改状态：后端线程还在跑，下一轮会补上
        console.warn('[UpdateDownloadIndicator] 获取下载状态失败:', error)
      }
      if (!cancelled) {
        timer = setTimeout(tick, POLL_INTERVAL_MS)
      }
    }

    timer = setTimeout(tick, POLL_INTERVAL_MS)

    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [downloadState, setDownloadStatus])

  // 下载完成后的自动重启倒计时。ComfyUI 正在运行时一律不自动重启。
  useEffect(() => {
    if (downloadState !== 'ready') {
      appliedRef.current = false
      setAutoApplyIn(null)
      setApplyFailed(false)
      return
    }

    if (isComfyRunning || appliedRef.current) {
      setAutoApplyIn(null)
      return
    }

    setAutoApplyIn(AUTO_APPLY_SECONDS)
  }, [downloadState, isComfyRunning])

  useEffect(() => {
    if (autoApplyIn === null) return

    if (autoApplyIn <= 0) {
      if (appliedRef.current) return
      appliedRef.current = true
      // 必须先把倒计时清掉再发起重启：
      // apply_update 失败时（更新器 exe 缺失、目录无权限）进程不会退出，
      // 界面就会永远停在「0 秒后自动重启安装」——既没重启也没报错。
      setAutoApplyIn(null)
      void applyUpdate().then((ok) => {
        if (!ok) setApplyFailed(true)
      })
      return
    }

    const timer = setTimeout(() => {
      setAutoApplyIn((prev) => (prev === null ? null : prev - 1))
    }, 1000)

    return () => clearTimeout(timer)
  }, [autoApplyIn, applyUpdate])

  const handleCancelAutoApply = () => {
    appliedRef.current = true
    setAutoApplyIn(null)
  }

  const handleManualApply = () => {
    appliedRef.current = true
    setAutoApplyIn(null)
    setApplyFailed(false)
    void applyUpdate().then((ok) => {
      if (!ok) setApplyFailed(true)
    })
  }

  const handleRetry = () => {
    void startDownload()
  }

  const isVisible =
    !isDownloadPanelDismissed &&
    (downloadState === 'downloading' || downloadState === 'ready' || downloadState === 'error')

  if (!isVisible) return null

  const targetVersion = updateInfo?.latestVersion || ''
  const speedText = formatSpeed(downloadProgress.speedBps)
  const etaText = formatEta(downloadProgress.etaSeconds)
  const metaParts = [
    downloadProgress.total > 0
      ? `${formatBytes(downloadProgress.downloaded)} / ${formatBytes(downloadProgress.total)}`
      : '',
    speedText,
    etaText ? t('update.remainingTime', { eta: etaText }) : ''
  ].filter(Boolean)

  return (
    <div
      role="status"
      aria-live="polite"
      className="fixed bottom-6 right-6 z-50 w-[360px] rounded-xl border border-border bg-card p-4 text-card-foreground shadow-lg"
    >
      <div className="mb-3 flex items-start justify-between gap-3">
        <div className="flex items-start gap-2.5">
          {downloadState === 'downloading' && (
            <Download className="mt-0.5 size-5 shrink-0 animate-pulse text-primary" />
          )}
          {downloadState === 'ready' && (
            <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-success" />
          )}
          {downloadState === 'error' && (
            <AlertCircle className="mt-0.5 size-5 shrink-0 text-destructive" />
          )}
          <div className="space-y-0.5">
            <p className="text-sm font-medium">
              {downloadState === 'downloading' && t('update.backgroundDownloading')}
              {downloadState === 'ready' && t('update.backgroundReady')}
              {downloadState === 'error' && t('update.backgroundFailed')}
            </p>
            {targetVersion && (
              <p className="font-mono text-xs text-muted-foreground">{targetVersion}</p>
            )}
          </div>
        </div>
        <Button
          variant="ghost"
          size="icon"
          className="size-6 shrink-0"
          onClick={dismissDownloadPanel}
          title={t('update.hidePanel')}
          aria-label={t('update.hidePanel')}
        >
          <X className="size-3.5" />
        </Button>
      </div>

      {downloadState === 'downloading' && (
        <div className="space-y-2">
          <Progress value={downloadProgress.percentage} className="h-2" />
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>{downloadProgress.percentage}%</span>
            <span className="truncate pl-2 text-right">{metaParts.join(' · ')}</span>
          </div>
          <div className="flex items-center justify-between pt-1">
            <span className="text-xs text-muted-foreground">{t('update.canUseWhileDownloading')}</span>
            <Button variant="ghost" size="sm" onClick={() => void cancelDownload()}>
              {t('update.cancelDownload')}
            </Button>
          </div>
        </div>
      )}

      {downloadState === 'ready' && (
        <div className="space-y-3">
          {autoApplyIn !== null ? (
            <p className="text-xs text-muted-foreground">
              {t('update.autoRestartIn', { seconds: autoApplyIn })}
            </p>
          ) : applyFailed ? (
            <p className="text-xs text-destructive">{t('update.applyFailed')}</p>
          ) : (
            <p className="text-xs text-muted-foreground">
              {isComfyRunning ? t('update.autoRestartPaused') : t('update.restartToUpdate')}
            </p>
          )}
          <div className="flex gap-2">
            <Button size="sm" className="flex-1" onClick={handleManualApply}>
              <RotateCcw className="mr-1.5 size-3.5" />
              {t('update.restartNow')}
            </Button>
            {autoApplyIn !== null && (
              <Button variant="outline" size="sm" onClick={handleCancelAutoApply}>
                {t('update.later')}
              </Button>
            )}
          </div>
        </div>
      )}

      {downloadState === 'error' && (
        <div className="space-y-3">
          <p className="break-words text-xs text-destructive">
            {downloadError || t('update.downloadError')}
          </p>
          <div className="flex gap-2">
            <Button size="sm" className="flex-1" onClick={handleRetry}>
              {t('update.retry')}
            </Button>
            <Button variant="outline" size="sm" onClick={dismissDownloadPanel}>
              {t('common.close')}
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}

export default UpdateDownloadIndicator
