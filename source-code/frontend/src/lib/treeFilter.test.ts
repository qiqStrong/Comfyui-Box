/**
 * 树形模糊过滤测试
 *
 * 关键语义只有一条容易漏：命中项本身可见还不够，**祖先链**必须一起可见，
 * 否则父级被过滤后子级根本渲染不出来。其余是空查询与扁平化。
 */

import { describe, it, expect } from 'vitest'
import { filterTreeByFuzzy, flattenTree, type TreeFilterNode } from './treeFilter'

const NODES: TreeFilterNode[] = [
  { id: 'aigc', name: 'AIGC工具箱', parentId: null },
  { id: 'video', name: 'AI影视创作', parentId: null },
  { id: 'v2', name: '02-视频', parentId: 'video' },
  { id: 'ltx', name: 'LTX2.5 工作流', parentId: 'v2' },
  { id: 'basic', name: '基础工程', parentId: null }
]

describe('filterTreeByFuzzy', () => {
  it('空查询不过滤', () => {
    const result = filterTreeByFuzzy(NODES, '   ')
    expect(result.visibleIds).toBeNull()
    expect(result.matches.size).toBe(0)
  })

  it('命中深层节点时，祖先链一起进入可见集合', () => {
    const result = filterTreeByFuzzy(NODES, 'ltx')

    expect(result.visibleIds).not.toBeNull()
    expect(result.visibleIds?.has('ltx')).toBe(true)
    expect(result.visibleIds?.has('v2')).toBe(true)
    expect(result.visibleIds?.has('video')).toBe(true)
    expect(result.visibleIds?.has('aigc')).toBe(false)
    expect(result.visibleIds?.has('basic')).toBe(false)
  })

  it('只返回命中项的高亮下标，祖先不算命中', () => {
    const result = filterTreeByFuzzy(NODES, 'ltx')

    expect(result.matches.get('ltx')).toEqual([0, 1, 2])
    expect(result.matches.has('video')).toBe(false)
  })

  it('跳字符命中也能拿到正确下标', () => {
    const result = filterTreeByFuzzy(NODES, 'lt25')
    expect(result.matches.get('ltx')).toEqual([0, 1, 3, 5])
  })

  it('无命中时可见集合为空', () => {
    const result = filterTreeByFuzzy(NODES, 'zzz')
    expect(result.visibleIds?.size).toBe(0)
    expect(result.matches.size).toBe(0)
  })

  it('父级不存在时不会死循环', () => {
    const orphan: TreeFilterNode[] = [{ id: 'x', name: '孤儿节点', parentId: 'ghost' }]
    const result = filterTreeByFuzzy(orphan, '孤儿')

    expect(result.visibleIds?.has('x')).toBe(true)
    expect(result.visibleIds?.has('ghost')).toBe(true)
  })
})

describe('flattenTree', () => {
  it('先序遍历摊平并带上 parentId', () => {
    const tree = [
      { id: 'a', name: 'A', children: [{ id: 'a1', name: 'A1', children: [{ id: 'a1x', name: 'A1X' }] }] },
      { id: 'b', name: 'B' }
    ]

    expect(flattenTree(tree)).toEqual([
      { id: 'a', name: 'A', parentId: null },
      { id: 'a1', name: 'A1', parentId: 'a' },
      { id: 'a1x', name: 'A1X', parentId: 'a1' },
      { id: 'b', name: 'B', parentId: null }
    ])
  })

  it('空树返回空数组', () => {
    expect(flattenTree([])).toEqual([])
  })
})
