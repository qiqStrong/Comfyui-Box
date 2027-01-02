/**
 * Tela 配置页共享的卡片、表头、字段与帮助说明组件。
 */

import { useState } from 'react'
import type { HTMLAttributes, ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { FolderOpen, HelpCircle } from 'lucide-react'
import { Button, Card, Input } from '@/components/ui'
import { cn } from '@/lib/utils'

type Tone = 'brand' | 'success' | 'warning' | 'info' | 'neutral'

const BADGE_TONES: Record<Tone, string> = {
  brand: 'bg-brand/10 text-brand',
  success: 'bg-success/10 text-success',
  warning: 'bg-warning/10 text-warning',
  info: 'bg-info/10 text-info',
  neutral: 'bg-muted text-muted-foreground',
}

const HEADER_TONES: Record<Tone, string> = {
  brand: 'bg-gradient-to-r from-brand/10 via-brand/5 to-transparent',
  success: 'bg-gradient-to-r from-success/10 via-success/5 to-transparent',
  warning: 'bg-gradient-to-r from-warning/10 via-warning/5 to-transparent',
  info: 'bg-gradient-to-r from-info/10 via-info/5 to-transparent',
  neutral: 'bg-gradient-to-r from-muted/70 via-muted/30 to-transparent',
}

const CARD_HEADER_TONES: Record<Tone | 'none', string> = {
  brand: '[&>div:first-child]:bg-gradient-to-r [&>div:first-child]:from-brand/10 [&>div:first-child]:via-brand/5 [&>div:first-child]:to-transparent',
  success: '[&>div:first-child]:bg-gradient-to-r [&>div:first-child]:from-success/10 [&>div:first-child]:via-success/5 [&>div:first-child]:to-transparent',
  warning: '[&>div:first-child]:bg-gradient-to-r [&>div:first-child]:from-warning/10 [&>div:first-child]:via-warning/5 [&>div:first-child]:to-transparent',
  info: '[&>div:first-child]:bg-gradient-to-r [&>div:first-child]:from-info/10 [&>div:first-child]:via-info/5 [&>div:first-child]:to-transparent',
  neutral: '[&>div:first-child]:bg-gradient-to-r [&>div:first-child]:from-muted/70 [&>div:first-child]:via-muted/30 [&>div:first-child]:to-transparent',
  none: '',
}

/** 统一卡片容器：头部柔和语义底建立层次，不再用生硬色条。 */
export function TelaCard({
  tone = 'brand', className, children, ...rest
}: HTMLAttributes<HTMLDivElement> & { tone?: Tone | 'none' }) {
  return (
    <Card
      className={cn(
        'overflow-hidden rounded-xl shadow-soft',
        CARD_HEADER_TONES[tone],
        tone !== 'none' && '[&>div:first-child]:border-b [&>div:first-child]:border-border/60',
        className
      )}
      {...rest}
    >
      {children}
    </Card>
  )
}

/** 卡片标题用的彩色图标底块，替代裸图标以降低视觉噪音。 */
export function TelaIconBadge({ icon, tone = 'brand', className }: {
  icon: ReactNode; tone?: Tone; className?: string
}) {
  return (
    <span className={cn('flex size-9 shrink-0 items-center justify-center rounded-xl', BADGE_TONES[tone], className)}>
      {icon}
    </span>
  )
}

/** 统一卡片头部：标题与简述预留 8px 呼吸感，避免视觉挤压。 */
export function TelaCardHeader({ icon, iconTone = 'brand', title, desc, trailing, className }: {
  icon: ReactNode
  iconTone?: Tone
  title: ReactNode
  desc?: ReactNode
  trailing?: ReactNode
  className?: string
}) {
  return (
    <div className={cn('flex items-start justify-between gap-3 px-5 pb-4 pt-5', className)}>
      <div className="flex min-w-0 items-start gap-3">
        <TelaIconBadge icon={icon} tone={iconTone} />
        <div className="min-w-0 space-y-2">
          <h3 className="text-base font-semibold leading-6 text-foreground">{title}</h3>
          {desc && <p className="text-xs leading-5 text-muted-foreground">{desc}</p>}
        </div>
      </div>
      {trailing && <div className="shrink-0">{trailing}</div>}
    </div>
  )
}

/** 分组头部：语义柔和底 + 序号 + 图标 + 描述，建立阅读顺序而不制造噪音。 */
export function TelaSectionHeader({ index, title, desc, icon, tone = 'brand', trailing }: {
  index?: string
  title: ReactNode
  desc?: ReactNode
  icon: ReactNode
  tone?: Tone
  trailing?: ReactNode
}) {
  return (
    <div className={cn('flex items-start gap-3 border-b border-border/60 px-5 pb-4 pt-5', HEADER_TONES[tone])}>
      <TelaIconBadge icon={icon} tone={tone} />
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          {index && (
            <span className="font-mono text-[11px] font-semibold tracking-wider text-muted-foreground/70">
              {index}
            </span>
          )}
          <h3 className="text-base font-semibold leading-6 text-foreground">{title}</h3>
        </div>
        {desc && <p className="mt-2 text-xs leading-5 text-muted-foreground">{desc}</p>}
      </div>
      {trailing}
    </div>
  )
}

/** 可点击展开的问号按钮：WebView2 原生 title 气泡不稳定，改为显式展开说明。 */
function TelaHelpButton({ text, open, onToggle }: {
  text: string
  open: boolean
  onToggle: () => void
}) {
  return (
    <Button
      type="button"
      variant="ghost"
      size="icon"
      title={text}
      aria-label={text}
      aria-expanded={open}
      onClick={onToggle}
      className={cn(
        'size-5 shrink-0 rounded-full text-muted-foreground/80 hover:bg-muted hover:text-primary',
        open && 'bg-brand/10 text-primary'
      )}
    >
      <HelpCircle className="size-3.5" />
    </Button>
  )
}

/** 点击问号后展开的内联说明，不受卡片 overflow-hidden 裁剪。 */
function HelpNote({ text }: { text: string }) {
  return (
    <div
      role="tooltip"
      className="rounded-lg border border-info/25 bg-info/5 px-3 py-2 text-xs leading-5 text-muted-foreground"
    >
      {text}
    </div>
  )
}

/** 堆叠式字段：标签在上、控件在下，给控件足够宽度与呼吸感；支持标记偏离档位。 */
export function TelaField({ label, hint, modified, children, className }: {
  label: ReactNode
  hint?: string
  modified?: boolean
  children: ReactNode
  className?: string
}) {
  const { t } = useTranslation()
  const [helpOpen, setHelpOpen] = useState(false)
  return (
    <div className={cn('min-w-0 space-y-1.5', className)}>
      <div className="flex min-w-0 items-center gap-1">
        <span className="truncate text-xs font-medium text-muted-foreground">{label}</span>
        {hint && (
          <TelaHelpButton text={hint} open={helpOpen} onToggle={() => setHelpOpen((previous) => !previous)} />
        )}
        {modified && (
          <span className="ml-auto inline-flex shrink-0 items-center gap-1 rounded-full bg-warning/10 px-1.5 py-0.5 text-[10px] font-semibold text-warning">
            <span className="size-1 rounded-full bg-warning" />
            {t('telaConfig.engine.modified')}
          </span>
        )}
      </div>
      {helpOpen && hint && <HelpNote text={hint} />}
      {children}
    </div>
  )
}

interface FieldRowProps {
  label: ReactNode
  hint?: ReactNode
  children: ReactNode
  className?: string
}

export function FieldRow({ label, hint, children, className }: FieldRowProps) {
  return (
    <div className={cn('flex flex-col gap-2 rounded-md border border-border/60 p-3 transition-colors hover:bg-muted/30 md:flex-row md:items-center md:justify-between', className)}>
      <div className="min-w-0 flex-1 space-y-0.5">
        <div className="text-sm font-medium">{label}</div>
        {hint && <div className="text-xs text-muted-foreground">{hint}</div>}
      </div>
      <div className="w-full shrink-0 md:w-[min(320px,55%)]">{children}</div>
    </div>
  )
}

interface PathFieldProps {
  value: string
  onChange: (value: string) => void
  onBrowse: () => void
  placeholder?: string
  disabled?: boolean
}

export function PathField({ value, onChange, onBrowse, placeholder, disabled }: PathFieldProps) {
  const { t } = useTranslation()
  return (
    <div className="flex gap-2">
      <Input
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        disabled={disabled}
        className="min-w-0 flex-1 font-mono text-xs"
      />
      <Button type="button" variant="outline" size="sm" onClick={onBrowse} disabled={disabled} className="h-9 shrink-0">
        <FolderOpen className="size-4" />
        {t('common.browse')}
      </Button>
    </div>
  )
}

interface CompactFieldProps {
  label: ReactNode
  hint?: string
  children: ReactNode
  className?: string
}

/** 紧凑参数行：标签 + 说明图标，右侧固定宽度控件，用于两列网格布局。 */
export function CompactField({ label, hint, children, className }: CompactFieldProps) {
  const [helpOpen, setHelpOpen] = useState(false)
  return (
    <div className={cn('min-w-0 space-y-1.5 rounded-md px-2.5 py-1.5 hover:bg-muted/40', className)}>
      <div className="flex items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-1.5">
          <span className="truncate text-sm text-foreground">{label}</span>
          {hint && (
            <TelaHelpButton text={hint} open={helpOpen} onToggle={() => setHelpOpen((previous) => !previous)} />
          )}
        </div>
        <div className="w-[160px] shrink-0">{children}</div>
      </div>
      {helpOpen && hint && <HelpNote text={hint} />}
    </div>
  )
}
