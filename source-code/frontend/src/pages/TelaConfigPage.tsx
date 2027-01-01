/**
 * Tela 引擎配置页。
 *
 * 只负责 tela 引擎的安装/更新、运行参数、服务参数与模型目录配置；
 * 生成工作台（文生图/视频/上采样）将在后续版本接入。
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import {
  Download,
  ExternalLink,
  FolderOutput,
  Gauge,
  Loader2,
  RefreshCw,
  RotateCcw,
  Save,
  Server,
  Zap,
} from 'lucide-react'
import { Button, Card, CardContent } from '@/components/ui'
import { telaApi } from '@/api/tela'
import type {
  TelaConfig,
  TelaDoctorResult,
  TelaEnginePreset,
  TelaEnginePresetsResponse,
  TelaInstallStatus,
  TelaLaunchPreview,
  TelaModelRootsResponse,
  TelaOverview,
  TelaReleaseInfo,
} from '@/types/tela'
import { toast } from '@/utils/toast'
import { isNewerTelaVersion } from '@/utils/telaFormat'
import { TELA_ENGINE_PRESET_KEYS } from '@/types/tela'
import { TelaOverviewTab } from '@/components/tela/TelaOverviewTab'
import { TelaEngineTab } from '@/components/tela/TelaEngineTab'
import { TelaServeTab } from '@/components/tela/TelaServeTab'
import { TelaOutputTab } from '@/components/tela/TelaOutputTab'
import { TelaModelsTab } from '@/components/tela/TelaModelsTab'

type TelaTab = 'overview' | 'engine' | 'serve' | 'output'
const ACTIVE_INSTALL_STATES = ['downloading', 'verifying', 'extracting', 'installing']
const OFFICIAL_URL = 'https://github.com/sfumato-ai/tela'
const DOCS_URL = 'https://github.com/sfumato-ai/tela/blob/main/docs/cli.md'

const IDLE_INSTALL_STATUS: TelaInstallStatus = {
  state: 'idle', phase: '', version: '', asset_name: '', install_dir: '',
  downloaded: 0, total: 0, percentage: 0, speed_bps: 0, eta_seconds: null,
  message: '', error: '', started_at: '', finished_at: '',
}

export default function TelaConfigPage() {
  const { t } = useTranslation()
  const [activeTab, setActiveTab] = useState<TelaTab>('overview')
  const [overview, setOverview] = useState<TelaOverview | null>(null)
  const [config, setConfig] = useState<TelaConfig | null>(null)
  const [rootsData, setRootsData] = useState<TelaModelRootsResponse | null>(null)
  const [installStatus, setInstallStatus] = useState<TelaInstallStatus>(IDLE_INSTALL_STATUS)
  const [releaseInfo, setReleaseInfo] = useState<TelaReleaseInfo | null>(null)
  const [doctor, setDoctor] = useState<TelaDoctorResult | null>(null)
  const [preview, setPreview] = useState<TelaLaunchPreview | null>(null)
  const [presets, setPresets] = useState<TelaEnginePresetsResponse | null>(null)
  const [lastTier, setLastTier] = useState(-1)
  const [manualTouched, setManualTouched] = useState(false)
  const [apiKeyInput, setApiKeyInput] = useState('')
  const [clearApiKey, setClearApiKey] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [checking, setChecking] = useState(false)
  const [runningDoctor, setRunningDoctor] = useState(false)
  const [refreshingView, setRefreshingView] = useState(false)
  const pollTimer = useRef<number | null>(null)

  const refreshModels = useCallback(async () => {
    const result = await telaApi.getModelRoots()
    if (result.success) setRootsData(result)
  }, [])

  const refreshPreview = useCallback(async () => {
    const result = await telaApi.getLaunchPreview()
    if (result.success) setPreview(result)
  }, [])

  const refreshPresets = useCallback(async () => {
    const result = await telaApi.getEnginePresets()
    if (result.success) setPresets(result)
  }, [])

  const stopPolling = useCallback(() => {
    if (pollTimer.current !== null) {
      window.clearInterval(pollTimer.current)
      pollTimer.current = null
    }
  }, [])

  const loadAll = useCallback(async () => {
    setLoading(true)
    setManualTouched(false)
    try {
      const [overviewRes, rootsRes, statusRes, previewRes, presetsRes] = await Promise.all([
        telaApi.getOverview(),
        telaApi.getModelRoots(),
        telaApi.getInstallStatus(),
        telaApi.getLaunchPreview(),
        telaApi.getEnginePresets(),
      ])
      if (overviewRes?.success) {
        setOverview(overviewRes)
        setConfig(overviewRes.config)
        if (overviewRes.update && overviewRes.update.success) {
          const cached = overviewRes.update as TelaReleaseInfo
          const current = overviewRes.version || ''
          setReleaseInfo({
            ...cached,
            current_version: current,
            has_update: isNewerTelaVersion(cached.latest_version || '', current),
          })
        }
      }
      if (rootsRes?.success) setRootsData(rootsRes)
      setInstallStatus(statusRes || IDLE_INSTALL_STATUS)
      if (previewRes?.success) setPreview(previewRes)
      if (presetsRes?.success) setPresets(presetsRes)
    } catch (error) {
      console.error('[TelaConfigPage] 加载失败:', error)
      toast.error(t('telaConfig.loadFailed'))
    } finally {
      setLoading(false)
    }
  }, [t])

  const pollInstall = useCallback(() => {
    stopPolling()
    pollTimer.current = window.setInterval(async () => {
      const status = await telaApi.getInstallStatus()
      setInstallStatus(status)
      if (!ACTIVE_INSTALL_STATES.includes(status.state)) {
        stopPolling()
        if (status.state === 'done') {
          toast.success(t('telaConfig.installDoneToast'))
          await loadAll()
        } else if (status.state === 'error') {
          toast.error(status.error || t('telaConfig.overview.installFailed'))
        }
      }
    }, 800)
  }, [loadAll, stopPolling, t])

  useEffect(() => {
    loadAll()
    return stopPolling
  }, [loadAll, stopPolling])

  useEffect(() => {
    if (ACTIVE_INSTALL_STATES.includes(installStatus.state) && pollTimer.current === null) {
      pollInstall()
    }
  }, [installStatus.state, pollInstall])

  useEffect(() => {
    if (!config?.install.auto_check_update || !overview?.success) return
    let cancelled = false
    telaApi.checkUpdate(false).then((result) => {
      if (!cancelled && result.success) setReleaseInfo(result)
    }).catch(() => undefined)
    return () => { cancelled = true }
  }, [overview?.success, config?.install.auto_check_update])

  const updateSection = (section: 'install' | 'engine' | 'serve' | 'output', key: string, value: unknown) => {
    if (section === 'engine' && (TELA_ENGINE_PRESET_KEYS as readonly string[]).includes(key)) {
      setManualTouched(true)
    }
    setConfig((previous) => {
      if (!previous) return previous
      return {
        ...previous,
        [section]: { ...(previous[section] as unknown as Record<string, unknown>), [key]: value },
      } as TelaConfig
    })
  }

  const handleSave = async () => {
    if (!config) return
    setSaving(true)
    try {
      const updates = {
        install: { ...config.install },
        engine: { ...config.engine },
        serve: {
          ...config.serve,
          api_key: apiKeyInput.trim() || undefined,
          clear_api_key: clearApiKey || undefined,
        },
        output: { ...config.output },
      }
      const result = await telaApi.updateConfig(updates)
      if (result.success && result.config) {
        setConfig(result.config)
        setOverview((previous) => (previous ? { ...previous, config: result.config! } : previous))
        setApiKeyInput('')
        setClearApiKey(false)
        toast.success(t('telaConfig.saved'))
        await refreshPreview()
      } else {
        toast.error(result.message || t('telaConfig.saveFailed'))
      }
    } catch (error) {
      console.error('[TelaConfigPage] 保存失败:', error)
      toast.error(t('telaConfig.saveFailed'))
    } finally {
      setSaving(false)
    }
  }

  const handleReset = async () => {
    if (!window.confirm(t('telaConfig.resetConfirm'))) return
    const result = await telaApi.resetConfig()
    if (result.success && result.config) {
      setManualTouched(false)
      setConfig(result.config)
      setApiKeyInput('')
      setClearApiKey(false)
      toast.success(t('telaConfig.resetDone'))
      await loadAll()
    } else {
      toast.error(result.message || t('telaConfig.saveFailed'))
    }
  }

  const handleCheckUpdate = async () => {
    setChecking(true)
    try {
      const result = await telaApi.checkUpdate(true)
      setReleaseInfo(result)
      if (result.success) {
        toast.success(t('telaConfig.overview.checkSuccess', { version: result.latest_version }))
      } else {
        toast.error(result.error || t('telaConfig.overview.checkFailed'))
      }
    } finally {
      setChecking(false)
    }
  }

  const handleStartInstall = async () => {
    if (!releaseInfo?.download_url || !releaseInfo.asset_name) return
    const result = await telaApi.startInstall(
      releaseInfo.latest_version || '',
      releaseInfo.download_url,
      releaseInfo.asset_name,
      releaseInfo.sha256 || ''
    )
    if (!result.success) {
      toast.error(result.error || t('telaConfig.overview.installStartFailed'))
      return
    }
    const status = await telaApi.getInstallStatus()
    setInstallStatus(status)
    pollInstall()
  }

  const handleCancelInstall = async () => {
    await telaApi.cancelInstall()
  }

  const handleRunDoctor = async () => {
    setRunningDoctor(true)
    try {
      const result = await telaApi.runDoctor()
      setDoctor(result)
      if (!result.success && result.error) toast.error(result.error)
    } finally {
      setRunningDoctor(false)
    }
  }

  const handleOpenFolder = async (path: string) => {
    if (path) await telaApi.openFolder(path)
  }

  const handleBrowseInstallDir = async () => {
    const path = await telaApi.selectDirectory()
    if (path) updateSection('install', 'install_dir', path)
  }

  const handleBrowseTelaExe = async () => {
    const path = await telaApi.selectFile(['tela.exe (tela.exe)', '可执行文件 (*.exe)', '所有文件 (*.*)'])
    if (path) updateSection('install', 'tela_exe', path)
  }

  const handleBrowseServeDir = async () => {
    const path = await telaApi.selectDirectory()
    if (path) updateSection('serve', 'work_dir', path)
  }

  const handleBrowseOutputDir = async (key: 'output_dir' | 'cache_dir' | 'spill_dir') => {
    const path = await telaApi.selectDirectory()
    if (path) updateSection('output', key, path)
  }

  const handleBrowseEngineFile = async (key: 'ffmpeg_path' | 'ffprobe_path') => {
    const path = await telaApi.selectFile(['可执行文件 (*.exe)', '所有文件 (*.*)'])
    if (path) updateSection('engine', key, path)
  }

  const handleCopyPreview = async () => {
    if (!preview) return
    const envText = Object.entries(preview.env).map(([key, value]) => `${key}=${value}`).join('\n')
    const text = `${envText}\n\n${preview.command}`
    try {
      await navigator.clipboard.writeText(text)
      toast.success(t('telaConfig.serve.previewCopied'))
    } catch {
      toast.error(t('telaConfig.serve.previewCopyFailed'))
    }
  }

  const handleAddRoot = async (path: string, writable = false) => {
    const result = await telaApi.addModelRoot(path, '', writable)
    if (!result.success) {
      toast.error(result.message || t('telaConfig.models.addFailed'))
      return
    }
    toast.success(t('telaConfig.models.addedToast'))
    await refreshModels()
  }

  const handleUpdateRoot = async (rootId: string, updates: Record<string, unknown>) => {
    const result = await telaApi.updateModelRoot(rootId, updates)
    if (!result.success) toast.error(result.message || t('telaConfig.models.updateFailed'))
    await refreshModels()
  }

  const handleRemoveRoot = async (rootId: string) => {
    if (!window.confirm(t('telaConfig.models.removeConfirm'))) return
    const result = await telaApi.removeModelRoot(rootId)
    if (!result.success) toast.error(result.message || t('telaConfig.models.removeFailed'))
    await refreshModels()
  }

  const handleReorderRoots = async (rootIds: string[]) => {
    const result = await telaApi.reorderModelRoots(rootIds)
    if (!result.success) toast.error(result.message || t('telaConfig.models.updateFailed'))
    await refreshModels()
  }

  const handleRefreshView = async () => {
    setRefreshingView(true)
    try {
      const result = await telaApi.refreshModelView()
      if (!result.success) {
        toast.error(result.message || t('telaConfig.models.refreshFailed'))
        return
      }
      toast.success(t('telaConfig.models.viewRefreshed', {
        files: result.linked_files ?? 0,
        conflicts: result.conflicts?.length ?? 0,
      }))
      await refreshModels()
      await refreshPreview()
    } finally {
      setRefreshingView(false)
    }
  }

  const handlePreviewTier = (preset: TelaEnginePreset) => {
    if (preset.tier !== undefined) setLastTier(preset.tier)
    setConfig((previous) => (
      previous ? { ...previous, engine: { ...previous.engine, ...preset.values } } : previous
    ))
  }

  const handleCommitTier = async (preset: TelaEnginePreset) => {
    if (preset.tier !== undefined) setLastTier(preset.tier)
    setManualTouched(false)
    const result = await telaApi.updateConfig({ engine: preset.values })
    if (result.success && result.config) {
      setConfig(result.config)
      setOverview((previous) => (previous ? { ...previous, config: result.config! } : previous))
      await refreshPreview()
    } else {
      toast.error(result.message || t('telaConfig.saveFailed'))
    }
  }

  const handleApplyPreset = async (preset: TelaEnginePreset) => {
    setManualTouched(false)
    const result = await telaApi.updateConfig({ engine: preset.values })
    if (result.success && result.config) {
      if (preset.tier !== undefined) setLastTier(preset.tier)
      setConfig(result.config)
      setOverview((previous) => (previous ? { ...previous, config: result.config! } : previous))
      toast.success(t('telaConfig.engine.presetApplied', { name: preset.name }))
      await refreshPreview()
    } else {
      toast.error(result.message || t('telaConfig.saveFailed'))
    }
  }

  const handleSavePreset = async (name: string, description: string): Promise<boolean> => {
    if (!config) return false
    const result = await telaApi.saveEnginePreset(name, description, config.engine)
    if (!result.success) {
      toast.error(result.message || t('telaConfig.engine.presetSaveFailed'))
      return false
    }
    toast.success(t('telaConfig.engine.presetSaved'))
    await refreshPresets()
    return true
  }

  const handleDeletePreset = async (presetId: string) => {
    if (!window.confirm(t('telaConfig.engine.deleteConfirm'))) return
    const result = await telaApi.deleteEnginePreset(presetId)
    if (!result.success) {
      toast.error(result.message || t('telaConfig.engine.presetDeleteFailed'))
      return
    }
    toast.success(t('telaConfig.engine.presetDeleted'))
    await refreshPresets()
  }

  const tabs: Array<{ id: TelaTab; label: string; icon: ReactNode }> = [
    { id: 'overview', label: t('telaConfig.tabs.overview'), icon: <Zap className="size-4" /> },
    { id: 'engine', label: t('telaConfig.tabs.engine'), icon: <Gauge className="size-4" /> },
    { id: 'serve', label: t('telaConfig.tabs.serve'), icon: <Server className="size-4" /> },
    { id: 'output', label: t('telaConfig.tabs.output'), icon: <FolderOutput className="size-4" /> },
  ]

  return (
    <div className="container mx-auto space-y-6 p-6">
      <div className="sticky top-0 z-10 -mx-6 -mt-6 bg-background px-6 pb-3 pt-6">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-brand/10 text-brand">
              <Zap className="size-5" />
            </span>
            <div>
              <h1 className="text-2xl font-semibold tracking-tight text-foreground">{t('telaConfig.title')}</h1>
              <p className="mt-2 text-xs leading-5 text-muted-foreground">{t('telaConfig.subtitle')}</p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-1">
            <Button variant="ghost" size="sm" onClick={() => telaApi.openUrl(OFFICIAL_URL)} className="text-muted-foreground">
              <ExternalLink className="size-3.5" />{t('telaConfig.overview.officialSite')}
            </Button>
            <Button variant="ghost" size="sm" onClick={() => telaApi.openUrl(DOCS_URL)} className="text-muted-foreground">
              <ExternalLink className="size-3.5" />{t('telaConfig.overview.docs')}
            </Button>
            <span className="mx-1 h-5 w-px bg-border" />
            <Button variant="ghost" size="sm" onClick={loadAll} disabled={loading} className="text-muted-foreground">
              <RefreshCw className={loading ? 'size-3.5 animate-spin' : 'size-3.5'} />{t('common.refresh')}
            </Button>
            <Button variant="ghost" size="sm" onClick={handleReset} disabled={!config} className="text-muted-foreground">
              <RotateCcw className="size-3.5" />{t('common.reset')}
            </Button>
            <Button size="sm" className="ml-1" onClick={handleSave} disabled={!config || saving}>
              {saving ? <Loader2 className="size-3.5 animate-spin" /> : <Save className="size-3.5" />}
              {t('common.save')}
            </Button>
          </div>
        </div>
        <div className="flex gap-1.5 overflow-x-auto border-b border-border pb-0">
          {tabs.map((tab) => (
            <Button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              variant="ghost"
              className={`whitespace-nowrap rounded-t-lg border-b-2 px-4 py-2.5 text-sm transition-colors ${
                activeTab === tab.id
                  ? 'border-primary bg-primary/5 font-semibold text-primary'
                  : 'border-transparent text-muted-foreground hover:bg-muted/40 hover:text-foreground'
              }`}
            >
              {tab.icon}
              {tab.label}
            </Button>
          ))}
        </div>
      </div>

      {loading && !overview && (
        <div className="flex items-center gap-2 p-8 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" />{t('common.loading')}
        </div>
      )}

      {!loading && !config && (
        <Card>
          <CardContent className="space-y-3 p-6 text-center">
            <p className="text-sm text-muted-foreground">{t('telaConfig.loadFailed')}</p>
            <Button variant="outline" onClick={loadAll}>
              <RefreshCw className="size-4" />{t('common.refresh')}
            </Button>
          </CardContent>
        </Card>
      )}

      {config && activeTab === 'overview' && (
        <div className="space-y-4">
          <TelaOverviewTab
            overview={overview}
            config={config}
            installStatus={installStatus}
            releaseInfo={releaseInfo}
            doctor={doctor}
            checking={checking}
            runningDoctor={runningDoctor}
            onCheckUpdate={handleCheckUpdate}
            onStartInstall={handleStartInstall}
            onCancelInstall={handleCancelInstall}
            onRunDoctor={handleRunDoctor}
            onRefresh={loadAll}
            onOpenUrl={(url) => telaApi.openUrl(url)}
            onOpenFolder={handleOpenFolder}
            onBrowseDir={handleBrowseInstallDir}
            onBrowseExe={handleBrowseTelaExe}
            onInstallFieldChange={(key, value) => updateSection('install', key, value)}
            onEngineFieldChange={(key, value) => updateSection('engine', key, value)}
            onBrowseEngineFile={handleBrowseEngineFile}
          />
          <TelaModelsTab
            rootsData={rootsData}
            loading={loading}
            refreshingView={refreshingView}
            onRefresh={refreshModels}
            onAddRoot={handleAddRoot}
            onUpdateRoot={handleUpdateRoot}
            onRemoveRoot={handleRemoveRoot}
            onReorder={handleReorderRoots}
            onRefreshView={handleRefreshView}
            onOpenFolder={handleOpenFolder}
          />
        </div>
      )}

      {config && activeTab === 'engine' && (
        <TelaEngineTab
          config={config}
          hardware={overview?.hardware || null}
          onChange={(key, value) => updateSection('engine', key, value)}
          presets={presets}
          lastTier={lastTier}
          manualTouched={manualTouched}
          onPreviewTier={handlePreviewTier}
          onCommitTier={handleCommitTier}
          onApplyPreset={handleApplyPreset}
          onSavePreset={handleSavePreset}
          onDeletePreset={handleDeletePreset}
        />
      )}

      {config && activeTab === 'serve' && (
        <TelaServeTab
          config={config}
          onChange={(section, key, value) => updateSection(section, key, value)}
          preview={preview}
          apiKeyInput={apiKeyInput}
          onApiKeyInputChange={(value) => { setApiKeyInput(value); if (value) setClearApiKey(false) }}
          onClearApiKey={() => { setClearApiKey(true); setApiKeyInput('') }}
          onBrowseDir={handleBrowseServeDir}
          onCopyPreview={handleCopyPreview}
        />
      )}

      {config && activeTab === 'output' && (
        <TelaOutputTab
          config={config}
          onChange={(section, key, value) => updateSection(section, key, value)}
          onBrowseDir={handleBrowseOutputDir}
        />
      )}

      <div className="flex items-center justify-end gap-2 border-t border-border pt-4 text-xs text-muted-foreground">
        <Download className="size-4" />
        {t('telaConfig.footerHint')}
      </div>
    </div>
  )
}
