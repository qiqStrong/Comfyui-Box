/**
 * 工作流目录树测试
 *
 * 覆盖三件事：
 * 1. 模糊检索——命中项、命中项的祖先链要一起显示，未命中的兄弟目录必须隐藏
 * 2. 检索态强制展开（否则命中项藏在折叠父级里等于没搜到）
 * 3. 清空检索后回到完整树
 *
 * 滚动与拖拽调宽由容器负责（ScrollArea + ResizableSidebar），
 * 这里只断言树本身的可滚动容器存在，避免把布局细节绑死在测试里。
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { WorkflowSidebar } from '../WorkflowSidebar'
import type { Workflow, WorkflowFolder } from '@/types/workflow'

const storeState = {
  folders: [] as WorkflowFolder[],
  workflows: [] as Workflow[],
  filterType: 'all' as 'all' | 'favorites' | 'folder',
  selectedFolderId: null as string | null,
  setFilterType: vi.fn(),
  setSelectedFolderId: vi.fn()
}

vi.mock('@/stores/useWorkflowStore', () => ({
  useWorkflowStore: () => storeState
}))

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) =>
      options?.query ? `${key}:${String(options.query)}` : key,
    i18n: { language: 'zh-CN' }
  })
}))

const makeFolder = (
  id: string,
  name: string,
  parentId: string | null = null
): WorkflowFolder => ({
  id,
  name,
  parentId,
  createdAt: '2026-01-01T00:00:00Z',
  updatedAt: '2026-01-01T00:00:00Z'
})

const FOLDERS: WorkflowFolder[] = [
  makeFolder('aigc', 'AIGC工具箱'),
  makeFolder('video', 'AI影视创作'),
  makeFolder('nested', '02-视频', 'video'),
  makeFolder('deep', 'LTX2.5 工作流', 'nested'),
  makeFolder('other', '基础工程')
]

function renderSidebar() {
  const callbacks = {
    onCreateFolder: vi.fn(),
    onRenameFolder: vi.fn(),
    onDeleteFolderRequest: vi.fn(),
    onMoveFolder: vi.fn()
  }
  const utils = render(
    <WorkflowSidebar
      dropTargetId={null}
      onCreateFolder={callbacks.onCreateFolder}
      onRenameFolder={callbacks.onRenameFolder}
      onDeleteFolderRequest={callbacks.onDeleteFolderRequest}
      onMoveFolder={callbacks.onMoveFolder}
    />
  )
  return { ...utils, ...callbacks }
}

function getSearchInput() {
  return screen.getByPlaceholderText('workflow.sidebar.searchPlaceholder')
}

describe('WorkflowSidebar 目录模糊检索', () => {
  beforeEach(() => {
    storeState.folders = FOLDERS
    storeState.workflows = []
    storeState.filterType = 'all'
    storeState.selectedFolderId = null
    vi.clearAllMocks()
  })

  it('默认展示根级目录，折叠时不渲染子级', () => {
    renderSidebar()
    expect(screen.getByText('AIGC工具箱')).toBeTruthy()
    expect(screen.getByText('AI影视创作')).toBeTruthy()
    expect(screen.queryByText('02-视频')).toBeNull()
  })

  it('检索命中的深层目录会连同祖先链一起显示', () => {
    const { container } = renderSidebar()
    fireEvent.change(getSearchInput(), { target: { value: 'ltx' } })

    // 命中项
    expect(container.querySelector('[data-folder-id="deep"]')).toBeTruthy()
    // 祖先链必须可见，否则命中项无处挂载
    expect(container.querySelector('[data-folder-id="video"]')).toBeTruthy()
    expect(container.querySelector('[data-folder-id="nested"]')).toBeTruthy()
    // 未命中的兄弟目录被过滤
    expect(container.querySelector('[data-folder-id="aigc"]')).toBeNull()
    expect(container.querySelector('[data-folder-id="other"]')).toBeNull()
  })

  it('跳字符也能命中，并把命中字符高亮成 mark', () => {
    const { container } = renderSidebar()
    fireEvent.change(getSearchInput(), { target: { value: 'lt25' } })

    const node = container.querySelector('[data-folder-id="deep"]')
    const marks = Array.from(node?.querySelectorAll('mark') ?? [])
    expect(marks.map((mark) => mark.textContent).join('')).toBe('LT25')
  })

  it('检索无结果时给出空态提示', () => {
    renderSidebar()
    fireEvent.change(getSearchInput(), { target: { value: 'zzz' } })

    expect(screen.queryByText('AIGC工具箱')).toBeNull()
    expect(screen.getByText('workflow.sidebar.noMatch:zzz')).toBeTruthy()
  })

  it('点清空按钮后恢复完整树', () => {
    renderSidebar()
    fireEvent.change(getSearchInput(), { target: { value: 'zzz' } })
    expect(screen.queryByText('AIGC工具箱')).toBeNull()

    fireEvent.click(screen.getByLabelText('workflow.sidebar.clearSearch'))

    expect(screen.getByText('AIGC工具箱')).toBeTruthy()
    expect(screen.getByText('基础工程')).toBeTruthy()
    expect(screen.queryByText('workflow.sidebar.noMatch:zzz')).toBeNull()
  })

  it('检索框里按 Esc 清空查询', () => {
    renderSidebar()
    const input = getSearchInput()
    fireEvent.change(input, { target: { value: 'zzz' } })
    expect(screen.queryByText('AIGC工具箱')).toBeNull()

    fireEvent.keyDown(input, { key: 'Escape' })

    expect(screen.getByText('AIGC工具箱')).toBeTruthy()
  })

  it('树挂在可滚动容器里，不会把内容撑出侧栏', () => {
    const { container } = renderSidebar()
    const tree = container.querySelector('.overflow-auto')
    expect(tree).toBeTruthy()
    // min-h-0 是 flex 子项能真正出现滚动条的前提
    expect(tree?.className).toContain('min-h-0')
  })
})
