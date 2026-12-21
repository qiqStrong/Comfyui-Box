/**
 * 工作流详情面板
 *
 * 常驻在列表右侧，替代原先的"分析"弹窗：预览、信息编辑、统计、节点图、插件清单
 * 都在同一列里纵向排开，宽度由外层 ResizableSidebar 决定（节点图需要看细节时拉宽即可）。
 * store 列表项不再携带全量 rawData；面板按需懒加载详情接口补齐原始数据后才渲染统计与节点图。
 */

import { useCallback, useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Download, Network, Star, Trash2, Loader2 } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/Button'
import { PreviewCarousel } from './PreviewCarousel'
import { WorkflowGraph } from './WorkflowGraph'
import { WorkflowStats } from './WorkflowStats'
import { WorkflowInfoEditor } from './WorkflowInfoEditor'
import { DependencyPanel } from './DependencyPanel'
import {
  getWorkflowStats,
  getWorkflowBasicStats,
  ensureNodeMapsForAnalysis,
  isLocalMapReady,
  isLocalMapStale
} from '@/utils/workflowParser'
import { workflowApi } from '@/api/workflow'
import type {
  PluginDependency,
  PluginInstallStatus,
  Workflow,
  WorkflowInfoUpdate,
  WorkflowJsonData
} from '@/types/workflow'

interface WorkflowDetailPanelProps {
  workflow: Workflow | null
  onExport: (workflow: Workflow) => void
  onDelete: (workflow: Workflow) => void
  onToggleFavorite: (workflow: Workflow) => void
  onSaveInfo: (workflowId: string, info: WorkflowInfoUpdate) => void
  onPreviewChange?: () => void
  className?: string
}

const FULL_DATE_OPTIONS: Intl.DateTimeFormatOptions = {
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit'
}

