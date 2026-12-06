/**
 * 侧栏统一外壳
 *
 * 目录树 / 分类树 / 话题列表 / LoRA 文件夹树都用它，**不要再各自拼 ResizableSidebar +
 * 搜索框 + ScrollArea**。以前每个页面各写一份，结果是同一个缺陷（宽度写死、缺 min-h-0、
 * 没有检索）在四个页面各出现一次，改一次就要改四遍。
 *
 * 这一层负责：
 * - 拖右缘调宽、双击复位、折叠（交给 ResizableSidebar，宽度写 localStorage）
 * - 顶部模糊检索框，输入即筛
 * - 滚动容器（`min-h-0` 不能少，否则 flex 子项撑不回去、滚动条永远不出现）
 * - 无匹配提示
 * - 把「哪些节点该显示 / 命中字符在哪」通过 render prop 交给调用方
 *
 * 调用方只负责渲染自己的列表项（图标、计数、右键菜单、拖拽都在各自的 render 里）。
 */

import { forwardRef, useImperativeHandle, useMemo, useState, type ReactNode } from 'react'
import { ResizableSidebar } from './ResizableSidebar'
import { SidebarSearchInput } from './SidebarSearchInput'
import { ScrollArea } from '@/components/ui/scroll-area'
import { filterTreeByFuzzy, type TreeFilterNode } from '@/lib/treeFilter'
import { cn } from '@/lib/utils'

export interface SidebarFilter {
  /** 当前检索词（已 trim） */
  query: string
  /** 是否处于检索态 */
  isFiltering: boolean
  /** 该节点当前是否应渲染：检索时命中项及其祖先为 true；未检索时恒为 true */
  isVisible: (id: string) => boolean
  /** 该节点的命中字符下标，供 HighlightedText 高亮 */
  matchIndices: (id: string) => number[]
  /** 清空检索（新建节点前调用，避免输入框落在被过滤掉的层级里） */
  clearSearch: () => void
}

export interface SidebarShellHandle {
  clearSearch: () => void
}

interface SidebarShellProps {
  /** localStorage 命名空间，每个页面唯一 */
  storageKey: string
  defaultWidth?: number
  minWidth?: number
  maxWidth?: number
  className?: string
  searchPlaceholder: string
  clearSearchLabel: string
  /** 检索无结果时追加在列表下方的提示文案 */
  noMatchText?: (query: string) => string
  /** 侧栏标题，渲染在检索框上方 */
  title?: ReactNode
  /** 检索框下方的固定内容（新建按钮等） */
  header?: ReactNode
  /** 列表底部的固定内容（如"管理文件夹"） */
  footer?: ReactNode
  /** 参与检索的节点，嵌套结构请先 flattenTree() */
  nodes: TreeFilterNode[]
  children: (filter: SidebarFilter) => ReactNode
}

export const SidebarShell = forwardRef<SidebarShellHandle, SidebarShellProps>(function SidebarShell({
  storageKey,
  defaultWidth,
  minWidth,
  maxWidth,
  className,
  searchPlaceholder,
  clearSearchLabel,
  noMatchText,
  title,
  header,
  footer,
  nodes,
  children
}, ref) {
  const [searchQuery, setSearchQuery] = useState('')
  const query = searchQuery.trim()

  const clearSearch = () => setSearchQuery('')
  useImperativeHandle(ref, () => ({ clearSearch }), [])

  const { matches, visibleIds } = useMemo(
    () => filterTreeByFuzzy(nodes, query),
    [nodes, query]
  )

  const filter: SidebarFilter = {
    query,
    isFiltering: query.length > 0,
    isVisible: (id) => !visibleIds || visibleIds.has(id),
    matchIndices: (id) => matches.get(id) ?? [],
    clearSearch
  }

  const showNoMatch = filter.isFiltering && !!visibleIds && visibleIds.size === 0

  return (
    <ResizableSidebar
      storageKey={storageKey}
      defaultWidth={defaultWidth}
      minWidth={minWidth}
      maxWidth={maxWidth}
      className={className}
    >
      <div className="flex size-full min-h-0 flex-col bg-surface">
        <div className="shrink-0 space-y-1 px-3 pb-1 pt-3">
          {title && (
            <h3 className="px-1 text-sm font-semibold text-content-primary">{title}</h3>
          )}
          <SidebarSearchInput
            value={searchQuery}
            onChange={setSearchQuery}
            placeholder={searchPlaceholder}
            clearLabel={clearSearchLabel}
          />
          {header}
        </div>

        <ScrollArea className={cn('min-h-0 flex-1 px-3 pb-3')}>
          {children(filter)}

          {showNoMatch && noMatchText && (
            <p className="px-3 py-6 text-center text-xs text-muted-foreground">
              {noMatchText(query)}
            </p>
          )}
        </ScrollArea>

        {footer && <div className="shrink-0 border-t border-border-subtle p-3">{footer}</div>}
      </div>
    </ResizableSidebar>
  )
})
