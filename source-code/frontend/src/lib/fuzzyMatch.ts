/**
 * 模糊匹配工具
 *
 * 用于目录树一类的"边输边筛"场景：按子序列（subsequence）匹配，
 * 即查询字符必须按顺序出现在目标串中，但不要求连续。
 * 例如 "aigc" 能匹配 "AIGC工具箱"，"xhs" 能匹配 "AI 小红书 图文"。
 *
 * 返回命中的字符下标，供调用方做高亮；下标是原串下标，不是小写化后的。
 */

export interface FuzzyMatchResult {
  /** 是否命中 */
  matched: boolean
  /** 命中的字符下标（升序）。查询为空时为空数组 */
  indices: number[]
}

const NO_MATCH: FuzzyMatchResult = { matched: false, indices: [] }

/**
 * 子序列模糊匹配
 *
 * @param query 用户输入的查询串，前后空白会被忽略，大小写不敏感
 * @param text 被匹配的目标串
 */
export function fuzzyMatch(query: string, text: string): FuzzyMatchResult {
  const needle = query.trim().toLowerCase()
  if (!needle) return { matched: true, indices: [] }
  if (!text) return NO_MATCH

  const haystack = text.toLowerCase()
  const indices: number[] = []
  let cursor = 0

  for (const char of needle) {
    const found = haystack.indexOf(char, cursor)
    if (found === -1) return NO_MATCH
    indices.push(found)
    cursor = found + 1
  }

  return { matched: true, indices }
}

/**
 * 只判断是否命中，不关心高亮位置
 */
export function isFuzzyMatch(query: string, text: string): boolean {
  return fuzzyMatch(query, text).matched
}

/**
 * 把命中下标切成连续区间，便于渲染时合并相邻的 <mark> 片段
 *
 * 例：[0,1,2,5] → [[0,2],[5,5]]
 */
export function toRanges(indices: number[]): Array<[number, number]> {
  if (indices.length === 0) return []

  const ranges: Array<[number, number]> = []
  let start = indices[0]
  let end = indices[0]

  for (let i = 1; i < indices.length; i += 1) {
    const current = indices[i]
    if (current === end + 1) {
      end = current
    } else {
      ranges.push([start, end])
      start = current
      end = current
    }
  }
  ranges.push([start, end])

  return ranges
}