export function WorkflowDetailPanel({
  workflow,
  onExport,
  onDelete,
  onToggleFavorite,
  onSaveInfo,
  onPreviewChange,
  className
}: WorkflowDetailPanelProps) {
  const { t } = useTranslation()
  const [selectedPluginId, setSelectedPluginId] = useState<string | null>(null)
  const [pluginStatusMap, setPluginStatusMap] = useState<Record<string, PluginInstallStatus>>({})
  const [statusNonce, setStatusNonce] = useState(0)
  // 节点映射只在用户主动点击"分析"时按需加载（若此前已加载过则直接复用内存态）
  const [isMapLoaded, setIsMapLoaded] = useState(() => isLocalMapReady())
  const [isAnalyzing, setIsAnalyzing] = useState(false)
  const [analyzeError, setAnalyzeError] = useState('')
  const [mapStale, setMapStale] = useState(false)
  // 列表接口不再返回全量 rawData，详情面板按需懒加载（仅在 store 里没有时才请求）。
  // lazyRawData 记录了它所属的工作流 id，切换工作流后旧数据绝不会被误用。
  const [lazyRawData, setLazyRawData] = useState<{ id: string; data: WorkflowJsonData } | null>(null)
  const [isRawDataLoading, setIsRawDataLoading] = useState(false)

  // 切换工作流时清掉上一条的分析错误提示
  useEffect(() => {
    setAnalyzeError('')
  }, [workflow?.id])

  const handleAnalyze = useCallback(async () => {
    setIsAnalyzing(true)
    setAnalyzeError('')
    try {
      const result = await ensureNodeMapsForAnalysis()
      if (result.ok) {
        setIsMapLoaded(true)
        setMapStale(Boolean(result.stale))
      } else {
        setAnalyzeError(result.error || t('workflow.detail.analyzeFailed'))
      }
    } finally {
      setIsAnalyzing(false)
    }
  }, [t])

  useEffect(() => {
    setSelectedPluginId(null)
  }, [workflow?.id])

  // 懒加载 rawData：store 里已有（如测试替身、导入后的新工作流）则直接用，否则按需请求详情接口。
  useEffect(() => {
    if (!workflow || workflow.rawData) return
    if (typeof workflowApi.getWorkflow !== 'function') return
    let cancelled = false
    setIsRawDataLoading(true)
    workflowApi.getWorkflow(workflow.id)
      .then((w) => {
        if (!cancelled && w?.rawData) setLazyRawData({ id: workflow.id, data: w.rawData })
      })
      .catch(() => undefined)
      .finally(() => {
        if (!cancelled) setIsRawDataLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [workflow?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const effectiveRawData = workflow?.rawData ?? (lazyRawData && lazyRawData.id === workflow?.id ? lazyRawData.data : null)

  const stats = useMemo(() => {
    if (!effectiveRawData || !isMapLoaded) return null
    return getWorkflowStats(effectiveRawData)
  }, [effectiveRawData, isMapLoaded])

  // 不依赖映射表的轻量统计：进入详情即可展示节点数/连线数
  const basicStats = useMemo(() => {
    if (!effectiveRawData) return null
    return getWorkflowBasicStats(effectiveRawData)
  }, [effectiveRawData])

  useEffect(() => {
    if (isMapLoaded) setMapStale(isLocalMapStale())
  }, [isMapLoaded])

  const refreshPluginStatus = useCallback(() => setStatusNonce((n) => n + 1), [])

  useEffect(() => {
    if (!stats || stats.plugins.length === 0) {
      setPluginStatusMap({})
      return
    }
    let cancelled = false
    workflowApi
      .checkPluginsStatus(stats.plugins.map((p) => ({ githubUrl: p.githubUrl, name: p.name })))
      .then((result) => {
        if (!cancelled) setPluginStatusMap(result)
      })
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [stats, statusNonce])

  const plugins: PluginDependency[] = useMemo(() => {
    if (!stats) return []
    return stats.plugins.map((p) => ({
      githubUrl: p.githubUrl,
      name: p.name,
      color: p.color,
      nodeCount: p.count,
      nodes: p.nodes,
      installStatus: pluginStatusMap[p.name] || 'missing'
    }))
  }, [stats, pluginStatusMap])

  if (!workflow) {
    return (
      <div className={cn('flex h-full items-center justify-center p-6 text-center', className)}>
        <p className="text-sm text-muted-foreground">{t('workflow.detail.selectHint')}</p>
      </div>
    )
  }

  return (
    <div className={cn('flex h-full min-h-0 flex-col bg-surface', className)}>
      <div className="flex shrink-0 items-center gap-2 border-b border-border-subtle px-3 py-2">
        <span className="min-w-0 flex-1 truncate text-sm font-medium text-foreground" title={workflow.name}>
          {workflow.name}
        </span>
        <Button
          variant="ghost"
          size="icon"
          onClick={() => onToggleFavorite(workflow)}
          className={cn(
            'size-7 shrink-0 text-muted-foreground hover:bg-surface-hover hover:text-foreground',
            workflow.isFavorite && 'text-warning'
          )}
          title={t('workflow.card.favorite')}
        >
          <Star className={cn('size-4', workflow.isFavorite && 'fill-current')} />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          onClick={() => onExport(workflow)}
          className="size-7 shrink-0 text-muted-foreground hover:bg-surface-hover hover:text-primary"
          title={t('workflow.card.export')}
        >
          <Download className="size-4" />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          onClick={() => onDelete(workflow)}
          className="size-7 shrink-0 text-muted-foreground hover:bg-danger/10 hover:text-danger"
          title={t('common.delete')}
        >
          <Trash2 className="size-4" />
        </Button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="px-3 pt-3">
          <PreviewCarousel
            preview={workflow.preview}
            previews={workflow.previews}
            height={160}
            workflowId={workflow.id}
            onPreviewChange={onPreviewChange}
          />
        </div>

        <div className="border-b border-border-subtle p-3">
          <WorkflowInfoEditor
            name={workflow.name}
            description={workflow.description || ''}
            tags={workflow.tags || []}
            onSave={(info) => onSaveInfo(workflow.id, info)}
          />
        </div>

        <div className="border-b border-border-subtle p-3 text-xs text-muted-foreground">
          <div className="flex items-center justify-between">
            <span>{t('workflow.createTime')}</span>
            <span className="font-mono text-foreground">
              {new Date(workflow.createdAt).toLocaleString('zh-CN', FULL_DATE_OPTIONS)}
            </span>
          </div>
          <div className="mt-1 flex items-center justify-between">
            <span>{t('workflow.updateTime')}</span>
            <span className="font-mono text-foreground">
              {new Date(workflow.updatedAt).toLocaleString('zh-CN', FULL_DATE_OPTIONS)}
            </span>
          </div>
        </div>

        {effectiveRawData ? (
          <>
            {stats ? (
              <div className="border-b border-border-subtle p-3">
                <WorkflowStats
                  totalNodes={stats.totalNodes}
                  totalLinks={stats.totalLinks}
                  nodeTypesCount={stats.nodeTypes.length}
                  pluginsCount={stats.plugins.length}
                  virtualNodes={stats.virtualNodes}
                />
              </div>
            ) : basicStats && (
              <div className="border-b border-border-subtle p-3 text-xs text-muted-foreground">
                <div className="flex items-center justify-between">
                  <span>{t('workflow.stats.nodes')}</span>
                  <span className="font-mono text-foreground">{basicStats.totalNodes}</span>
                </div>
                <div className="mt-1 flex items-center justify-between">
                  <span>{t('workflow.stats.links')}</span>
                  <span className="font-mono text-foreground">{basicStats.totalLinks}</span>
                </div>
                {basicStats.virtualNodes > 0 && (
                  <p className="mt-1.5 text-[10px] leading-tight">
                    {t('workflow.stats.virtualHint', { count: basicStats.virtualNodes })}
                  </p>
                )}
              </div>
            )}

            {stats ? (
              <>
                <div className="border-b border-border-subtle p-3">
                  <div className="mb-2 flex items-center justify-between gap-1.5 text-[12px] font-bold text-foreground">
                    <span className="flex items-center gap-1.5">
                      <Network className="size-3.5 text-muted-foreground" />
                      {t('workflow.detail.graph')}
                    </span>
                    {mapStale && (
                      <button
                        type="button"
                        onClick={handleAnalyze}
                        disabled={isAnalyzing}
                        className="text-[11px] font-normal text-primary hover:underline disabled:opacity-50"
                      >
                        {t('workflow.detail.rescan')}
                      </button>
                    )}
                  </div>
                  <div className="h-[220px]">
                    {stats.isApiFormat ? (
                      <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-border-subtle px-4 text-center text-xs leading-relaxed text-muted-foreground">
                        {t('workflow.detail.apiFormatHint')}
                      </div>
                    ) : (
                      <WorkflowGraph
                        data={effectiveRawData}
                        selectedPluginId={selectedPluginId}
                        className="size-full"
                      />
                    )}
                  </div>
                </div>

                <DependencyPanel
                  plugins={plugins}
                  selectedPluginId={selectedPluginId}
                  onPluginClick={(name) => setSelectedPluginId((prev) => (prev === name ? null : name))}
                  onRefresh={refreshPluginStatus}
                  className="min-h-[220px]"
                />
              </>
            ) : (
              <div className="border-b border-border-subtle p-4" data-testid="workflow-analysis-gate">
                <div className="mb-1.5 flex items-center gap-1.5 text-[12px] font-bold text-foreground">
                  <Network className="size-3.5 text-muted-foreground" />
                  {t('workflow.detail.graph')}
                </div>
                <p className="mb-3 text-xs leading-relaxed text-muted-foreground">
                  {t('workflow.detail.analyzeHint')}
                </p>
                {analyzeError && (
                  <p className="mb-2 text-xs text-danger">{analyzeError}</p>
                )}
                <Button
                  size="sm"
                  onClick={handleAnalyze}
                  disabled={isAnalyzing}
                  className="gap-1.5"
                >
                  {isAnalyzing ? (
                    <Loader2 className="size-3.5 animate-spin" />
                  ) : (
                    <Network className="size-3.5" />
                  )}
                  {isAnalyzing ? t('workflow.detail.analyzing') : t('workflow.detail.analyzeNodes')}
                </Button>
              </div>
            )}
          </>
        ) : isRawDataLoading ? (
          <div className="flex items-center justify-center gap-2 p-6 text-sm text-muted-foreground">
            <Loader2 className="size-4 animate-spin" />
            {t('workflow.detail.loadingRawData')}
          </div>
        ) : (
          <div className="p-3 text-sm text-muted-foreground">{t('workflow.detail.noRawData')}</div>
        )}
      </div>
    </div>
  )
}
