import { useState, useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { X, Minimize2 } from 'lucide-react'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from '@/components/ui/dialog'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'
import { Button } from '@/components/ui/Button'
import { cn } from '@/lib/utils'

interface CloseConfirmDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  onClose: (dontAskAgain: boolean) => void
  onMinimize: (dontAskAgain: boolean) => void
  onCancel: () => void
}

export function CloseConfirmDialog({
  open,
  onOpenChange,
  onClose,
  onMinimize,
  onCancel,
}: CloseConfirmDialogProps) {
  const { t } = useTranslation()
  const [dontAskAgain, setDontAskAgain] = useState(false)
  // 已选择“关闭应用”或“最小化到托盘”时，随后的关闭弹框不再当作“取消”
  const actionTakenRef = useRef(false)

  useEffect(() => {
    if (open) {
      setDontAskAgain(false)
      actionTakenRef.current = false
    }
  }, [open])

  const handleOpenChange = (next: boolean) => {
    if (!next && !actionTakenRef.current) {
      onCancel()
    }
    onOpenChange(next)
  }

  const handleCancel = () => {
    actionTakenRef.current = true
    onCancel()
    onOpenChange(false)
  }

  const handleCloseApp = () => {
    console.log('[CloseConfirmDialog] handleCloseApp called, dontAskAgain:', dontAskAgain)
    actionTakenRef.current = true
    onOpenChange(false)
    console.log('[CloseConfirmDialog] onOpenChange(false) called, onClose next')
    onClose(dontAskAgain)
    console.log('[CloseConfirmDialog] onClose called')
  }

  const handleMinimizeToTray = () => {
    actionTakenRef.current = true
    onOpenChange(false)
    onMinimize(dontAskAgain)
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="overflow-hidden p-0 sm:max-w-[420px]">
        <DialogHeader className="px-6 pb-4 pt-6">
          <DialogTitle className="text-lg font-semibold">
            {t('titleBar.window.closeConfirmTitle')}
          </DialogTitle>
          <DialogDescription className="text-sm text-muted-foreground">
            {t('titleBar.window.closeConfirmDescription')}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3 px-6 pb-4">
          <button
            onClick={handleMinimizeToTray}
            className={cn(
              "w-full group flex items-center gap-4 p-4 rounded-lg",
              "border border-border bg-surface hover:bg-surface-active",
              "transition-all duration-200 cursor-pointer"
            )}
          >
            <div className="flex size-10 items-center justify-center rounded-full bg-brand/10 transition-colors group-hover:bg-brand/20">
              <Minimize2 className="size-5 text-brand" />
            </div>
            <div className="flex-1 text-left">
              <div className="font-medium text-foreground">
                {t('titleBar.window.minimizeToTray')}
              </div>
              <div className="mt-0.5 text-xs text-muted-foreground">
                {t('titleBar.window.minimizeToTrayHint')}
              </div>
            </div>
          </button>

          <button
            onClick={handleCloseApp}
            className={cn(
              "w-full group flex items-center gap-4 p-4 rounded-lg",
              "border border-danger/30 bg-danger/5 hover:bg-danger/10",
              "transition-all duration-200 cursor-pointer"
            )}
          >
            <div className="flex size-10 items-center justify-center rounded-full bg-danger/10 transition-colors group-hover:bg-danger/20">
              <X className="size-5 text-danger" />
            </div>
            <div className="flex-1 text-left">
              <div className="font-medium text-danger">
                {t('titleBar.window.closeAppAction')}
              </div>
              <div className="mt-0.5 text-xs text-danger/70">
                {t('titleBar.window.closeAppHint')}
              </div>
            </div>
          </button>
        </div>

        <div className="flex items-center justify-between gap-3 border-t border-border bg-muted/30 px-6 py-4">
          <Label className="flex cursor-pointer select-none items-center gap-2.5">
            <Checkbox
              checked={dontAskAgain}
              onCheckedChange={(checked) => setDontAskAgain(checked === true)}
            />
            <span className="text-sm text-muted-foreground">
              {t('titleBar.window.dontShowAgainHint')}
            </span>
          </Label>
          <Button variant="secondary" size="sm" onClick={handleCancel}>
            {t('common.cancel')}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}

export default CloseConfirmDialog