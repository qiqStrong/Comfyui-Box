/**
 * Tela 概览与安装/更新分区。
 * 顶部左侧为引擎介绍、外部工具与环境体检，右侧为安装与更新；
 * 模型目录作为关键业务配置由页面紧接在本组件下方渲染（默认页）。
 *
 * 状态色语义：绿色只用于「可更新 / 有新版本」等需要用户行动的正向状态，
 * 一切正常时保持中性灰，不制造虚假提醒。
 */

import { useTranslation } from 'react-i18next'
import {
  AlertTriangle,
  ArrowUpCircle,
  CheckCircle2,
  Download,
  ExternalLink,
  FolderOpen,
  Loader2,
  RefreshCw,
  Stethoscope,
  Wrench,
  XCircle,
  Zap,
} from 'lucide-react'
import { Button, CardContent, Progress } from '@/components/ui'
import { Badge } from '@/components/ui/Badge'
import { NativeSelect } from '@/components/ui/NativeSelect'
import type {
  TelaConfig,
  TelaDoctorResult,
  TelaInstallStatus,
  TelaOverview,
  TelaReleaseInfo,
} from '@/types/tela'
import { FieldRow, PathField, TelaCard, TelaCardHeader } from './TelaUi'
import { formatBytes, formatEta, formatSpeed } from '@/utils/telaFormat'

const OFFICIAL_LINKS = {
  github: 'https://github.com/sfumato-ai/tela',
  docs: 'https://github.com/sfumato-ai/tela/blob/main/docs/cli.md',
  models: 'https://huggingface.co/sfumato-ai',
  license: 'https://github.com/sfumato-ai/tela/blob/main/LICENSE',
}

const ACTIVE_STATES = ['downloading', 'verifying', 'extracting', 'installing']

interface OverviewTabProps {
  overview: TelaOverview | null
  config: TelaConfig | null
  installStatus: TelaInstallStatus
  releaseInfo: TelaReleaseInfo | null
  doctor: TelaDoctorResult | null
  checking: boolean
  runningDoctor: boolean
  onCheckUpdate: () => void
  onStartInstall: () => void
  onCancelInstall: () => void
  onRunDoctor: () => void
  onRefresh: () => void
  onOpenUrl: (url: string) => void
  onOpenFolder: (path: string) => void
  onBrowseDir: () => void
  onBrowseExe: () => void
  onInstallFieldChange: (key: 'install_dir' | 'tela_exe' | 'cuda_variant', value: string) => void
  onEngineFieldChange: (key: 'ffmpeg_path' | 'ffprobe_path', value: string) => void
  onBrowseEngineFile: (key: 'ffmpeg_path' | 'ffprobe_path') => void
}

