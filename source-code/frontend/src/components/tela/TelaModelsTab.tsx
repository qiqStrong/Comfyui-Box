/**
 * Tela 模型目录分区：多 models 目录管理 + 合并视图刷新。
 */

import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  FileCode2,
  FolderOpen,
  FolderPlus,
  GitMerge,
  HardDrive,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  Trash2,
} from 'lucide-react'
import { Button, CardContent, Input, Switch } from '@/components/ui'
import { Badge } from '@/components/ui/Badge'
import { TelaCard, TelaCardHeader } from './TelaUi'
import { telaApi } from '@/api/tela'
import type { TelaDiscoverCandidate, TelaModelRootsResponse } from '@/types/tela'
import { toast } from '@/utils/toast'

interface ModelsTabProps {
  rootsData: TelaModelRootsResponse | null
  loading: boolean
  refreshingView: boolean
  onRefresh: () => void
  onAddRoot: (path: string, writable?: boolean) => Promise<void>
  onUpdateRoot: (rootId: string, updates: Record<string, unknown>) => Promise<void>
  onRemoveRoot: (rootId: string) => Promise<void>
  onReorder: (rootIds: string[]) => Promise<void>
  onRefreshView: () => Promise<void>
  onOpenFolder: (path: string) => void
}

export function TelaModelsTab({
  rootsData,
  loading,
  refreshingView,
  onRefresh,
  onAddRoot,
  onUpdateRoot,
  onRemoveRoot,
  onReorder,
  onRefreshView,
  onOpenFolder,
}: ModelsTabProps) {
  const { t } = useTranslation()
  const roots = rootsData?.roots || []
  const view = rootsData?.view
  const summary = view?.summary || {}
  const yamlSources = rootsData?.yaml_sources || view?.yaml_sources || []
  const yamlDirCount = yamlSources.reduce((total, source) => total + (source.dirs || 0), 0)
  const [discovering, setDiscovering] = useState(false)
  const [candidates, setCandidates] = useState<TelaDiscoverCandidate[]>([])

  useEffect(() => {
    setCandidates([])
  }, [roots.length])

  const handleAddByDialog = async () => {
    const path = await telaApi.selectDirectory()
    if (path) await onAddRoot(path)
  }

  const handleDiscover = async () => {
    setDiscovering(true)
    try {
      const result = await telaApi.discoverModelRoots()
      if (!result.success) {
        toast.error(t('telaConfig.models.discoverFailed'))
        return
      }
      setCandidates(result.candidates || [])
      if (!result.candidates?.length) toast.info(t('telaConfig.models.noCandidates'))
    } finally {
      setDiscovering(false)
    }
  }

  const moveRoot = async (index: number, offset: number) => {
    const target = index + offset
    if (target < 0 || target >= roots.length) return
    const ids = roots.map((root) => root.id)
    const [moved] = ids.splice(index, 1)
    ids.splice(target, 0, moved)
    await onReorder(ids)
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start gap-2 rounded-lg border-l-2 border-l-brand/50 bg-brand/5 px-3 py-2 text-xs leading-5 text-muted-foreground">
        <HardDrive className="mt-0.5 size-4 shrink-0 text-brand" />
        <span>{t('telaConfig.models.intro')}</span>
      </div>

      {yamlSources.length > 0 && (
        <div className="space-y-1.5 rounded-lg border border-border/60 bg-muted/30 px-3 py-2 text-xs text-muted-foreground">
          <div className="flex items-center gap-2 font-medium text-foreground">
            <FileCode2 className="size-4 shrink-0 text-brand" />
            <span>{t('telaConfig.models.yamlIntro', { files: yamlSources.length, dirs: yamlDirCount })}</span>
          </div>
          {yamlSources.map((source) => (
            <div key={source.yaml} className="flex flex-wrap items-center gap-2 pl-6 font-mono text-[11px]">
              <span className="truncate" title={source.yaml}>{source.yaml}</span>
              <Badge variant="secondary" className="font-normal">
                {t('telaConfig.models.dirCount', { count: source.dirs })}
              </Badge>
            </div>
          ))}
        </div>
      )}

      <TelaCard tone="neutral">
        <TelaCardHeader
          icon={<FolderOpen className="size-4" />}
          title={t('telaConfig.models.rootsTitle')}
          trailing={
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" size="sm" onClick={handleDiscover} disabled={discovering}>
                {discovering ? <Loader2 className="size-4 animate-spin" /> : <Search className="size-4" />}
                {t('telaConfig.models.discover')}
              </Button>
              <Button size="sm" onClick={handleAddByDialog}>
                <FolderPlus className="size-4" />{t('telaConfig.models.addRoot')}
              </Button>
            </div>
          }
        />
        <CardContent className="space-y-3">
          {candidates.length > 0 && (
            <div className="space-y-2 rounded-md border border-primary/30 bg-primary/5 p-3">
              <div className="text-xs font-medium">{t('telaConfig.models.candidatesTitle')}</div>
              {candidates.map((candidate) => (
                <div key={candidate.path} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border/60 bg-background p-2">
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-medium">{candidate.label}</div>
                    <div className="truncate font-mono text-xs text-muted-foreground" title={candidate.path}>{candidate.path}</div>
                  </div>
                  <Badge variant="secondary">{t('telaConfig.models.fileCount', { count: candidate.total_files })}</Badge>
                  {candidate.source === 'yaml' && (
                    <Badge variant="outline" className="font-normal">{t('telaConfig.models.yamlCandidate')}</Badge>
                  )}
                  {candidate.already_added ? (
                    <Badge variant="secondary">{t('telaConfig.models.added')}</Badge>
                  ) : (
                    <Button size="sm" variant="outline" onClick={() => onAddRoot(candidate.path)}>
                      <Plus className="size-4" />{t('telaConfig.models.add')}
                    </Button>
                  )}
                </div>
              ))}
            </div>
          )}

          {loading && roots.length === 0 && (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="size-4 animate-spin" />{t('common.loading')}
            </div>
          )}
          {!loading && roots.length === 0 && (
            <div className="rounded-md border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
              {t('telaConfig.models.empty')}
            </div>
          )}

          {roots.map((root, index) => (
            <div key={root.id} className="space-y-2 rounded-md border border-border/60 p-3">
              <div className="flex flex-wrap items-center gap-2">
                <Switch
                  checked={root.enabled}
                  onCheckedChange={(checked) => onUpdateRoot(root.id, { enabled: checked })}
                />
                <Input
                  key={`${root.id}-${root.label}`}
                  defaultValue={root.label}
                  onBlur={(event) => {
                    const label = event.target.value.trim()
                    if (label && label !== root.label) onUpdateRoot(root.id, { label })
                  }}
                  className="h-8 w-44 text-sm"
                  title={t('telaConfig.models.labelHint')}
                />
                {root.is_primary && <Badge variant="default">{t('telaConfig.models.primary')}</Badge>}
                {!root.is_primary && root.writable && <Badge variant="secondary">{t('telaConfig.models.writable')}</Badge>}
                {!root.writable && <Badge variant="outline">{t('telaConfig.models.readonly')}</Badge>}
                {root.yaml_mapped && (
                  <Badge variant="secondary" className="font-normal">{t('telaConfig.models.yamlBadge')}</Badge>
                )}
                {!root.exists && (
                  <Badge variant="destructive" className="gap-1">
                    <AlertTriangle className="size-3" />{t('telaConfig.models.missing')}
                  </Badge>
                )}
                <span className="ml-auto text-xs text-muted-foreground">#{root.order}</span>
                <Button variant="ghost" size="icon" onClick={() => moveRoot(index, -1)} disabled={index === 0} title={t('telaConfig.models.moveUp')}>
                  <ArrowUp className="size-4" />
                </Button>
                <Button variant="ghost" size="icon" onClick={() => moveRoot(index, 1)} disabled={index === roots.length - 1} title={t('telaConfig.models.moveDown')}>
                  <ArrowDown className="size-4" />
                </Button>
                <Button variant="ghost" size="icon" onClick={() => onRemoveRoot(root.id)} title={t('common.delete')}>
                  <Trash2 className="size-4 text-destructive" />
                </Button>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="min-w-0 flex-1 truncate font-mono text-xs text-muted-foreground" title={root.path}>{root.path}</span>
                <Button variant="link" size="sm" onClick={() => onOpenFolder(root.path)}>
                  <FolderOpen className="size-4" />{t('telaConfig.models.openFolder')}
                </Button>
                {!root.writable && root.exists && (
                  <Button variant="outline" size="sm" onClick={() => onUpdateRoot(root.id, { writable: true })}>
                    {t('telaConfig.models.setPrimary')}
                  </Button>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {Object.keys(root.categories).length > 0 ? (
                  Object.entries(root.categories).map(([category, info]) => (
                    <Badge key={category} variant="secondary" className="font-normal">
                      {category} · {info.count}
                    </Badge>
                  ))
                ) : (
                  <span className="text-xs text-muted-foreground">{t('telaConfig.models.noModelsFound')}</span>
                )}
              </div>
            </div>
          ))}
        </CardContent>
      </TelaCard>

      <TelaCard tone="neutral">
        <TelaCardHeader
          icon={<GitMerge className="size-4" />}
          title={t('telaConfig.models.viewTitle')}
          trailing={
            <div className="flex gap-2">
              <Button variant="ghost" size="sm" onClick={onRefresh}>
                <RefreshCw className="size-4" />{t('common.refresh')}
              </Button>
              <Button variant="outline" size="sm" onClick={onRefreshView} disabled={refreshingView || roots.length === 0}>
                {refreshingView ? <Loader2 className="size-4 animate-spin" /> : <GitMerge className="size-4" />}
                {t('telaConfig.models.refreshView')}
              </Button>
            </div>
          }
        />
        <CardContent className="space-y-3">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            {view?.built && !view.stale ? (
              <Badge variant="secondary" className="gap-1"><CheckCircle2 className="size-3.5 text-muted-foreground" />{t('telaConfig.models.viewBuilt')}</Badge>
            ) : view?.built && view.stale ? (
              <Badge variant="warning" className="gap-1"><AlertTriangle className="size-3.5" />{t('telaConfig.models.viewStale')}</Badge>
            ) : (
              <Badge variant="secondary">{t('telaConfig.models.viewNotBuilt')}</Badge>
            )}
            {view?.view_dir && (
              <>
                <span className="min-w-0 flex-1 truncate font-mono text-muted-foreground" title={view.view_dir}>{view.view_dir}</span>
                <Button variant="link" size="sm" onClick={() => onOpenFolder(view.view_dir)}>
                  <FolderOpen className="size-4" />{t('telaConfig.models.openFolder')}
                </Button>
              </>
            )}
          </div>
          <p className="text-xs text-muted-foreground">{t('telaConfig.models.viewHint')}</p>

          {view?.built && (
            <div className="grid grid-cols-2 gap-3 text-xs md:grid-cols-4">
              <div className="rounded-md border border-border/60 p-2">
                <div className="text-muted-foreground">{t('telaConfig.models.builtAt')}</div>
                <div className="mt-1 font-medium">{summary.built_at || '—'}</div>
              </div>
              <div className="rounded-md border border-border/60 p-2">
                <div className="text-muted-foreground">{t('telaConfig.models.linkedFiles')}</div>
                <div className="mt-1 font-medium">{summary.linked_files ?? 0}</div>
              </div>
              <div className="rounded-md border border-border/60 p-2">
                <div className="text-muted-foreground">{t('telaConfig.models.linkedDirs')}</div>
                <div className="mt-1 font-medium">{summary.linked_dirs ?? 0}</div>
              </div>
              <div className="rounded-md border border-border/60 p-2">
                <div className="text-muted-foreground">{t('telaConfig.models.conflicts')}</div>
                <div className="mt-1 font-medium">{summary.conflicts?.length ?? 0}</div>
              </div>
            </div>
          )}

          {(summary.conflicts?.length ?? 0) > 0 && (
            <div className="rounded-md border border-border/60 p-3 text-xs">
              <div className="mb-1 font-medium">{t('telaConfig.models.conflictsTitle')}</div>
              <div className="space-y-1 text-muted-foreground">
                {(summary.conflicts || []).slice(0, 8).map((conflict, index) => (
                  <div key={`${conflict.category}-${conflict.name}-${index}`} className="font-mono">
                    {`${conflict.category}/${conflict.name}: ${conflict.kept} ✓ / ${conflict.skipped} ✗`}
                  </div>
                ))}
              </div>
            </div>
          )}

          {(summary.failed?.length ?? 0) > 0 && (
            <div className="rounded-md border border-destructive/40 bg-destructive/5 p-3 text-xs text-destructive">
              <div className="mb-1 font-medium">{t('telaConfig.models.failedTitle')}</div>
              {(summary.failed || []).map((item, index) => (
                <div key={`${item.category}-${item.name}-${index}`} className="font-mono">
                  {`${item.category}/${item.name}: ${item.error}`}
                </div>
              ))}
            </div>
          )}

          {rootsData?.model_env_dir && (
            <div className="rounded-md border border-border/60 bg-muted/40 p-3 text-xs">
              <div className="text-muted-foreground">{t('telaConfig.models.effectiveEnv')}</div>
              <div className="mt-1 break-all font-mono">{`TELA_MODELS=${rootsData.model_env_dir}`}</div>
            </div>
          )}
        </CardContent>
      </TelaCard>
    </div>
  )
}
