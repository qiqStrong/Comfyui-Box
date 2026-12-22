/**
 * 日志文件查看器：左侧文件列表 + 右侧内容预览
 * 支持系统日志（Box 自身运行日志）与 ComfyUI 终端日志两类历史文件
 */

import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import {
  AlertTriangle,
  Copy,
  FileText,
  Loader2,
  RefreshCw,
  Terminal,
} from 'lucide-react'
import { Button } from '@/components/ui'
import { cn } from '@/lib/utils'
import { toast } from '@/utils/toast'

export type LogKind = 'system' | 'comfyui'

interface LogFileEntry {
  path: string
  name: string
  size: number
  size_formatted: string
  created_time: string
  modified_time: string
  is_current: boolean
}

interface LogListResponse {
  success: boolean
  directory?: string
  log_files?: LogFileEntry[]
  total_size?: number
  total_size_formatted?: string
  error?: string
}

interface LogReadResponse {
  success: boolean
  name?: string
  size_formatted?: string
  truncated?: boolean
  content?: string
  error?: string
}

interface LogFileViewerProps {
  kind: LogKind
}

export function LogFileViewer({ kind }: LogFileViewerProps) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [files, setFiles] = useState<LogFileEntry[]>([])
  const [directory, setDirectory] = useState('')
  const [totalSummary, setTotalSummary] = useState('')
  const [selectedPath, setSelectedPath] = useState<string | null>(null)
  const [content, setContent] = useState('')
  const [contentMeta, setContentMeta] = useState<LogReadResponse | null>(null)
  const [loadingList, setLoadingList] = useState(false)
  const [loadingContent, setLoadingContent] = useState(false)

  const listApiName = kind === 'system' ? 'list_system_log_files' : 'list_comfyui_log_files'
  const readApiName = kind === 'system' ? 'read_system_log_file' : 'read_comfyui_log_file'

  const loadContent = useCallback(async (filePath: string) => {
    const api = window.pywebview?.api as unknown as Record<string, ((...args: unknown[]) => Promise<unknown>) | undefined> | undefined
    const readFn = api?.[readApiName]
    if (!readFn) {
      setContent('')
      setContentMeta(null)
      return
    }
    setLoadingContent(true)
    try {
      const result = (await readFn(filePath)) as LogReadResponse
      if (result?.success) {
        setContent(result.content || '')
        setContentMeta(result)
      } else {
        setContent('')
        setContentMeta(null)
        toast.error(result?.error || t('logCenter.viewer.readFailed'))
      }
    } catch (error) {
      console.error('[LogFileViewer] 读取日志失败:', error)
      toast.error(t('logCenter.viewer.readFailed'))
    } finally {
      setLoadingContent(false)
    }
  }, [readApiName, t])

  const loadList = useCallback(async (preferredPath?: string | null) => {
    const api = window.pywebview?.api as unknown as Record<string, (() => Promise<unknown>) | undefined> | undefined
    const listFn = api?.[listApiName]
    if (!listFn) {
      setFiles([])
      setDirectory('')
      setTotalSummary('')
      return
    }
    setLoadingList(true)
    try {
      const result = (await listFn()) as LogListResponse
      if (!result?.success) {
        toast.error(result?.error || t('logCenter.viewer.listFailed'))
        return
      }
      const entries = result.log_files || []
      setFiles(entries)
      setDirectory(result.directory || '')
      setTotalSummary(
        t('logCenter.viewer.totalSize', {
          count: entries.length,
          size: result.total_size_formatted || '0 B',
        })
      )

      const preferred = preferredPath
        ? entries.find((item) => item.path === preferredPath)
        : undefined
      const target = preferred || entries.find((item) => item.is_current) || entries[0]
      if (target) {
        setSelectedPath(target.path)
        await loadContent(target.path)
      } else {
        setSelectedPath(null)
        setContent('')
        setContentMeta(null)
      }
    } catch (error) {
      console.error('[LogFileViewer] 获取日志列表失败:', error)
      toast.error(t('logCenter.viewer.listFailed'))
    } finally {
      setLoadingList(false)
    }
  }, [listApiName, loadContent, t])

  useEffect(() => {
    loadList()
  }, [loadList])

  const handleSelect = (filePath: string) => {
    setSelectedPath(filePath)
    loadContent(filePath)
  }

  const handleCopy = async () => {
    if (!content) return
    try {
      await navigator.clipboard.writeText(content)
      toast.success(t('logCenter.viewer.copied'))
    } catch (error) {
      console.error('[LogFileViewer] 复制失败:', error)
      toast.error(t('logCenter.viewer.copyFailed'))
    }
  }

  return (
    <div className="space-y-4">
      {/* 顶部工具条 */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <span className="shrink-0">{t('logCenter.viewer.directory')}:</span>
            <code className="truncate rounded bg-muted px-1.5 py-0.5 text-xs" title={directory}>
              {directory || '-'}
            </code>
          </div>
          {totalSummary && (
            <div className="text-xs text-muted-foreground">{totalSummary}</div>
          )}
        </div>
        <div className="flex items-center gap-2">
          {kind === 'comfyui' && (
            <Button variant="outline" size="sm" onClick={() => navigate('/terminal')}>
              <Terminal className="mr-2 size-4" />
              {t('logCenter.viewer.openTerminal')}
            </Button>
          )}
          <Button variant="outline" size="sm" onClick={() => loadList(selectedPath)} disabled={loadingList}>
            <RefreshCw className={cn('mr-2 size-4', loadingList && 'animate-spin')} />
            {t('logCenter.viewer.refresh')}
          </Button>
          <Button variant="outline" size="sm" onClick={handleCopy} disabled={!content}>
            <Copy className="mr-2 size-4" />
            {t('logCenter.viewer.copy')}
          </Button>
        </div>
      </div>

      {/* 文件列表 + 内容 */}
      <div className="grid h-[calc(100vh-330px)] min-h-[420px] grid-cols-1 gap-4 lg:grid-cols-[280px_minmax(0,1fr)]">
        {/* 文件列表 */}
        <div className="flex min-h-0 flex-col overflow-hidden rounded-lg border border-border">
          <div className="border-b border-border bg-muted/30 px-3 py-2 text-xs font-medium text-muted-foreground">
            {t('logCenter.tabs.' + kind)}
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto p-2">
            {loadingList && files.length === 0 ? (
              <div className="flex h-full items-center justify-center text-muted-foreground">
                <Loader2 className="mr-2 size-4 animate-spin" />
                {t('logCenter.viewer.loading')}
              </div>
            ) : files.length === 0 ? (
              <div className="flex h-full flex-col items-center justify-center gap-1 px-3 text-center text-sm text-muted-foreground">
                <FileText className="size-8 opacity-40" />
                <span>{t('logCenter.viewer.empty')}</span>
                <span className="text-xs">{t('logCenter.viewer.emptyHint')}</span>
              </div>
            ) : (
              <div className="space-y-1">
                {files.map((file) => {
                  const isSelected = file.path === selectedPath
                  return (
                    <Button
                      key={file.path}
                      type="button"
                      variant="ghost"
                      onClick={() => handleSelect(file.path)}
                      className={cn(
                        'h-auto w-full flex-col items-start justify-start gap-0 whitespace-normal rounded-md px-2.5 py-2 text-left font-normal transition-colors',
                        isSelected
                          ? 'bg-primary/10 text-primary hover:bg-primary/15 hover:text-primary'
                          : 'hover:bg-muted/60'
                      )}
                    >
                      <div className="flex items-center gap-1.5">
                        <span className="truncate text-xs font-medium" title={file.name}>
                          {file.name}
                        </span>
                        {file.is_current && (
                          <span className="shrink-0 rounded bg-success/15 px-1.5 py-0.5 text-[10px] font-medium text-success">
                            {t('logCenter.viewer.current')}
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 flex w-full items-center justify-between text-[11px] text-muted-foreground">
                        <span>{file.modified_time}</span>
                        <span>{file.size_formatted}</span>
                      </div>
                    </Button>
                  )
                })}
              </div>
            )}
          </div>
        </div>

        {/* 日志内容 */}
        <div className="flex min-h-0 flex-col overflow-hidden rounded-lg border border-border bg-[hsl(var(--bg-base))]">
          <div className="flex items-center justify-between gap-2 border-b border-border bg-muted/30 px-3 py-2 text-xs text-muted-foreground">
            <span className="truncate font-mono" title={contentMeta?.name || ''}>
              {contentMeta?.name ||
                (files.length === 0 ? t('logCenter.viewer.empty') : t('logCenter.viewer.selectFile'))}
            </span>
            {contentMeta?.size_formatted && (
              <span className="shrink-0">{contentMeta.size_formatted}</span>
            )}
          </div>
          {contentMeta?.truncated && (
            <div className="flex items-center gap-2 border-b border-warning/30 bg-warning/10 px-3 py-1.5 text-xs text-warning">
              <AlertTriangle className="size-3.5 shrink-0" />
              {t('logCenter.viewer.truncated', { size: '512 KB' })}
            </div>
          )}
          <div className="min-h-0 flex-1 overflow-auto p-4">
            {loadingContent ? (
              <div className="flex h-full items-center justify-center text-muted-foreground">
                <Loader2 className="mr-2 size-4 animate-spin" />
                {t('logCenter.viewer.loading')}
              </div>
            ) : content ? (
              <pre className="whitespace-pre-wrap break-all font-mono text-xs leading-relaxed text-foreground">
                {content}
              </pre>
            ) : (
              <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
                {files.length === 0 ? t('logCenter.viewer.empty') : t('logCenter.viewer.selectFile')}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
