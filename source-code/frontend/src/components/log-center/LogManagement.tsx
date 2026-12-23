/**
 * 日志管理：定时清理 / 备份设置、立即清理与备份、备份列表
 */

import { useCallback, useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'
import {
  Archive,
  Database,
  Eraser,
  HardDrive,
  Loader2,
  RefreshCw,
  Save,
  Trash2,
} from 'lucide-react'
import { Button, Card, CardContent, CardHeader, CardTitle, Input, Label, Switch } from '@/components/ui'
import { NativeSelect } from '@/components/ui/NativeSelect'
import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { LogRulesList } from '@/components/log-center/LogRulesList'
import { useSettingsStore } from '@/stores/useSettingsStore'
import { CLEANUP_INTERVAL_OPTIONS, MAX_FILE_SIZE_OPTIONS, formatLogSize } from '@/utils/logFormat'
import { cn } from '@/lib/utils'
import { toast } from '@/utils/toast'

const MB = 1024 * 1024
const MIN_SIZE_MB = 1
const MAX_SIZE_MB = 4096

interface LogFormState {
  maxFileSize: number
  keepDays: number
  maxFiles: number
  autoCleanup: boolean
  cleanupIntervalHours: number
  autoBackup: boolean
  backupKeepCount: number
}

interface BackupEntry {
  path: string
  name: string
  size: number
  size_formatted: string
  created_time: string
}

interface BackupsResponse {
  success: boolean
  backup_directory?: string
  backups?: BackupEntry[]
  error?: string
}

interface CleanupResponse {
  success: boolean
  total_deleted?: number
  error?: string
}

interface BackupCreateResponse {
  success: boolean
  backup?: { name: string; file_count: number }
  error?: string
}

interface LogListSummary {
  success: boolean
  total_size?: number
  total_size_formatted?: string
}

type ApiFn = (...args: unknown[]) => Promise<unknown>

function getApiFn(name: string): ApiFn | undefined {
  const api = window.pywebview?.api as unknown as Record<string, ApiFn | undefined> | undefined
  return api?.[name]
}

function clampInt(value: number, min: number, max: number, fallback: number): number {
  if (!Number.isFinite(value)) return fallback
  return Math.min(max, Math.max(min, Math.round(value)))
}

interface LogManagementProps {
  /**
   * 保存按钮挂载容器（由页面右上角提供）。
   * - undefined：独立使用，按钮渲染在组件底部（兼容单独渲染/测试）
   * - null：外部管理但槽位尚未就绪，暂不渲染按钮避免底部闪现
   * - HTMLElement：通过 portal 把按钮渲染到右上角
   */
  saveSlot?: HTMLElement | null
}

export function LogManagement({ saveSlot }: LogManagementProps) {
  const { t } = useTranslation()
  const systemSettings = useSettingsStore((state) => state.systemSettings)
  const updateSystemSettings = useSettingsStore((state) => state.updateSystemSettings)
  const loadSystemSettings = useSettingsStore((state) => state.loadSystemSettings)

  const [form, setForm] = useState<LogFormState>({
    maxFileSize: systemSettings.logMaxFileSize,
    keepDays: systemSettings.logKeepDays,
    maxFiles: systemSettings.logMaxFiles,
    autoCleanup: systemSettings.logAutoCleanup,
    cleanupIntervalHours: systemSettings.logCleanupIntervalHours,
    autoBackup: systemSettings.logAutoBackup,
    backupKeepCount: systemSettings.logBackupKeepCount,
  })
  const [saving, setSaving] = useState(false)
  const [busyAction, setBusyAction] = useState<'cleanup' | 'backup' | 'refresh' | null>(null)
  const [systemSummary, setSystemSummary] = useState('0 B')
  const [comfyuiSummary, setComfyuiSummary] = useState('0 B')
  const [backups, setBackups] = useState<BackupEntry[]>([])
  const [backupDirectory, setBackupDirectory] = useState('')
  const [cleanupConfirmOpen, setCleanupConfirmOpen] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<BackupEntry | null>(null)
  // 单文件上限以 MB 为单位手写，避免输入过程中被字节换算打断
  const [sizeInput, setSizeInput] = useState(() =>
    String(Math.round(systemSettings.logMaxFileSize / MB))
  )

  // 后端设置变化时同步表单（例如首次加载完成）
  useEffect(() => {
    setForm({
      maxFileSize: systemSettings.logMaxFileSize,
      keepDays: systemSettings.logKeepDays,
      maxFiles: systemSettings.logMaxFiles,
      autoCleanup: systemSettings.logAutoCleanup,
      cleanupIntervalHours: systemSettings.logCleanupIntervalHours,
      autoBackup: systemSettings.logAutoBackup,
      backupKeepCount: systemSettings.logBackupKeepCount,
    })
    setSizeInput(String(Math.round(systemSettings.logMaxFileSize / MB)))
  }, [
    systemSettings.logMaxFileSize,
    systemSettings.logKeepDays,
    systemSettings.logMaxFiles,
    systemSettings.logAutoCleanup,
    systemSettings.logCleanupIntervalHours,
    systemSettings.logAutoBackup,
    systemSettings.logBackupKeepCount,
  ])

  const refreshStats = useCallback(async () => {
    try {
      const systemFn = getApiFn('list_system_log_files')
      const comfyFn = getApiFn('list_comfyui_log_files')
      const backupFn = getApiFn('list_log_backups')
      const [systemResult, comfyResult, backupResult] = await Promise.all([
        systemFn ? (systemFn() as Promise<LogListSummary>) : Promise.resolve(null),
        comfyFn ? (comfyFn() as Promise<LogListSummary>) : Promise.resolve(null),
        backupFn ? (backupFn() as Promise<BackupsResponse>) : Promise.resolve(null),
      ])
      if (systemResult?.success) {
        setSystemSummary(systemResult.total_size_formatted || formatLogSize(systemResult.total_size))
      }
      if (comfyResult?.success) {
        setComfyuiSummary(comfyResult.total_size_formatted || formatLogSize(comfyResult.total_size))
      }
      if (backupResult?.success) {
        setBackups(backupResult.backups || [])
        setBackupDirectory(backupResult.backup_directory || '')
      }
    } catch (error) {
      console.error('[LogManagement] 刷新日志统计失败:', error)
    }
  }, [])

  useEffect(() => {
    loadSystemSettings()
    refreshStats()
  }, [loadSystemSettings, refreshStats])

  const backupsSize = backups.reduce((sum, item) => sum + (item.size || 0), 0)

  const handleSizeInputChange = (raw: string) => {
    setSizeInput(raw)
    const mb = Number(raw)
    if (Number.isFinite(mb) && mb >= MIN_SIZE_MB) {
      setForm((previous) => ({
        ...previous,
        maxFileSize: Math.round(Math.min(MAX_SIZE_MB, mb) * MB),
      }))
    }
  }

  const handleSizePreset = (bytes: number) => {
    setSizeInput(String(Math.round(bytes / MB)))
    setForm((previous) => ({ ...previous, maxFileSize: bytes }))
  }

  const handleSave = async () => {
    setSaving(true)
    try {
      const clamped: LogFormState = {
        maxFileSize: clampInt(Math.round(form.maxFileSize / MB), MIN_SIZE_MB, MAX_SIZE_MB, 100) * MB,
        keepDays: clampInt(form.keepDays, 1, 365, 30),
        maxFiles: clampInt(form.maxFiles, 1, 100, 10),
        autoCleanup: form.autoCleanup,
        cleanupIntervalHours: clampInt(form.cleanupIntervalHours, 1, 168, 24),
        autoBackup: form.autoBackup,
        backupKeepCount: clampInt(form.backupKeepCount, 1, 50, 10),
      }
      setForm(clamped)
      setSizeInput(String(Math.round(clamped.maxFileSize / MB)))
      await updateSystemSettings({
        logMaxFileSize: clamped.maxFileSize,
        logKeepDays: clamped.keepDays,
        logMaxFiles: clamped.maxFiles,
        logAutoCleanup: clamped.autoCleanup,
        logCleanupIntervalHours: clamped.cleanupIntervalHours,
        logAutoBackup: clamped.autoBackup,
        logBackupKeepCount: clamped.backupKeepCount,
      })
      toast.success(t('logCenter.manage.saved'))
    } catch (error) {
      console.error('[LogManagement] 保存日志设置失败:', error)
      toast.error(t('logCenter.manage.saveFailed'))
    } finally {
      setSaving(false)
    }
  }

  const handleCleanup = async () => {
    const cleanupFn = getApiFn('cleanup_logs')
    if (!cleanupFn) {
      toast.error(t('logCenter.manage.cleanupFailed'))
      return
    }
    setBusyAction('cleanup')
    try {
      const result = (await cleanupFn()) as CleanupResponse
      if (result?.success) {
        const deleted = result.total_deleted || 0
        if (deleted > 0) {
          toast.success(t('logCenter.manage.cleanupDone', { count: deleted }))
        } else {
          toast.info(t('logCenter.manage.cleanupNone'))
        }
        await refreshStats()
      } else {
        toast.error(result?.error || t('logCenter.manage.cleanupFailed'))
      }
    } catch (error) {
      console.error('[LogManagement] 清理日志失败:', error)
      toast.error(t('logCenter.manage.cleanupFailed'))
    } finally {
      setBusyAction(null)
    }
  }

  const handleBackup = async () => {
    const backupFn = getApiFn('create_log_backup')
    if (!backupFn) {
      toast.error(t('logCenter.manage.backupFailed'))
      return
    }
    setBusyAction('backup')
    try {
      const result = (await backupFn()) as BackupCreateResponse
      if (result?.success && result.backup) {
        toast.success(
          t('logCenter.manage.backupDone', {
            count: result.backup.file_count,
            name: result.backup.name,
          })
        )
        await refreshStats()
      } else {
        toast.error(result?.error || t('logCenter.manage.backupFailed'))
      }
    } catch (error) {
      console.error('[LogManagement] 备份日志失败:', error)
      toast.error(t('logCenter.manage.backupFailed'))
    } finally {
      setBusyAction(null)
    }
  }

  const handleDeleteBackup = async () => {
    if (!deleteTarget) return
    const deleteFn = getApiFn('delete_log_backup')
    if (!deleteFn) {
      toast.error(t('logCenter.manage.deleteFailed'))
      return
    }
    try {
      const result = (await deleteFn(deleteTarget.path)) as { success: boolean; error?: string }
      if (result?.success) {
        toast.success(t('logCenter.manage.deleteDone'))
        await refreshStats()
      } else {
        toast.error(result?.error || t('logCenter.manage.deleteFailed'))
      }
    } catch (error) {
      console.error('[LogManagement] 删除备份失败:', error)
      toast.error(t('logCenter.manage.deleteFailed'))
    } finally {
      setDeleteTarget(null)
    }
  }

  const handleRefresh = async () => {
    setBusyAction('refresh')
    try {
      await refreshStats()
    } finally {
      setBusyAction(null)
    }
  }

  const saveButton = (
    <Button onClick={handleSave} disabled={saving} title={t('logCenter.manage.saveHint')}>
      {saving ? (
        <Loader2 className="mr-2 size-4 animate-spin" />
      ) : (
        <Save className="mr-2 size-4" />
      )}
      {t('logCenter.manage.save')}
    </Button>
  )

  return (
    <div className="space-y-6">
      {/* 按行对齐的网格：同一行左右卡片等高，备份列表独占整行 */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="flex flex-col lg:col-start-1 lg:row-start-1">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Database className="size-5" />
              {t('logCenter.manage.rulesTitle')}
            </CardTitle>
          </CardHeader>
          <CardContent className="flex-1">
            <LogRulesList values={form} showHeader={false} />
          </CardContent>
        </Card>

        <Card className="flex flex-col lg:col-start-1 lg:row-start-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Eraser className="size-5" />
              {t('logCenter.manage.cleanupTitle')}
            </CardTitle>
          </CardHeader>
          <CardContent className="flex-1 space-y-4">
            <div className="flex items-start justify-between gap-4">
              <div className="space-y-1">
                <Label className="text-sm font-medium">{t('logCenter.manage.autoCleanup')}</Label>
                <p className="text-xs text-muted-foreground">
                  {t('logCenter.manage.autoCleanupHint')}
                </p>
              </div>
              <Switch
                aria-label={t('logCenter.manage.autoCleanup')}
                checked={form.autoCleanup}
                onCheckedChange={(checked) => setForm({ ...form, autoCleanup: checked })}
              />
            </div>

            {/* 统一两列网格：标签列 + 控件列（等宽输入框 + 等宽单位列），保证所有输入框与单位文字严格对齐 */}
            <div className="grid grid-cols-[1fr_auto] items-center gap-4">
              <Label className="text-sm font-medium">{t('logCenter.manage.interval')}</Label>
              <div className="flex items-center gap-2">
                <NativeSelect
                  value={String(form.cleanupIntervalHours)}
                  onValueChange={(value) =>
                    setForm({ ...form, cleanupIntervalHours: Number(value) || 24 })
                  }
                  className="w-28"
                  disabled={!form.autoCleanup}
                >
                  {CLEANUP_INTERVAL_OPTIONS.map((hours) => (
                    <option key={hours} value={String(hours)}>
                      {hours}
                    </option>
                  ))}
                </NativeSelect>
                <span className="w-14 shrink-0 text-sm text-muted-foreground">
                  {t('logCenter.manage.intervalUnit')}
                </span>
              </div>

              <Label className="text-sm font-medium">{t('logCenter.manage.keepDays')}</Label>
              <div className="flex items-center gap-2">
                <Input
                  type="number"
                  min={1}
                  max={365}
                  value={form.keepDays}
                  onChange={(event) =>
                    setForm({ ...form, keepDays: Number(event.target.value) })
                  }
                  className="w-28 [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
                />
                <span className="w-14 shrink-0 text-sm text-muted-foreground">
                  {t('logCenter.manage.keepDaysUnit')}
                </span>
              </div>

              <Label className="text-sm font-medium">{t('logCenter.manage.maxFiles')}</Label>
              <div className="flex items-center gap-2">
                <Input
                  type="number"
                  min={1}
                  max={100}
                  value={form.maxFiles}
                  onChange={(event) =>
                    setForm({ ...form, maxFiles: Number(event.target.value) })
                  }
                  className="w-28 [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
                />
                <span className="w-14 shrink-0 text-sm text-muted-foreground">
                  {t('logCenter.manage.maxFilesUnit')}
                </span>
              </div>

              <Label className="text-sm font-medium">{t('logCenter.manage.maxFileSize')}</Label>
              <div className="flex flex-col items-start gap-2">
                <div className="flex items-center gap-2">
                  <Input
                    type="number"
                    aria-label={t('logCenter.manage.maxFileSize')}
                    min={MIN_SIZE_MB}
                    max={MAX_SIZE_MB}
                    value={sizeInput}
                    onChange={(event) => handleSizeInputChange(event.target.value)}
                    className="w-28 [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
                  />
                  <span className="w-14 shrink-0 text-sm text-muted-foreground">
                    {t('logCenter.manage.maxFileSizeUnit')}
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {MAX_FILE_SIZE_OPTIONS.map((option) => (
                    <Button
                      key={option.value}
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => handleSizePreset(option.value)}
                      className={cn(
                        'h-6 px-2 text-xs',
                        form.maxFileSize === option.value && 'border-primary text-primary'
                      )}
                    >
                      {option.value / MB}
                    </Button>
                  ))}
                </div>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card className="flex flex-col lg:col-start-2 lg:row-start-1">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Archive className="size-5" />
              {t('logCenter.manage.backupTitle')}
            </CardTitle>
          </CardHeader>
          <CardContent className="flex-1 space-y-4">
            <div className="flex items-start justify-between gap-4">
              <div className="space-y-1">
                <Label className="text-sm font-medium">{t('logCenter.manage.autoBackup')}</Label>
                <p className="text-xs text-muted-foreground">
                  {t('logCenter.manage.autoBackupHint')}
                </p>
              </div>
              <Switch
                aria-label={t('logCenter.manage.autoBackup')}
                checked={form.autoBackup}
                onCheckedChange={(checked) => setForm({ ...form, autoBackup: checked })}
              />
            </div>

            <div className="flex items-center justify-between gap-4">
              <Label className="text-sm font-medium">{t('logCenter.manage.backupKeepCount')}</Label>
              <div className="flex items-center gap-2">
                <Input
                  type="number"
                  min={1}
                  max={50}
                  value={form.backupKeepCount}
                  onChange={(event) =>
                    setForm({ ...form, backupKeepCount: Number(event.target.value) })
                  }
                  className="w-28 [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
                />
                <span className="w-14 shrink-0 text-sm text-muted-foreground">
                  {t('logCenter.manage.backupKeepCountUnit')}
                </span>
              </div>
            </div>

          </CardContent>
        </Card>

        <Card className="flex flex-col lg:col-start-2 lg:row-start-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <HardDrive className="size-5" />
              {t('logCenter.manage.actionsTitle')}
            </CardTitle>
          </CardHeader>
          <CardContent className="flex-1 space-y-4">
            <p className="text-xs text-muted-foreground">
              {t('logCenter.manage.storage', {
                system: systemSummary,
                comfyui: comfyuiSummary,
                backups: formatLogSize(backupsSize),
              })}
            </p>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="outline"
                onClick={() => setCleanupConfirmOpen(true)}
                disabled={busyAction !== null}
              >
                {busyAction === 'cleanup' ? (
                  <Loader2 className="mr-2 size-4 animate-spin" />
                ) : (
                  <Eraser className="mr-2 size-4" />
                )}
                {t('logCenter.manage.cleanupNow')}
              </Button>
              <Button variant="outline" onClick={handleBackup} disabled={busyAction !== null}>
                {busyAction === 'backup' ? (
                  <Loader2 className="mr-2 size-4 animate-spin" />
                ) : (
                  <Archive className="mr-2 size-4" />
                )}
                {t('logCenter.manage.backupNow')}
              </Button>
              <Button variant="ghost" onClick={handleRefresh} disabled={busyAction !== null}>
                <RefreshCw className={busyAction === 'refresh' ? 'mr-2 size-4 animate-spin' : 'mr-2 size-4'} />
                {t('logCenter.viewer.refresh')}
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card className="flex flex-col lg:col-span-2 lg:row-start-3">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Archive className="size-5" />
              {t('logCenter.manage.backupList')}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {backupDirectory && (
              <div className="flex items-center gap-2 text-xs text-muted-foreground">
                <span className="shrink-0">{t('logCenter.manage.backupDirectory')}:</span>
                <code className="truncate rounded bg-muted px-1.5 py-0.5" title={backupDirectory}>
                  {backupDirectory}
                </code>
              </div>
            )}
            {backups.length === 0 ? (
              <div className="rounded-lg border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
                <p>{t('logCenter.manage.backupEmpty')}</p>
                <p className="mt-1 text-xs">{t('logCenter.manage.backupEmptyHint')}</p>
              </div>
            ) : (
              <div className="space-y-1">
                {backups.map((backup) => (
                  <div
                    key={backup.path}
                    className="flex items-center justify-between gap-3 rounded-md p-2 hover:bg-muted/50"
                  >
                    <div className="min-w-0">
                      <div className="truncate font-mono text-xs" title={backup.name}>
                        {backup.name}
                      </div>
                      <div className="mt-0.5 text-[11px] text-muted-foreground">
                        {backup.created_time} · {backup.size_formatted}
                      </div>
                    </div>
                    <Button
                      variant="ghost"
                      size="sm"
                      className="shrink-0 text-destructive hover:text-destructive"
                      onClick={() => setDeleteTarget(backup)}
                    >
                      <Trash2 className="mr-1 size-3.5" />
                      {t('logCenter.manage.deleteBackup')}
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {saveSlot === undefined ? (
        <div className="flex items-center justify-end gap-3 border-t border-border pt-4">
          <span className="text-xs text-muted-foreground">{t('logCenter.manage.saveHint')}</span>
          {saveButton}
        </div>
      ) : (
        saveSlot && createPortal(saveButton, saveSlot)
      )}

      <ConfirmDialog
        open={cleanupConfirmOpen}
        onOpenChange={setCleanupConfirmOpen}
        title={t('logCenter.manage.cleanupConfirmTitle')}
        description={t('logCenter.manage.cleanupConfirmDesc', {
          keepDays: form.keepDays,
          maxFiles: form.maxFiles,
        })}
        confirmText={t('logCenter.manage.cleanupNow')}
        cancelText={t('common.cancel')}
        onConfirm={handleCleanup}
        loading={busyAction === 'cleanup'}
      />

      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null)
        }}
        title={t('logCenter.manage.deleteConfirmTitle')}
        description={t('logCenter.manage.deleteConfirmDesc', {
          name: deleteTarget?.name || '',
        })}
        confirmText={t('logCenter.manage.deleteBackup')}
        cancelText={t('common.cancel')}
        variant="destructive"
        onConfirm={handleDeleteBackup}
      />
    </div>
  )
}
