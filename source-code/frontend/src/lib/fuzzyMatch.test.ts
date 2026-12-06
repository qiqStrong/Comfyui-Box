/**
 * 模糊匹配工具测试
 *
 * 重点覆盖目录检索的真实用法：连续命中、跳字符命中、大小写、空查询、
 * 以及"字符存在但顺序不对必须判不命中"这一子序列语义。
 */

import { describe, it, expect } from 'vitest'
import { fuzzyMatch, isFuzzyMatch, toRanges } from './fuzzyMatch'

describe('fuzzyMatch', () => {
  it('空查询视为全部命中且无高亮', () => {
    expect(fuzzyMatch('', '任意目录')).toEqual({ matched: true, indices: [] })
    expect(fuzzyMatch('   ', '任意目录')).toEqual({ matched: true, indices: [] })
  })

  it('连续子串命中，返回连续下标', () => {
    expect(fuzzyMatch('AIGC', 'AIGC工具箱')).toEqual({
      matched: true,
      indices: [0, 1, 2, 3]
    })
  })

  it('大小写不敏感', () => {
    expect(fuzzyMatch('ltx', 'LTX2.5')).toEqual({ matched: true, indices: [0, 1, 2] })
  })

  it('跳字符命中，下标不连续', () => {
    expect(fuzzyMatch('lt25', 'LTX2.5')).toEqual({ matched: true, indices: [0, 1, 3, 5] })
  })

  it('中文按字符匹配', () => {
    expect(fuzzyMatch('影视', 'AI影视创作')).toEqual({ matched: true, indices: [2, 3] })
  })

  it('字符顺序不对时判不命中', () => {
    expect(fuzzyMatch('cgia', 'AIGC')).toEqual({ matched: false, indices: [] })
  })

  it('缺字符时判不命中', () => {
    expect(fuzzyMatch('aigcx', 'AIGC工具箱')).toEqual({ matched: false, indices: [] })
  })

  it('目标串为空且查询非空时判不命中', () => {
    expect(fuzzyMatch('a', '')).toEqual({ matched: false, indices: [] })
  })

  it('查询前后空白被忽略', () => {
    expect(fuzzyMatch('  ltx  ', 'LTX2.5').matched).toBe(true)
  })
})

describe('isFuzzyMatch', () => {
  it('与 fuzzyMatch 的 matched 结果一致', () => {
    expect(isFuzzyMatch('moss', 'Moss+模型融合工作流')).toBe(true)
    expect(isFuzzyMatch('mossz', 'Moss+模型融合工作流')).toBe(false)
  })
})

describe('toRanges', () => {
  it('空下标返回空数组', () => {
    expect(toRanges([])).toEqual([])
  })

  it('相邻下标合并为一个区间', () => {
    expect(toRanges([0, 1, 2])).toEqual([[0, 2]])
  })

  it('断开的下标切成多个区间', () => {
    expect(toRanges([0, 1, 2, 5])).toEqual([
      [0, 2],
      [5, 5]
    ])
    expect(toRanges([1, 3, 4, 7])).toEqual([
      [1, 1],
      [3, 4],
      [7, 7]
    ])
  })
})
