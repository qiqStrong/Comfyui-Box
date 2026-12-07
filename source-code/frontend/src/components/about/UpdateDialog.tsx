import { useState, useCallback, useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { Download, RotateCcw, AlertCircle, CheckCircle, ExternalLink } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { useAppUpdateStore } from '@/stores/useAppUpdateStore'
import { useUpdateDownload } from '@/hooks/useUpdateDownload'
import { toast } from '@/utils/toast'

/**
 * 弹框只负责「发现更新 → 交给后台」。下载进度不在这里展示：
 * 过去这里是 `await api.download_update()`，148MB 的包会把界面占住好几分钟。
 * 现在点「立即下载」就关掉弹框，进度由根层的 UpdateDownloadIndicator 接管。
 */
type UpdateStatus = 'available' | 'ready' | 'error'

interface UpdateDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  currentVersion: string
}

export function UpdateDialog({ open, onOpenChange, currentVersion }: UpdateDialogProps) {
  const { t } = useTranslation()
  const [status, setStatus] = useState<UpdateStatus>('available')
  const [error, setError] = useState<string | null>(null)

  const { updateInfo, downloadState, downloadError } = useAppUpdateStore()
  const { startDownload, applyUpdate } = useUpdateDownload()

  const formatFileSize = (bytes: number): string => {
    if (bytes < 1024) return `${bytes} B`
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  }

  const formatDate = (dateString: string): string => {
    if (!dateString) return '-'
    try {
      const date = new Date(dateString)
      return date.toLocaleDateString('zh-CN', {
        year: 'numeric',
        month: 'long',
        day: 'numeric'
      })
    } catch {
      return dateString
    }
  }

  // 重新打开时按全局下载状态决定展示哪一屏：
  // 已经下载完就直接给「重启并更新」，别让用户再点一次下载
  useEffect(() => {
    if (!open) return

    if (downloadState === 'ready') {
      setStatus('ready')
      setError(null)
    } else if (downloadState === 'error') {
      setStatus('error')
      setError(downloadError || null)
    } else {
      setStatus('available')
      setError(null)
    }
  }, [open, downloadState, downloadError])

  const handleDownloadUpdate = useCallback(async () => {
    const started = await startDownload()
    if (!started) {
      setStatus('error')
      return
    }
    toast.success(t('update.backgroundStarted'), {
      description: t('update.backgroundStartedDesc')
    })
    onOpenChange(false)
  }, [startDownload, t, onOpenChange])

  const handleApplyUpdate = useCallback(async () => {
    const applied = await applyUpdate()
    if (!applied) {
      setStatus('error')
      setError(t('update.updateError'))
    }
  }, [applyUpdate, t])

  const renderContent = () => {
    if (status === 'ready') {
      return (
        <div className="flex flex-col items-center justify-center gap-6 py-8">
          <CheckCircle className="size-10 text-success" />
          <div className="space-y-2 text-center">
            <p className="font-medium">{t('update.readyToUpdate') || '更新已准备就绪'}</p>
            <p className="text-sm text-muted-foreground">{t('update.pleaseWait') || '请稍候'}</p>
          </div>
          <Button onClick={handleApplyUpdate} size="lg">
            <RotateCcw className="mr-2 size-4" />
            {t('update.restartToUpdate') || '重启应用以完成更新'}
          </Button>
        </div>
      )
    }

    if (status === 'error') {
      return (
        <div className="flex flex-col items-center justify-center gap-6 py-8">
          <AlertCircle className="size-10 text-destructive" />
          <p className="text-destructive">{error || t('update.updateError') || '更新失败'}</p>
          <div className="flex gap-2">
            <Button onClick={handleDownloadUpdate} variant="outline" size="sm">
              {t('update.retry') || '重试'}
            </Button>
            <Button onClick={() => onOpenChange(false)} variant="ghost" size="sm">
              {t('common.close') || '关闭'}
            </Button>
          </div>
        </div>
      )
    }

    return (
      <div className="space-y-6">
        <div className="flex items-center gap-2 text-primary">
          <CheckCircle className="size-5" />
          <span className="font-semibold">{t('update.foundUpdate') || '发现新版本'}</span>
        </div>

        <div className="grid grid-cols-3 gap-6">
          <div className="space-y-4">
            <div className="space-y-3">
              <div className="flex items-center justify-between border-b border-border/50 py-2">
                <span className="text-sm text-muted-foreground">{t('update.currentVersion') || '当前版本'}</span>
                <span className="font-mono text-sm">{updateInfo?.currentVersion || currentVersion}</span>
              </div>
              <div className="flex items-center justify-between border-b border-border/50 py-2">
                <span className="text-sm text-muted-foreground">{t('update.latestVersion') || '最新版本'}</span>
                <span className="font-mono text-sm font-medium text-primary">{updateInfo?.latestVersion}</span>
              </div>
              {updateInfo?.fileSize && (
                <div className="flex items-center justify-between border-b border-border/50 py-2">
                  <span className="text-sm text-muted-foreground">{t('update.fileSize') || '文件大小'}</span>
                  <span className="text-sm">{formatFileSize(updateInfo.fileSize)}</span>
                </div>
              )}
              {updateInfo?.publishedAt && (
                <div className="flex items-center justify-between py-2">
                  <span className="text-sm text-muted-foreground">{t('update.releaseDate') || '发布日期'}</span>
                  <span className="text-sm">{formatDate(updateInfo.publishedAt)}</span>
                </div>
              )}
            </div>

            <div className="flex flex-col gap-2">
              <Button onClick={handleDownloadUpdate} size="sm" className="w-full">
                <Download className="mr-2 size-4" />
                {downloadState === 'downloading'
                  ? (t('update.downloading') || '正在下载更新...')
                  : (t('update.downloadNow') || '立即下载')}
              </Button>
              <Button onClick={() => onOpenChange(false)} variant="outline" size="sm" className="w-full">
                {t('update.remindLater') || '稍后提醒'}
              </Button>
            </div>
          </div>

          <div className="col-span-2 flex flex-col">
            <div className="mb-2 flex items-center gap-2 text-sm font-medium text-muted-foreground">
              <ExternalLink className="size-4" />
              {t('update.releaseNotes') || '更新日志'}
            </div>
            <div className="max-h-64 flex-1 overflow-y-auto rounded-lg bg-muted/30 p-4">
              {updateInfo?.releaseNotes ? (
                <div className="whitespace-pre-wrap text-sm leading-relaxed">
                  {updateInfo.releaseNotes}
                </div>
              ) : (
                <div className="text-sm italic text-muted-foreground">
                  {t('update.noReleaseNotes') || '暂无更新日志'}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    )
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-h-[600px] sm:max-w-[800px]">
        <DialogHeader>
          <DialogTitle>{t('update.title') || '软件更新'}</DialogTitle>
        </DialogHeader>
        {renderContent()}
      </DialogContent>
    </Dialog>
  )
}

export default UpdateDialog
