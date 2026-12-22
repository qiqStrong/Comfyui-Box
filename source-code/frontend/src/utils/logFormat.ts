/**
 * 日志相关格式化工具
 */

/**
 * 把字节数格式化为易读文本（与后端 format_size 保持一致）
 */
export function formatLogSize(sizeBytes: number | undefined | null): string {
  const value = Math.max(0, Number(sizeBytes) || 0)
  const units = ['B', 'KB', 'MB', 'GB']
  let scaled = value
  for (let index = 0; index < units.length; index += 1) {
    const unit = units[index]
    if (scaled < 1024 || unit === 'GB') {
      if (unit === 'B') return `${Math.round(scaled)} ${unit}`
      return `${scaled.toFixed(1)} ${unit}`
    }
    scaled /= 1024
  }
  return `${scaled.toFixed(1)} GB`
}

/** 单文件大小上限的可选项（字节） */
export const MAX_FILE_SIZE_OPTIONS = [
  { value: 10 * 1024 * 1024, label: '10 MB' },
  { value: 50 * 1024 * 1024, label: '50 MB' },
  { value: 100 * 1024 * 1024, label: '100 MB' },
  { value: 200 * 1024 * 1024, label: '200 MB' },
  { value: 500 * 1024 * 1024, label: '500 MB' },
]

/** 清理周期的可选项（小时） */
export const CLEANUP_INTERVAL_OPTIONS = [6, 12, 24, 48, 72]
