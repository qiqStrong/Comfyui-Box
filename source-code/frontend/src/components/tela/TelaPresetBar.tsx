/**
 * 游戏式性能档位英雄区（低 / 中 / 中高 / 高 / 极致）。
 *
 * 参考 NVIDIA App 与游戏快速预设的两层控制模型：
 * 上层用一个大字号档位 + 刻度滑轨做整体决策，并用指标卡即时反馈变化；
 * 下层参数允许单项覆盖，覆盖后自动转为自定义并可另存命名。
 */

import { useMemo } from 'react'
import * as SliderPrimitive from '@radix-ui/react-slider'
import { useTranslation } from 'react-i18next'
import { BookmarkPlus, ChevronDown, Settings2, Sliders, Sparkles } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { Badge } from '@/components/ui/Badge'
import { NativeSelect } from '@/components/ui/NativeSelect'
import { cn } from '@/lib/utils'
import { formatTelaBudget } from '@/utils/telaFormat'
import { TELA_ENGINE_PRESET_KEYS } from '@/types/tela'
import type { TelaConfig, TelaEnginePreset } from '@/types/tela'

interface TelaPresetBarProps {
  engine: TelaConfig['engine']
  builtin: TelaEnginePreset[]
  custom: TelaEnginePreset[]
  activePreset: TelaEnginePreset | null
  lastTier: number
  manualTouched: boolean
  onPreviewTier: (preset: TelaEnginePreset) => void
  onCommitTier: (preset: TelaEnginePreset) => void
  onApplyCustom: (preset: TelaEnginePreset) => void
  onSaveAs: () => void
  onManage: () => void
}

const CUSTOM_VALUE = '__custom__'

function tierShortSpec(values: Partial<TelaConfig['engine']>, autoLabel: string): string {
  const budget = formatTelaBudget(values.vram_budget || 'auto', autoLabel)
  const quant = values.quant_dit || 'int8'
  return `${budget} · ${quant.toUpperCase()}`
}

