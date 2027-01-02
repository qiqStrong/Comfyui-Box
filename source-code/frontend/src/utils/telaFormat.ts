/**
 * Tela 配置页用的体积 / 速度 / 时间格式化工具。
 */

export function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`
  return `${(bytes / 1024 / 1024 / 1024).toFixed(2)} GB`
}

export function formatSpeed(bytesPerSecond: number): string {
  if (!bytesPerSecond || bytesPerSecond <= 0) return '—'
  return `${formatBytes(bytesPerSecond)}/s`
}

export function formatEta(seconds: number | null): string {
  if (seconds === null || seconds === undefined || seconds < 0) return '—'
  if (seconds < 60) return `${Math.round(seconds)}s`
  const minutes = Math.floor(seconds / 60)
  const rest = Math.round(seconds % 60)
  return `${minutes}m ${rest}s`
}

/** 把预算字段格式化为紧凑展示值（auto 走本地化文案，3gb → 3G）。 */
export function formatTelaBudget(value: string, autoLabel: string): string {
  if (!value || value === 'auto') return autoLabel
  return `${value.replace('gb', '').toUpperCase()}G`
}

function parseVersion(value: string): number[] {
  const text = (value || '').trim().replace(/^[vV]/, '')
  if (!text) return [0]
  return text.split('.').map((piece) => {
    const digits = piece.replace(/\D/g, '')
    return digits ? Number(digits) : 0
  })
}

/** 与后端 installer.is_newer_version 保持一致的版本比较。 */
export function isNewerTelaVersion(latest: string, current: string): boolean {
  const latestParts = parseVersion(latest)
  const currentParts = parseVersion(current)
  const length = Math.max(latestParts.length, currentParts.length)
  for (let index = 0; index < length; index += 1) {
    const left = latestParts[index] ?? 0
    const right = currentParts[index] ?? 0
    if (left !== right) return left > right
  }
  return false
}
