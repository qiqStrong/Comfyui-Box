/**
 * 界面外观（字体 / 字号 / 缩放）的统一应用与缓存。
 *
 * 通过根元素 font-size 缩放 rem 体系（Tailwind 间距与字号都是 rem），
 * 通过 --app-font-family 控制全局字体，main.css 的 body 使用该变量。
 */

export interface AppearanceSettings {
  fontFamily?: string
  fontSize?: number
  uiScale?: number
}

export interface ResolvedAppearance {
  fontFamily: string
  fontSize: number
  uiScale: number
}

export interface FontFamilyOption {
  value: string
  labelKey: string
  stack: string
}

export const APPEARANCE_STORAGE_KEY = 'appearance-preference'

export const UI_SCALE_MIN = 0.8
export const UI_SCALE_MAX = 1.3
export const UI_SCALE_STEP = 0.05
export const FONT_SIZE_MIN = 12
export const FONT_SIZE_MAX = 20

export const DEFAULT_APPEARANCE: ResolvedAppearance = {
  fontFamily: 'system',
  fontSize: 16,
  uiScale: 1,
}

const SYSTEM_FONT_STACK =
  "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Roboto', 'Oxygen', 'Ubuntu', 'Cantarell', 'Microsoft YaHei UI', 'Microsoft YaHei', 'PingFang SC', sans-serif"

export const FONT_FAMILY_OPTIONS: FontFamilyOption[] = [
  { value: 'system', labelKey: 'settings.appearanceSettings.fontSystem', stack: SYSTEM_FONT_STACK },
  {
    value: 'yahei',
    labelKey: 'settings.appearanceSettings.fontYahei',
    stack: "'Microsoft YaHei UI', 'Microsoft YaHei', 'PingFang SC', sans-serif",
  },
  {
    value: 'dengxian',
    labelKey: 'settings.appearanceSettings.fontDengxian',
    stack: "'DengXian', '等线', 'Microsoft YaHei', sans-serif",
  },
  {
    value: 'simsun',
    labelKey: 'settings.appearanceSettings.fontSimsun',
    stack: "'SimSun', '宋体', 'NSimSun', serif",
  },
  {
    value: 'mono',
    labelKey: 'settings.appearanceSettings.fontMono',
    stack: "'Cascadia Mono', Consolas, 'Courier New', monospace",
  },
]

function clamp(value: number, min: number, max: number): number {
  if (!Number.isFinite(value)) return min
  return Math.min(max, Math.max(min, value))
}

/**
 * 把字体选项值解析为 CSS font-family；未知值按自定义字体名处理
 */
export function resolveFontFamilyStack(fontFamily: string | undefined): string {
  const preset = FONT_FAMILY_OPTIONS.find((option) => option.value === fontFamily)
  if (preset) return preset.stack
  if (!fontFamily) return SYSTEM_FONT_STACK
  return `'${fontFamily.replace(/'/g, '')}', sans-serif`
}

/**
 * 归一化外观设置，补齐缺省值并夹紧范围
 */
export function normalizeAppearance(settings: AppearanceSettings | undefined): ResolvedAppearance {
  return {
    fontFamily: settings?.fontFamily || DEFAULT_APPEARANCE.fontFamily,
    fontSize: Math.round(
      clamp(settings?.fontSize ?? DEFAULT_APPEARANCE.fontSize, FONT_SIZE_MIN, FONT_SIZE_MAX)
    ),
    uiScale: Number(
      clamp(settings?.uiScale ?? DEFAULT_APPEARANCE.uiScale, UI_SCALE_MIN, UI_SCALE_MAX).toFixed(2)
    ),
  }
}

/**
 * 把外观设置应用到文档根元素并写入 localStorage 缓存（供下次启动首屏使用）
 */
export function applyAppearance(settings: AppearanceSettings | undefined): ResolvedAppearance {
  const resolved = normalizeAppearance(settings)
  if (typeof document !== 'undefined') {
    const root = document.documentElement
    root.style.setProperty('--app-font-family', resolveFontFamilyStack(resolved.fontFamily))
    root.style.fontSize = `${(resolved.fontSize * resolved.uiScale).toFixed(2)}px`
  }
  try {
    localStorage.setItem(APPEARANCE_STORAGE_KEY, JSON.stringify(resolved))
  } catch {
    // 存储不可用时忽略，仅本次会话生效
  }
  return resolved
}

/**
 * 读取上次应用的外观设置（启动首屏同步调用，避免闪动）
 */
export function loadCachedAppearance(): ResolvedAppearance {
  try {
    const raw = localStorage.getItem(APPEARANCE_STORAGE_KEY)
    if (!raw) return { ...DEFAULT_APPEARANCE }
    return normalizeAppearance(JSON.parse(raw) as AppearanceSettings)
  } catch {
    return { ...DEFAULT_APPEARANCE }
  }
}
