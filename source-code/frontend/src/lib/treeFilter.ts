/**
 * 树形结构的模糊过滤
 *
 * 目录树、分类树、话题列表都用同一套"边输边筛"语义，所以抽在这里：
 * - 命中项自己可见
 * - 命中项的**所有祖先**也必须可见，否则父级被过滤后子级根本渲染不出来
 * - 返回命中字符下标，供调用方做高亮
 *
 * 扁平列表和嵌套树都能用：调用方先把嵌套结构摊平成 `{ id, name, parentId }` 列表。
 */

import { fuzzyMatch } from './fuzzyMatch'

export interface TreeFilterNode {
  id: string
  name: string
  /** 顶级节点传 null */
  parentId: string | null
}

export interface TreeFilterResult {
  /** 命中项 → 命中字符下标 */
  matches: Map<string, number[]>
  /** 允许渲染的 id 集合；查询为空时为 null，表示不过滤 */
  visibleIds: Set<string> | null
}

const EMPTY_RESULT: TreeFilterResult = { matches: new Map(), visibleIds: null }

/**
 * 按模糊查询过滤树节点
 *
 * @param nodes 已摊平的节点列表
 * @param query 用户输入，前后空白会被忽略；为空时不过滤
 */
export function filterTreeByFuzzy(nodes: TreeFilterNode[], query: string): TreeFilterResult {
  const trimmed = query.trim()
  if (!trimmed) return EMPTY_RESULT

  const matches = new Map<string, number[]>()
  const visibleIds = new Set<string>()
  const parentById = new Map<string, string | null>()
  nodes.forEach((node) => parentById.set(node.id, node.parentId))

  for (const node of nodes) {
    const result = fuzzyMatch(trimmed, node.name)
    if (!result.matched) continue

    matches.set(node.id, result.indices)
    visibleIds.add(node.id)

    let ancestorId = node.parentId
    while (ancestorId && !visibleIds.has(ancestorId)) {
      visibleIds.add(ancestorId)
      ancestorId = parentById.get(ancestorId) ?? null
    }
  }

  return { matches, visibleIds }
}

/**
 * 把嵌套树摊平成带 parentId 的列表（先序遍历，保持原始顺序）
 */
export function flattenTree<T extends { id: string; name: string; children?: T[] }>(
  tree: T[],
  parentId: string | null = null
): TreeFilterNode[] {
  const flat: TreeFilterNode[] = []

  for (const node of tree) {
    flat.push({ id: node.id, name: node.name, parentId })
    if (node.children?.length) {
      flat.push(...flattenTree(node.children, node.id))
    }
  }

  return flat
}
