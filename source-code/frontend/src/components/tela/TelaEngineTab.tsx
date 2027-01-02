/**
 * Tela 引擎参数分区。
 *
 * 上层由档位英雄区决定整套参数，下层按「显存与加速 / 精度 / 采样 / 编码」
 * 分成 2×2 卡片，字段偏离当前档位时标记「已改」，呼应自定义预设语义。
 */

import { useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import * as SliderPrimitive from '@radix-ui/react-slider'
import { useTranslation } from 'react-i18next'
import { Cpu, Film, Gauge, HardDrive, Info, SlidersHorizontal, Trash2 } from 'lucide-react'
import { Button, CardContent, Input } from '@/components/ui'
import { Badge } from '@/components/ui/Badge'
import { NativeSelect } from '@/components/ui/NativeSelect'
import { Textarea } from '@/components/ui/Textarea'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import type { TelaConfig, TelaEnginePreset, TelaEnginePresetsResponse, TelaHardware } from '@/types/tela'
import { TELA_ENGINE_PRESET_KEYS } from '@/types/tela'
import { formatTelaBudget } from '@/utils/telaFormat'
import { TelaCard, TelaField, TelaSectionHeader } from './TelaUi'
import { TelaPresetBar } from './TelaPresetBar'
import { toast } from '@/utils/toast'

interface EngineTabProps {
  config: TelaConfig
  hardware: TelaHardware | null
  onChange: (key: string, value: string | number | boolean) => void
  presets: TelaEnginePresetsResponse | null
  lastTier: number
  manualTouched: boolean
  onPreviewTier: (preset: TelaEnginePreset) => void
  onCommitTier: (preset: TelaEnginePreset) => Promise<void>
  onApplyPreset: (preset: TelaEnginePreset) => Promise<void>
  onSavePreset: (name: string, description: string) => Promise<boolean>
  onDeletePreset: (presetId: string) => Promise<void>
}

const VRAM_CANDIDATES = [3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 80]
const RAM_CANDIDATES = [8, 16, 24, 32, 48, 64, 96, 128]
const NVENC_PRESETS = ['p1', 'p2', 'p3', 'p4', 'p5', 'p6', 'p7']
const X264_PRESETS = ['ultrafast', 'superfast', 'veryfast', 'faster', 'fast', 'medium', 'slow', 'slower', 'veryslow']
const VIDEO_CODECS = ['libx264', 'h264_nvenc', 'auto']

function buildBudgetOptions(totalGb: number, current: string, candidates: number[]) {
  const values = ['auto']
  const maxGb = totalGb > 0 ? Math.floor(totalGb) : 0
  candidates.filter((value) => maxGb === 0 || value <= maxGb).forEach((value) => values.push(`${value}gb`))
  if (current && current !== 'auto' && !values.includes(current)) values.push(current)
  return values
}

function presetMatchesEngine(preset: TelaEnginePreset, engine: TelaConfig['engine']): boolean {
  return TELA_ENGINE_PRESET_KEYS.every((key) => preset.values[key] === engine[key])
}

/** 分组头部的当前值速览胶囊，拖动档位时随参数实时变化。 */
function SummaryChip({ children }: { children: ReactNode }) {
  return (
    <span className="hidden shrink-0 rounded-full border border-border/70 bg-background/85 px-2.5 py-1 font-mono text-[11px] font-semibold tabular-nums text-foreground shadow-sm sm:inline-flex">
      {children}
    </span>
  )
}

export function TelaEngineTab({
  config,
  hardware,
  onChange,
  presets,
  lastTier,
  manualTouched,
  onPreviewTier,
  onCommitTier,
  onApplyPreset,
  onSavePreset,
  onDeletePreset,
}: EngineTabProps) {
  const { t } = useTranslation()
  const engine = config.engine
  const builtin = useMemo(() => presets?.builtin || [], [presets])
  const custom = useMemo(() => presets?.custom || [], [presets])
  const activePreset = useMemo(
    () => [...builtin, ...custom].find((preset) => presetMatchesEngine(preset, engine)) || null,
    [builtin, custom, engine]
  )
  const reference = activePreset?.builtin !== false ? activePreset : (builtin[lastTier] || null)
  const isModified = (key: keyof TelaConfig['engine']) => (
    Boolean(reference) && reference!.values[key] !== undefined && reference!.values[key] !== engine[key]
  )

  const nvidiaGpus = (hardware?.gpus || []).filter((device) => device.type === 'nvidia')
  const otherGpus = (hardware?.gpus || []).filter((device) => device.type !== 'nvidia')
  const primaryVram = nvidiaGpus.find((device) => device.memory_mb)?.memory_mb || 0
  const totalVramGb = primaryVram ? primaryVram / 1024 : 0
  const totalRamGb = hardware?.ram_total_mb ? hardware.ram_total_mb / 1024 : 0
  const vramOptions = buildBudgetOptions(totalVramGb, engine.vram_budget, VRAM_CANDIDATES)
  const ramOptions = buildBudgetOptions(totalRamGb, engine.ram_budget, RAM_CANDIDATES)

  const [saveOpen, setSaveOpen] = useState(false)
  const [manageOpen, setManageOpen] = useState(false)
  const [presetName, setPresetName] = useState('')
  const [presetDesc, setPresetDesc] = useState('')
  const [savingPreset, setSavingPreset] = useState(false)

  const handleSavePreset = async () => {
    if (!presetName.trim()) {
      toast.error(t('telaConfig.engine.nameRequired'))
      return
    }
    setSavingPreset(true)
    try {
      const saved = await onSavePreset(presetName.trim(), presetDesc.trim())
      if (saved) {
        setSaveOpen(false)
        setPresetName('')
        setPresetDesc('')
      }
    } finally {
      setSavingPreset(false)
    }
  }

  const budgetOption = (value: string) => (
    <option key={value} value={value}>
      {value === 'auto' ? t('telaConfig.engine.auto') : `${value.replace('gb', '')} GB`}
    </option>
  )

  const selectClass = 'h-9 text-sm font-medium tabular-nums'
  const inputClass = 'h-9 text-sm font-medium tabular-nums'
  const gridClass = 'grid grid-cols-1 gap-x-5 gap-y-4 p-5 md:grid-cols-2'
  const crfQualityLabel = engine.crf <= 14
    ? t('telaConfig.engine.crfQualityBest')
    : engine.crf <= 20
      ? t('telaConfig.engine.crfQualityBalanced')
      : engine.crf <= 28
        ? t('telaConfig.engine.crfQualityCompact')
        : t('telaConfig.engine.crfQualitySmall')
  const autoLabel = t('telaConfig.engine.auto')
  const memorySummary = `${formatTelaBudget(engine.vram_budget, autoLabel)} / ${formatTelaBudget(engine.ram_budget, autoLabel)}`
  const quantSummary = `${engine.quant_dit.toUpperCase()} · ${engine.quant_attn.toUpperCase()}`
  const samplingSummary = `${engine.sampler.toUpperCase()} · ${engine.steps} ${t('telaConfig.engine.metricStepsUnit')}`
  const videoSummary = `${engine.video_codec.toUpperCase()} · CRF ${engine.crf}`

  return (
    <div className="space-y-5">
      <TelaPresetBar
        engine={engine}
        builtin={builtin}
        custom={custom}
        activePreset={activePreset}
        lastTier={lastTier}
        manualTouched={manualTouched}
        onPreviewTier={onPreviewTier}
        onCommitTier={(preset) => { void onCommitTier(preset) }}
        onApplyCustom={(preset) => { void onApplyPreset(preset) }}
        onSaveAs={() => setSaveOpen(true)}
        onManage={() => setManageOpen(true)}
      />

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <TelaCard tone="none">
          <TelaSectionHeader
            index={t('telaConfig.engine.sectionMemoryNo')}
            title={t('telaConfig.engine.memoryTitle')}
            desc={t('telaConfig.engine.memoryDesc')}
            icon={<Gauge className="size-4" />}
            tone="brand"
            trailing={<SummaryChip>{memorySummary}</SummaryChip>}
          />
          <CardContent className={gridClass}>
            <TelaField label={t('telaConfig.engine.vramBudget')} hint={t('telaConfig.engine.vramBudgetHint')} modified={isModified('vram_budget')}>
              <NativeSelect value={engine.vram_budget} onValueChange={(value) => onChange('vram_budget', value)} className={selectClass}>
                {vramOptions.map(budgetOption)}
              </NativeSelect>
            </TelaField>
            <TelaField label={t('telaConfig.engine.ramBudget')} hint={t('telaConfig.engine.ramBudgetHint')} modified={isModified('ram_budget')}>
              <NativeSelect value={engine.ram_budget} onValueChange={(value) => onChange('ram_budget', value)} className={selectClass}>
                {ramOptions.map(budgetOption)}
              </NativeSelect>
            </TelaField>
            <TelaField label={t('telaConfig.engine.device')} hint={t('telaConfig.engine.deviceHint')} modified={isModified('device')}>
              {nvidiaGpus.length > 0 ? (
                <NativeSelect
                  value={String(engine.device)}
                  onValueChange={(value) => onChange('device', Number(value))}
                  className={selectClass}
                >
                  {nvidiaGpus.map((device) => (
                    <option key={`${device.index}-${device.name}`} value={String(device.index)}>
                      {`GPU ${device.index} · ${device.name}${device.memory_mb ? ` (${Math.round(device.memory_mb / 1024)} GB)` : ''}`}
                    </option>
                  ))}
                </NativeSelect>
              ) : (
                <Input
                  type="number"
                  min={0}
                  max={15}
                  value={engine.device}
                  onChange={(event) => onChange('device', Number(event.target.value))}
                  className={inputClass}
                />
              )}
            </TelaField>
            <TelaField label={t('telaConfig.engine.gpuLimit')} hint={t('telaConfig.engine.gpuLimitHint')} modified={isModified('gpu_limit')}>
              <Input
                type="number"
                min={10}
                max={100}
                value={engine.gpu_limit}
                onChange={(event) => onChange('gpu_limit', Number(event.target.value))}
                className={inputClass}
              />
            </TelaField>
            <TelaField label={t('telaConfig.engine.preview')} hint={t('telaConfig.engine.previewHint')} modified={isModified('preview')}>
              <NativeSelect value={engine.preview} onValueChange={(value) => onChange('preview', value)} className={selectClass}>
                <option value="auto">{t('telaConfig.engine.auto')}</option>
                <option value="on">{'on'}</option>
                <option value="off">{'off'}</option>
                <option value="linear">{'linear'}</option>
                <option value="vae">{'vae'}</option>
              </NativeSelect>
            </TelaField>
            <TelaField label={t('telaConfig.engine.spark')} hint={t('telaConfig.engine.sparkHint')} modified={isModified('spark')}>
              <NativeSelect value={engine.spark} onValueChange={(value) => onChange('spark', value)} className={selectClass}>
                <option value="on">{'on'}</option>
                <option value="off">{'off'}</option>
              </NativeSelect>
            </TelaField>
            <TelaField label={t('telaConfig.engine.spectral')} hint={t('telaConfig.engine.spectralHint')} modified={isModified('spectral')}>
              <NativeSelect value={engine.spectral} onValueChange={(value) => onChange('spectral', value)} className={selectClass}>
                <option value="off">{'off'}</option>
                <option value="on">{'on'}</option>
                <option value="speed">{'speed'}</option>
              </NativeSelect>
            </TelaField>
            <TelaField label={t('telaConfig.engine.stepCache')} hint={t('telaConfig.engine.stepCacheHint')} modified={isModified('step_cache')}>
              <NativeSelect value={engine.step_cache} onValueChange={(value) => onChange('step_cache', value)} className={selectClass}>
                <option value="off">{'off'}</option>
                <option value="liteca">{'liteca'}</option>
              </NativeSelect>
            </TelaField>
            <TelaField label={t('telaConfig.engine.strictFastpath')} hint={t('telaConfig.engine.strictFastpathHint')} modified={isModified('strict_fastpath')}>
              <NativeSelect
                value={engine.strict_fastpath ? 'on' : 'off'}
                onValueChange={(value) => onChange('strict_fastpath', value === 'on')}
                className={selectClass}
              >
                <option value="off">{'off'}</option>
                <option value="on">{'on'}</option>
              </NativeSelect>
            </TelaField>
            <TelaField label={t('telaConfig.engine.offline')} hint={t('telaConfig.engine.offlineHint')} modified={isModified('offline')}>
              <NativeSelect
                value={engine.offline ? 'on' : 'off'}
                onValueChange={(value) => onChange('offline', value === 'on')}
                className={selectClass}
              >
                <option value="off">{'off'}</option>
                <option value="on">{'on'}</option>
              </NativeSelect>
            </TelaField>
          </CardContent>
        </TelaCard>

        <TelaCard tone="none">
          <TelaSectionHeader
            index={t('telaConfig.engine.sectionQuantNo')}
            title={t('telaConfig.engine.quantTitle')}
            desc={t('telaConfig.engine.quantDesc')}
            icon={<Cpu className="size-4" />}
            tone="info"
            trailing={<SummaryChip>{quantSummary}</SummaryChip>}
          />
          <CardContent className={gridClass}>
            <TelaField label={t('telaConfig.engine.quantDit')} hint={t('telaConfig.engine.quantDitHint')} modified={isModified('quant_dit')}>
              <NativeSelect value={engine.quant_dit} onValueChange={(value) => onChange('quant_dit', value)} className={selectClass}>
                <option value="int8">{'int8'}</option>
                <option value="w4a8">{'w4a8'}</option>
                <option value="nvfp4">{'nvfp4'}</option>
                <option value="nvfp4a8">{'nvfp4a8'}</option>
                <option value="bf16">{'bf16'}</option>
              </NativeSelect>
            </TelaField>
            <TelaField label={t('telaConfig.engine.quantText')} hint={t('telaConfig.engine.quantTextHint')} modified={isModified('quant_text')}>
              <NativeSelect value={engine.quant_text} onValueChange={(value) => onChange('quant_text', value)} className={selectClass}>
                <option value="int8">{'int8'}</option>
                <option value="w4a8">{'w4a8'}</option>
                <option value="nvfp4a8">{'nvfp4a8'}</option>
              </NativeSelect>
            </TelaField>
            <TelaField label={t('telaConfig.engine.quantAttn')} hint={t('telaConfig.engine.quantAttnHint')} modified={isModified('quant_attn')}>
              <NativeSelect value={engine.quant_attn} onValueChange={(value) => onChange('quant_attn', value)} className={selectClass}>
                <option value="auto">{t('telaConfig.engine.auto')}</option>
                <option value="fp8">{'fp8'}</option>
                <option value="int8">{'int8'}</option>
                <option value="fp4">{'fp4'}</option>
              </NativeSelect>
            </TelaField>
            <div className="flex items-end">
              <div className="flex w-full items-start gap-2 rounded-lg border border-info/20 bg-info/5 px-3 py-2.5 text-xs leading-5 text-muted-foreground">
                <Info className="mt-0.5 size-3.5 shrink-0 text-info" />
                <span>{t('telaConfig.engine.quantHint')}</span>
              </div>
            </div>
          </CardContent>
        </TelaCard>

        <TelaCard tone="none">
          <TelaSectionHeader
            index={t('telaConfig.engine.sectionSamplingNo')}
            title={t('telaConfig.engine.samplingTitle')}
            desc={t('telaConfig.engine.samplingDesc')}
            icon={<SlidersHorizontal className="size-4" />}
            tone="brand"
            trailing={<SummaryChip>{samplingSummary}</SummaryChip>}
          />
          <CardContent className={gridClass}>
            <TelaField label={t('telaConfig.engine.sampler')} hint={t('telaConfig.engine.samplerHint')} modified={isModified('sampler')}>
              <NativeSelect value={engine.sampler} onValueChange={(value) => onChange('sampler', value)} className={selectClass}>
                <option value="euler">{'euler'}</option>
                <option value="lcm">{'lcm'}</option>
              </NativeSelect>
            </TelaField>
            <TelaField label={t('telaConfig.engine.steps')} hint={t('telaConfig.engine.stepsHint')} modified={isModified('steps')}>
              <Input
                type="number"
                min={1}
                max={200}
                value={engine.steps}
                onChange={(event) => onChange('steps', Number(event.target.value))}
                className={inputClass}
              />
            </TelaField>
            <div className="col-span-full rounded-lg border border-border/60 bg-muted/30 px-3.5 py-2.5 text-xs leading-5 text-muted-foreground">
              {t('telaConfig.engine.samplingNote')}
            </div>
          </CardContent>
        </TelaCard>

        <TelaCard tone="none">
          <TelaSectionHeader
            index={t('telaConfig.engine.sectionVideoNo')}
            title={t('telaConfig.engine.videoTitle')}
            desc={t('telaConfig.engine.videoDesc')}
            icon={<Film className="size-4" />}
            tone="warning"
            trailing={<SummaryChip>{videoSummary}</SummaryChip>}
          />
          <CardContent className={gridClass}>
            <TelaField label={t('telaConfig.engine.videoCodec')} hint={t('telaConfig.engine.videoCodecHint')} modified={isModified('video_codec')}>
              <div className="space-y-1.5">
                <NativeSelect value={engine.video_codec} onValueChange={(value) => onChange('video_codec', value)} className={selectClass}>
                  {VIDEO_CODECS.map((item) => (
                    <option key={item} value={item}>{t(`telaConfig.engine.videoCodecLabels.${item}`)}</option>
                  ))}
                </NativeSelect>
                <p className="text-[11px] leading-4 text-muted-foreground">
                  {t(`telaConfig.engine.videoCodecNotes.${engine.video_codec}`)}
                </p>
              </div>
            </TelaField>
            <TelaField label={t('telaConfig.engine.videoPreset')} hint={t('telaConfig.engine.videoPresetHint')} modified={isModified('video_preset')}>
              <div className="space-y-1.5">
                <NativeSelect value={engine.video_preset} onValueChange={(value) => onChange('video_preset', value)} className={selectClass}>
                  <optgroup label={t('telaConfig.engine.videoPresetGroupNvenc')}>
                    {NVENC_PRESETS.map((item) => (
                      <option key={item} value={item}>{t(`telaConfig.engine.videoPresetLabels.${item}`)}</option>
                    ))}
                  </optgroup>
                  <optgroup label={t('telaConfig.engine.videoPresetGroupX264')}>
                    {X264_PRESETS.map((item) => (
                      <option key={item} value={item}>{t(`telaConfig.engine.videoPresetLabels.${item}`)}</option>
                    ))}
                  </optgroup>
                </NativeSelect>
                <p className="rounded-md border border-border/60 bg-muted/30 px-2 py-1 text-[11px] leading-4 text-muted-foreground">
                  {t(`telaConfig.engine.videoPresetNotes.${engine.video_preset}`)}
                </p>
              </div>
            </TelaField>
            <TelaField label={t('telaConfig.engine.crf')} hint={t('telaConfig.engine.crfHint')} modified={isModified('crf')}>
              <Input
                type="number"
                min={0}
                max={51}
                value={engine.crf}
                onChange={(event) => onChange('crf', Number(event.target.value))}
                className={inputClass}
              />
            </TelaField>
            <TelaField label={t('telaConfig.engine.pixFmt')} hint={t('telaConfig.engine.pixFmtHint')} modified={isModified('pix_fmt')}>
              <NativeSelect value={engine.pix_fmt} onValueChange={(value) => onChange('pix_fmt', value)} className={selectClass}>
                <option value="yuv420p">{'yuv420p · '}{t('telaConfig.engine.pixFmt420')}</option>
                <option value="yuv444p">{'yuv444p · '}{t('telaConfig.engine.pixFmt444')}</option>
              </NativeSelect>
            </TelaField>
            <div className="col-span-full space-y-2 rounded-lg bg-muted/30 px-3.5 py-3">
              <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                <span>{t('telaConfig.engine.crfScaleHigh')}</span>
                <span className="font-mono font-semibold text-foreground">{`CRF ${engine.crf} · ${crfQualityLabel}`}</span>
                <span>{t('telaConfig.engine.crfScaleSmall')}</span>
              </div>
              <SliderPrimitive.Root
                value={[Math.max(0, Math.min(51, engine.crf))]}
                min={0}
                max={51}
                step={1}
                onValueChange={(values) => onChange('crf', values[0])}
                className="relative flex w-full touch-none select-none items-center py-2"
              >
                <SliderPrimitive.Track className="relative h-2 w-full grow overflow-hidden rounded-full bg-gradient-to-r from-primary/70 via-warning/60 to-muted-foreground/30 shadow-inner">
                  <SliderPrimitive.Range className="absolute h-full bg-transparent" />
                </SliderPrimitive.Track>
                <SliderPrimitive.Thumb
                  aria-label={t('telaConfig.engine.crf')}
                  className="block size-4 rounded-full border-2 border-primary bg-background shadow-soft-md ring-offset-background transition-transform hover:scale-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                />
              </SliderPrimitive.Root>
              <div className="text-[11px] text-muted-foreground">{t('telaConfig.engine.crfScaleHint')}</div>
            </div>
          </CardContent>
        </TelaCard>
      </div>

      {(nvidiaGpus.length > 0 || otherGpus.length > 0) && (
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-xl border border-border/70 bg-muted/35 px-4 py-3 text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1.5 font-semibold text-foreground">
            <HardDrive className="size-3.5 text-brand" />
            {t('telaConfig.engine.hardwareTitle')}
          </span>
          {nvidiaGpus.map((device) => (
            <span key={`nvidia-${device.index}`} className="font-mono">
              {`CUDA ${device.index} · ${device.name}${device.memory_mb ? ` · ${Math.round(device.memory_mb / 1024)} GB` : ''}`}
            </span>
          ))}
          {otherGpus.map((device) => (
            <span key={`other-${device.type}-${device.index}`}>
              {`${device.name}（${t('telaConfig.engine.nonCudaNote')}）`}
            </span>
          ))}
          {totalVramGb > 0 && (
            <span className="ml-auto">{t('telaConfig.engine.optionsFromHardware', { vram: Math.floor(totalVramGb), ram: Math.floor(totalRamGb) })}</span>
          )}
        </div>
      )}

      <Dialog open={saveOpen} onOpenChange={setSaveOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t('telaConfig.engine.saveDialogTitle')}</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1">
              <div className="text-xs font-medium">{t('telaConfig.engine.presetName')}</div>
              <Input
                value={presetName}
                onChange={(event) => setPresetName(event.target.value)}
                placeholder={t('telaConfig.engine.presetNamePlaceholder')}
                maxLength={60}
              />
            </div>
            <div className="space-y-1">
              <div className="text-xs font-medium">{t('telaConfig.engine.presetDescLabel')}</div>
              <Textarea
                value={presetDesc}
                onChange={(event) => setPresetDesc(event.target.value)}
                placeholder={t('telaConfig.engine.presetDescPlaceholder')}
                rows={3}
                maxLength={300}
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setSaveOpen(false)} disabled={savingPreset}>
                {t('common.cancel')}
              </Button>
              <Button onClick={handleSavePreset} disabled={savingPreset}>
                {t('common.save')}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={manageOpen} onOpenChange={setManageOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>{t('telaConfig.engine.manageDialogTitle')}</DialogTitle>
          </DialogHeader>
          <div className="max-h-[60vh] space-y-4 overflow-y-auto pr-1">
            <div className="space-y-2">
              <div className="text-xs font-medium text-muted-foreground">{t('telaConfig.engine.officialGroup')}</div>
              {builtin.map((preset) => (
                <div key={preset.id} className="flex items-start justify-between gap-3 rounded-md border border-border/60 p-2.5">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2 text-sm font-medium">
                      {preset.tier_label || preset.name}
                      {preset.recommended && <Badge variant="default">{t('telaConfig.engine.recommended')}</Badge>}
                    </div>
                    {preset.summary && (
                      <div className="mt-0.5 font-mono text-xs text-brand">{preset.summary}</div>
                    )}
                    <p className="mt-0.5 text-xs text-muted-foreground">{preset.description}</p>
                  </div>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={activePreset?.id === preset.id}
                    onClick={() => { void onApplyPreset(preset); setManageOpen(false) }}
                  >
                    {activePreset?.id === preset.id ? t('telaConfig.engine.inUse') : t('telaConfig.engine.apply')}
                  </Button>
                </div>
              ))}
            </div>
            <div className="space-y-2">
              <div className="text-xs font-medium text-muted-foreground">{t('telaConfig.engine.customGroup')}</div>
              {custom.length === 0 && (
                <div className="rounded-md border border-dashed border-border p-4 text-center text-xs text-muted-foreground">
                  {t('telaConfig.engine.noCustomPresets')}
                </div>
              )}
              {custom.map((preset) => (
                <div key={preset.id} className="flex items-start justify-between gap-3 rounded-md border border-border/60 p-2.5">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2 text-sm font-medium">
                      {preset.name}
                      <Badge variant="secondary">{t('telaConfig.engine.customGroup')}</Badge>
                    </div>
                    <p className="mt-0.5 text-xs text-muted-foreground">{preset.description || '—'}</p>
                  </div>
                  <div className="flex shrink-0 gap-1">
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={activePreset?.id === preset.id}
                      onClick={() => { void onApplyPreset(preset); setManageOpen(false) }}
                    >
                      {activePreset?.id === preset.id ? t('telaConfig.engine.inUse') : t('telaConfig.engine.apply')}
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      title={t('common.delete')}
                      onClick={() => { void onDeletePreset(preset.id) }}
                    >
                      <Trash2 className="size-4 text-destructive" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}
