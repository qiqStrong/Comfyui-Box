/**
 * 提示词分类树检索测试
 *
 * 重点：
 * 1. 命中项连同祖先链可见，未命中的兄弟分类隐藏
 * 2. 虚拟项（全部 / 收藏）是导航入口，检索时不能被过滤掉
 * 3. 无结果时给空态，清空后恢复完整树
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { PromptCategoryTree } from '../PromptCategoryTree'
import type { PromptCategory } from '@/stores/usePromptStore'

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) =>
      options?.query ? `${key}:${String(options.query)}` : key,
    i18n: { language: 'zh-CN' }
  })
}))

vi.mock('../PromptDragContext', () => ({
  useDragContext: () => ({
    dropTargetId: null,
    setDropTarget: vi.fn(),
    startDrag: vi.fn(),
    endDrag: vi.fn(),
    drag: null
  })
}))

const makeCategory = (
  id: string,
  name: string,
  overrides: Partial<PromptCategory> = {}
): PromptCategory =>
  ({
    id,
    name,
    icon: 'folder',
    isSystem: false,
    children: [],
    ...overrides
  }) as PromptCategory

const CATEGORIES: PromptCategory[] = [
  makeCategory('all', '全部', { isSystem: true, icon: 'layers' }),
  makeCategory('favorites', '收藏', { isSystem: true, icon: 'star' }),
  makeCategory('aigc', 'AIGC工具箱'),
  makeCategory('video', 'AI影视创作', {
    children: [
      makeCategory('video-02', '02-视频', {
        children: [makeCategory('ltx', 'LTX2.5 工作流')]
      })
    ]
  }),
  makeCategory('basic', '基础工程')
]

function renderTree() {
  const callbacks = {
    onSelectCategory: vi.fn(),
    onCreateCategory: vi.fn(),
    onRenameCategory: vi.fn(),
    onDeleteCategory: vi.fn(),
    onCreatePromptInCategory: vi.fn(),
    onMoveCategory: vi.fn()
  }
  const utils = render(
    <PromptCategoryTree
      categories={CATEGORIES}
      selectedCategoryId="all"
      {...callbacks}
    />
  )
  return { ...utils, ...callbacks }
}

function getSearchInput() {
  return screen.getByPlaceholderText('prompt.category.searchPlaceholder')
}

describe('PromptCategoryTree 分类模糊检索', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('默认展示全部分类', () => {
    renderTree()
    expect(screen.getByText('AIGC工具箱')).toBeTruthy()
    expect(screen.getByText('AI影视创作')).toBeTruthy()
    expect(screen.getByText('基础工程')).toBeTruthy()
    expect(screen.getByText('LTX2.5 工作流')).toBeTruthy()
  })

  it('命中深层分类时连同祖先链一起显示', () => {
    const { container } = renderTree()
    fireEvent.change(getSearchInput(), { target: { value: 'ltx' } })

    expect(container.querySelector('[data-category-id="ltx"]')).toBeTruthy()
    expect(container.querySelector('[data-category-id="video"]')).toBeTruthy()
    expect(container.querySelector('[data-category-id="video-02"]')).toBeTruthy()
    expect(container.querySelector('[data-category-id="aigc"]')).toBeNull()
    expect(container.querySelector('[data-category-id="basic"]')).toBeNull()
  })

  it('虚拟项「全部 / 收藏」检索时始终保留', () => {
    const { container } = renderTree()
    fireEvent.change(getSearchInput(), { target: { value: 'ltx' } })

    expect(container.querySelector('[data-category-id="all"]')).toBeTruthy()
    expect(container.querySelector('[data-category-id="favorites"]')).toBeTruthy()
  })

  it('命中字符高亮成 mark', () => {
    const { container } = renderTree()
    fireEvent.change(getSearchInput(), { target: { value: 'lt25' } })

    const node = container.querySelector('[data-category-id="ltx"]')
    const marks = Array.from(node?.querySelectorAll('mark') ?? [])
    expect(marks.map((mark) => mark.textContent).join('')).toBe('LT25')
  })

  it('无结果时给空态提示', () => {
    renderTree()
    fireEvent.change(getSearchInput(), { target: { value: 'zzz' } })

    expect(screen.queryByText('AIGC工具箱')).toBeNull()
    expect(screen.getByText('prompt.category.noMatch:zzz')).toBeTruthy()
  })

  it('清空检索后恢复完整树', () => {
    const { container } = renderTree()
    fireEvent.change(getSearchInput(), { target: { value: 'zzz' } })
    expect(container.querySelector('[data-category-id="aigc"]')).toBeNull()

    fireEvent.click(screen.getByLabelText('prompt.category.clearSearch'))

    expect(container.querySelector('[data-category-id="aigc"]')).toBeTruthy()
    expect(container.querySelector('[data-category-id="basic"]')).toBeTruthy()
    expect(screen.queryByText('prompt.category.noMatch:zzz')).toBeNull()
  })

  it('树挂在可滚动容器里，不会把内容撑出侧栏', () => {
    const { container } = renderTree()
    const tree = container.querySelector('.overflow-auto')
    expect(tree).toBeTruthy()
    expect(tree?.className).toContain('min-h-0')
  })
})
