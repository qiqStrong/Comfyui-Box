/**
 * 模糊高亮片段
 *
 * 把 `fuzzyMatch` 返回的命中下标渲染成 <mark>，未命中位置保持原样。
 * 目录树、分类树、话题列表共用，避免每个列表各写一份切片逻辑。
 */

import { toRanges } from '@/lib/fuzzyMatch'

interface HighlightedTextProps {
  text: string
  /** 命中字符下标（升序）；为空时原样输出 */
  indices: number[]
}

export function HighlightedText({ text, indices }: HighlightedTextProps) {
  if (indices.length === 0) return <>{text}</>

  const parts: React.ReactNode[] = []
  let cursor = 0

  toRanges(indices).forEach(([start, end], rangeIndex) => {
    if (start > cursor) parts.push(text.slice(cursor, start))
    parts.push(
      <mark key={`mark-${rangeIndex}`} className="rounded-sm bg-primary/25 px-px text-primary">
        {text.slice(start, end + 1)}
      </mark>
    )
    cursor = end + 1
  })

  if (cursor < text.length) parts.push(text.slice(cursor))

  return <>{parts}</>
}