export function TelaPresetBar({
  engine,
  builtin,
  custom,
  activePreset,
  lastTier,
  manualTouched,
  onPreviewTier,
  onCommitTier,
  onApplyCustom,
  onSaveAs,
  onManage,
}: TelaPresetBarProps) {
  const { t } = useTranslation()
  const maxTier = Math.max(builtin.length - 1, 0)
  const isCustom = activePreset?.builtin === false || (!activePreset && manualTouched)
  const autoLabel = t('telaConfig.engine.auto')
  const nearestTier = useMemo(() => {
    let best = 0
    let bestScore = -1
    builtin.forEach((preset, index) => {
      const score = TELA_ENGINE_PRESET_KEYS.reduce(
        (total, key) => total + (preset.values[key] === engine[key] ? 1 : 0), 0
      )
      if (score > bestScore) {
        bestScore = score
        best = index
      }
    })
    return best
  }, [builtin, engine])
  const explicitTier = activePreset?.builtin !== false ? activePreset?.tier : undefined
  const currentTier = explicitTier ?? (lastTier >= 0 ? lastTier : nearestTier)
  const current = builtin[currentTier] || builtin[0] || null
  const baseTier = lastTier >= 0 ? lastTier : nearestTier
  const isNearestOnly = !isCustom && !activePreset && !manualTouched

  const metrics: Array<{ label: string; value: string; suffix?: string }> = [
    { label: t('telaConfig.engine.vramBudget'), value: formatTelaBudget(engine.vram_budget, autoLabel) },
    { label: t('telaConfig.engine.quantDit'), value: engine.quant_dit.toUpperCase() },
    { label: t('telaConfig.engine.steps'), value: String(engine.steps), suffix: t('telaConfig.engine.metricStepsUnit') },
    { label: t('telaConfig.engine.metricCodec'), value: `CRF ${engine.crf}` },
  ]

  return (
    <section className="relative overflow-hidden rounded-2xl border border-primary/15 bg-gradient-accent p-6 shadow-soft-md">
      <div className="pointer-events-none absolute -right-16 -top-20 size-56 rounded-full bg-primary/5 blur-3xl" />

      <div className="relative space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.16em] text-primary/80">
            <Sparkles className="size-3.5" />
            <span>{t('telaConfig.engine.tierEyebrow')}</span>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {custom.length > 0 && (
              <div className="relative">
                <NativeSelect
                  value={activePreset && !activePreset.builtin ? activePreset.id : CUSTOM_VALUE}
                  onValueChange={(value) => {
                    const preset = custom.find((item) => item.id === value)
                    if (preset) onApplyCustom(preset)
                  }}
                  className="h-8 w-40 appearance-none pl-3 pr-8 text-xs"
                >
                  <option value={CUSTOM_VALUE}>{t('telaConfig.engine.customPresetsLabel')}</option>
                  {custom.map((preset) => (
                    <option key={preset.id} value={preset.id}>{preset.name}</option>
                  ))}
                </NativeSelect>
                <ChevronDown className="pointer-events-none absolute right-2 top-2 size-3.5 text-muted-foreground" />
              </div>
            )}
            <Button variant="outline" size="sm" className="h-8 bg-background/80" onClick={onSaveAs}>
              <BookmarkPlus className="size-3.5" />{t('telaConfig.engine.saveAsPreset')}
            </Button>
            <Button variant="outline" size="sm" className="h-8 bg-background/80" onClick={onManage}>
              <Settings2 className="size-3.5" />{t('telaConfig.engine.managePresets')}
            </Button>
          </div>
        </div>

        <div className="space-y-1">
          <div className="flex flex-wrap items-baseline gap-2.5">
            <h2 className={cn('font-semibold tracking-tight text-foreground', isNearestOnly ? 'text-2xl' : 'text-3xl')}>
              {isNearestOnly
                ? t('telaConfig.engine.nearestTierTitle', { tier: current?.tier_label || '' })
                : isCustom
                  ? t('telaConfig.engine.customBadge')
                  : (current?.tier_label || t('telaConfig.engine.customBadge'))}
            </h2>
            {!isCustom && !isNearestOnly && current?.recommended && (
              <Badge variant="default" className="align-middle">{t('telaConfig.engine.recommended')}</Badge>
            )}
            {isCustom && activePreset?.builtin !== false && builtin[baseTier] && (
              <span className="text-xs font-medium text-warning">
                {t('telaConfig.engine.customHint', { tier: builtin[baseTier].tier_label })}
              </span>
            )}
          </div>
          <p className="text-sm leading-6 text-muted-foreground">
            {isCustom || isNearestOnly ? t('telaConfig.engine.tierDesc') : (current?.description || '')}
          </p>
        </div>

        <div className="space-y-2 pt-1">
          <SliderPrimitive.Root
            value={[currentTier]}
            min={0}
            max={maxTier}
            step={1}
            onValueChange={(values) => {
              const preset = builtin[values[0]]
              if (preset) onPreviewTier(preset)
            }}
            onValueCommit={(values) => {
              const preset = builtin[values[0]]
              if (preset) onCommitTier(preset)
            }}
            aria-label={t('telaConfig.engine.tierTitle')}
            className="relative flex w-full touch-none select-none items-center px-2.5 py-2"
          >
            <SliderPrimitive.Track className="relative h-2 w-full grow overflow-hidden rounded-full bg-surface-active shadow-inner">
              <SliderPrimitive.Range className="absolute h-full rounded-full bg-gradient-primary" />
            </SliderPrimitive.Track>
            <SliderPrimitive.Thumb className="block size-5 rounded-full border-[3px] border-primary bg-background shadow-soft-md ring-offset-background transition-transform hover:scale-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2" />
          </SliderPrimitive.Root>

          <div
            className="grid gap-1.5"
            style={{ gridTemplateColumns: `repeat(${builtin.length}, minmax(0, 1fr))` }}
          >
            {builtin.map((preset) => {
              const selected = !isCustom && preset.tier === currentTier
              return (
                <Button
                  key={preset.id}
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => onCommitTier(preset)}
                  className={cn(
                    'flex min-h-12 flex-col items-center gap-0.5 whitespace-normal rounded-lg border px-1.5 py-2 text-center',
                    selected
                      ? 'border-primary/30 bg-background text-primary shadow-soft'
                      : 'border-transparent text-muted-foreground hover:bg-background/60 hover:text-foreground'
                  )}
                >
                  <span className={cn('text-xs', selected ? 'font-semibold' : 'font-medium')}>
                    {preset.tier_label}
                  </span>
                  <span className="truncate font-mono text-[10px] font-normal opacity-75">
                    {tierShortSpec(preset.values, autoLabel)}
                  </span>
                </Button>
              )
            })}
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
          {metrics.map((metric) => (
            <div
              key={metric.label}
              className="rounded-xl border border-border/70 bg-background/85 px-3.5 py-2.5 shadow-sm"
            >
              <div className="truncate text-[11px] font-medium text-muted-foreground">{metric.label}</div>
              <div className="mt-1 flex items-baseline gap-1 font-mono text-lg font-semibold tabular-nums text-foreground">
                <span>{metric.value}</span>
                {metric.suffix && (
                  <span className="text-xs font-normal text-muted-foreground">{metric.suffix}</span>
                )}
              </div>
            </div>
          ))}
        </div>

        <div className="flex items-start gap-1.5 text-[11px] leading-5 text-muted-foreground">
          <Sliders className="mt-0.5 size-3.5 shrink-0 text-primary/70" />
          <span>{t('telaConfig.engine.intro')}</span>
        </div>
      </div>
    </section>
  )
}