export function TelaOverviewTab({
  overview,
  config,
  installStatus,
  releaseInfo,
  doctor,
  checking,
  runningDoctor,
  onCheckUpdate,
  onStartInstall,
  onCancelInstall,
  onRunDoctor,
  onRefresh,
  onOpenUrl,
  onOpenFolder,
  onBrowseDir,
  onBrowseExe,
  onInstallFieldChange,
  onEngineFieldChange,
  onBrowseEngineFile,
}: OverviewTabProps) {
  const { t } = useTranslation()
  const gpu = overview?.gpu
  const isActive = ACTIVE_STATES.includes(installStatus.state)
  const installable = Boolean(releaseInfo?.success && releaseInfo.download_url)
  const showInstallButton = installable && (!overview?.installed || releaseInfo?.has_update)
  const hasUpdate = Boolean(overview?.installed && releaseInfo?.has_update)
  const installTone = hasUpdate ? 'success' : 'neutral'

  const introCard = (
    <TelaCard tone="neutral">
      <TelaCardHeader
        icon={<Zap className="size-4" />}
        title={t('telaConfig.overview.introTitle')}
      />
      <CardContent className="space-y-3 px-5 pb-5 pt-0">
        <p className="text-sm leading-6 text-muted-foreground">{t('telaConfig.overview.introDesc')}</p>
        <div className="flex flex-wrap gap-1.5">
          {['C++20 / CUDA', 'MiniMax-H3', 'Ideogram 4.6', 'RelayVSR / SeedVR2', '3GB VRAM'].map((item) => (
            <Badge key={item} variant="secondary">{item}</Badge>
          ))}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={() => onOpenUrl(OFFICIAL_LINKS.github)}>
            <ExternalLink className="size-4" />{t('telaConfig.overview.officialSite')}
          </Button>
          <Button variant="outline" size="sm" onClick={() => onOpenUrl(OFFICIAL_LINKS.docs)}>
            <ExternalLink className="size-4" />{t('telaConfig.overview.docs')}
          </Button>
          <Button variant="outline" size="sm" onClick={() => onOpenUrl(OFFICIAL_LINKS.models)}>
            <ExternalLink className="size-4" />{t('telaConfig.overview.modelWeights')}
          </Button>
          <Button variant="outline" size="sm" onClick={() => onOpenUrl(OFFICIAL_LINKS.license)}>
            <ExternalLink className="size-4" />{t('telaConfig.overview.license')}
          </Button>
        </div>
        <details className="rounded-md border border-border/60 bg-muted/40 px-3 py-2 text-xs leading-5 text-muted-foreground">
          <summary className="cursor-pointer select-none">{t('telaConfig.overview.license')}</summary>
          <p className="mt-1.5">{t('telaConfig.overview.licenseHint')}</p>
        </details>
      </CardContent>
    </TelaCard>
  )

  const toolsCard = config && (
    <TelaCard tone="neutral">
      <TelaCardHeader
        icon={<Wrench className="size-4" />}
        title={t('telaConfig.engine.toolsTitle')}
        desc={t('telaConfig.engine.toolsHint')}
      />
      <CardContent className="space-y-2 px-5 pb-5 pt-0">
        <FieldRow label={t('telaConfig.engine.ffmpegPath')} hint={t('telaConfig.engine.ffmpegHint')}>
          <PathField
            value={config.engine.ffmpeg_path}
            onChange={(value) => onEngineFieldChange('ffmpeg_path', value)}
            onBrowse={() => onBrowseEngineFile('ffmpeg_path')}
            placeholder="ffmpeg.exe"
          />
        </FieldRow>
        <FieldRow label={t('telaConfig.engine.ffprobePath')} hint={t('telaConfig.engine.ffprobeHint')}>
          <PathField
            value={config.engine.ffprobe_path}
            onChange={(value) => onEngineFieldChange('ffprobe_path', value)}
            onBrowse={() => onBrowseEngineFile('ffprobe_path')}
            placeholder="ffprobe.exe"
          />
        </FieldRow>
      </CardContent>
    </TelaCard>
  )

  const doctorCard = (
    <TelaCard tone="neutral">
      <TelaCardHeader
        icon={<Stethoscope className="size-4" />}
        title={t('telaConfig.overview.doctorTitle')}
        desc={t('telaConfig.overview.doctorHint')}
        trailing={
          <Button variant="outline" size="sm" onClick={onRunDoctor} disabled={!overview?.installed || runningDoctor}>
            {runningDoctor ? <Loader2 className="size-4 animate-spin" /> : <Stethoscope className="size-4" />}
            {t('telaConfig.overview.runDoctor')}
          </Button>
        }
      />
      <CardContent className="space-y-3 px-5 pb-5 pt-0">
        {doctor && (
          doctor.success ? (
            <pre className="max-h-72 overflow-auto rounded-md border border-border/60 bg-muted/40 p-3 font-mono text-xs">
              {JSON.stringify(doctor.data, null, 2)}
            </pre>
          ) : (
            <div className="rounded-md border border-destructive/40 bg-destructive/5 p-3 text-xs text-destructive">
              {doctor.error || t('telaConfig.overview.doctorFailed')}
              {doctor.raw && (
                <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap font-mono">{doctor.raw}</pre>
              )}
            </div>
          )
        )}
      </CardContent>
    </TelaCard>
  )

  const installCard = (
    <TelaCard tone={installTone}>
      <TelaCardHeader
        icon={<Download className="size-4" />}
        iconTone={hasUpdate ? 'success' : 'neutral'}
        title={t('telaConfig.overview.installTitle')}
        trailing={
          <Button variant="ghost" size="sm" onClick={onRefresh}>
            <RefreshCw className="size-4" />{t('common.refresh')}
          </Button>
        }
      />
      <CardContent className="space-y-3 px-5 pb-5 pt-0">
        <div className="flex flex-wrap items-center gap-3">
          {isActive ? (
            <Badge variant="warning" className="gap-1">
              <Loader2 className="size-3.5 animate-spin" />
              {t('telaConfig.overview.installingBadge', { percent: installStatus.percentage })}
            </Badge>
          ) : hasUpdate ? (
            <Badge variant="success" className="gap-1">
              <ArrowUpCircle className="size-3.5" />
              {t('telaConfig.overview.updateAvailable', { version: releaseInfo?.latest_version })}
            </Badge>
          ) : overview?.installed ? (
            <Badge variant="secondary" className="gap-1">
              <CheckCircle2 className="size-3.5 text-muted-foreground" />
              {t('telaConfig.overview.installedVersion', { version: overview.version || '—' })}
            </Badge>
          ) : (
            <Badge variant="warning" className="gap-1">
              <AlertTriangle className="size-3.5" />
              {t('telaConfig.overview.notInstalled')}
            </Badge>
          )}
          {overview?.exe_path && (
            <span className="truncate font-mono text-xs text-muted-foreground" title={overview.exe_path}>
              {overview.exe_path}
            </span>
          )}
          {overview?.installed && (
            <Button variant="link" size="sm" onClick={() => onOpenFolder(overview.exe_path.replace(/[\\/][^\\/]+$/, ''))}>
              <FolderOpen className="size-4" />{t('telaConfig.overview.openInstallDir')}
            </Button>
          )}
        </div>

        {gpu && (
          <div className="rounded-md border border-border/60 bg-muted/30 p-2.5 text-xs">
            {gpu.available ? (
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="font-medium text-foreground">{gpu.name}</span>
                <span className="text-muted-foreground">{`compute ${gpu.compute_cap || '—'}`}</span>
                <span className="text-muted-foreground">{`VRAM ${gpu.vram_mb ? `${Math.round(gpu.vram_mb / 1024)} GB` : '—'}`}</span>
                <span className="text-muted-foreground">{`CUDA ${gpu.driver_cuda || '—'}`}</span>
                <span className="text-muted-foreground">
                  {t('telaConfig.overview.recommendedVariant', { variant: gpu.recommended_variant })}
                </span>
                {!gpu.supported && (
                  <span className="text-warning">{t('telaConfig.overview.gpuUnsupported')}</span>
                )}
              </div>
            ) : (
              <span className="text-muted-foreground">{t('telaConfig.overview.gpuUnavailable')}</span>
            )}
          </div>
        )}

        {config && (
          <div className="space-y-2">
            <FieldRow label={t('telaConfig.overview.installDir')} hint={t('telaConfig.overview.installDirHint')}>
              <PathField
                value={config.install.install_dir}
                onChange={(value) => onInstallFieldChange('install_dir', value)}
                onBrowse={onBrowseDir}
                placeholder={overview?.default_install_dir || ''}
              />
            </FieldRow>
            <FieldRow label={t('telaConfig.overview.telaExe')} hint={t('telaConfig.overview.telaExeHint')}>
              <PathField
                value={config.install.tela_exe}
                onChange={(value) => onInstallFieldChange('tela_exe', value)}
                onBrowse={onBrowseExe}
                placeholder="bin\\tela.exe"
              />
            </FieldRow>
            <FieldRow label={t('telaConfig.overview.cudaVariant')} hint={t('telaConfig.overview.cudaVariantHint')}>
              <NativeSelect
                value={config.install.cuda_variant}
                onValueChange={(value) => onInstallFieldChange('cuda_variant', value)}
              >
                <option value="auto">{t('telaConfig.overview.variantAuto')}</option>
                <option value="cu134">cu134 (CUDA 13.0+)</option>
                <option value="cu128">cu128 (CUDA 12.8+)</option>
              </NativeSelect>
            </FieldRow>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" onClick={onCheckUpdate} disabled={checking}>
            {checking ? <Loader2 className="size-4 animate-spin" /> : <RefreshCw className="size-4" />}
            {t('telaConfig.overview.checkUpdate')}
          </Button>
          {showInstallButton && (
            <Button onClick={onStartInstall} disabled={isActive}>
              <Download className="size-4" />
              {overview?.installed
                ? t('telaConfig.overview.updateTo', { version: releaseInfo?.latest_version })
                : t('telaConfig.overview.installVersion', { version: releaseInfo?.latest_version })}
            </Button>
          )}
          {isActive && (
            <Button variant="destructive" onClick={onCancelInstall}>
              {t('common.cancel')}
            </Button>
          )}
        </div>

        {releaseInfo && (
          <div className="rounded-md border border-border/60 bg-muted/30 p-2.5 text-xs">
            {releaseInfo.success ? (
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <span className="text-muted-foreground">{t('telaConfig.overview.releaseLatest')}</span>
                  <span className="font-medium text-foreground">{`v${releaseInfo.latest_version}`}</span>
                  {overview?.installed && (
                    <span className="text-muted-foreground">
                      {t('telaConfig.overview.localVersion', { version: overview.version || '—' })}
                    </span>
                  )}
                  <span className="text-muted-foreground">{releaseInfo.asset_name}</span>
                  <span className="text-muted-foreground">{formatBytes(releaseInfo.asset_size || 0)}</span>
                  <span className="text-muted-foreground">{releaseInfo.published_at?.slice(0, 10)}</span>
                  {releaseInfo.has_update ? (
                    <Badge variant="success" className="gap-1">
                      <ArrowUpCircle className="size-3" />{t('telaConfig.overview.hasUpdate')}
                    </Badge>
                  ) : (
                    <Badge variant="secondary">{t('telaConfig.overview.upToDate')}</Badge>
                  )}
                </div>
                {releaseInfo.release_notes && (
                  <details className="pt-1">
                    <summary className="cursor-pointer text-muted-foreground">{t('telaConfig.overview.releaseNotes')}</summary>
                    <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap font-sans text-muted-foreground">
                      {releaseInfo.release_notes}
                    </pre>
                  </details>
                )}
              </div>
            ) : (
              <span className="text-destructive">{releaseInfo.error || t('telaConfig.overview.checkFailed')}</span>
            )}
          </div>
        )}

        {installStatus.state !== 'idle' && (
          <div className="space-y-2 rounded-md border border-border/60 bg-muted/30 p-2.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium">{installStatus.phase || installStatus.state}</span>
              <span className="text-muted-foreground">{installStatus.percentage}%</span>
            </div>
            <Progress value={installStatus.percentage} />
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
              {installStatus.total > 0 && (
                <span>{formatBytes(installStatus.downloaded)} / {formatBytes(installStatus.total)}</span>
              )}
              {isActive && <span>{formatSpeed(installStatus.speed_bps)}</span>}
              {isActive && <span>ETA {formatEta(installStatus.eta_seconds)}</span>}
              {installStatus.version && <span>{`v${installStatus.version}`}</span>}
            </div>
            {installStatus.state === 'error' && (
              <div className="flex items-start gap-2 text-xs text-destructive">
                <XCircle className="mt-0.5 size-4 shrink-0" />
                <span>{installStatus.error || t('telaConfig.overview.installFailed')}</span>
              </div>
            )}
            {installStatus.state === 'done' && (
              <div className="flex items-center gap-2 text-xs text-success">
                <CheckCircle2 className="size-4" />
                <span>{t('telaConfig.overview.installDone')}</span>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </TelaCard>
  )

  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <div className="space-y-4">
        {introCard}
        {toolsCard}
        {doctorCard}
      </div>
      <div>{installCard}</div>
    </div>
  )
}
