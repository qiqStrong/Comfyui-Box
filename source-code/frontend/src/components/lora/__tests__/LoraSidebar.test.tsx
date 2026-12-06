/**
 * LoRA 文件夹树测试
 *
 * 这个侧栏此前完全没有测试。本轮把它改成与工作流目录树一致的交互
 * （顶部新建 + 树上内联重命名 + 悬停 ⋯ / 右键菜单），锁住：
 * 1. 检索命中深层文件夹时保留祖先
 * 2. 新建 / 重命名 / 删除 真的调到桥接接口
 * 3. 底部不再有「管理分类目录」大按钮，只留齿轮入口
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { LoraSidebar } from '../LoraSidebar'
import type { LoraFolderNode } from '@/services/bridge'

const FOLDERS: LoraFolderNode[] = [
  {
    id: 'char',
    name: '角色模型',
    path: 'E:/models/char',
    children: [
      { id: 'char-cn', name: '国风角色', path: 'E:/models/char/cn', children: [] },
      { id: 'char-jp', name: '日系角色', path: 'E:/models/char/jp', children: [] }
    ]
  },
  { id: 'style', name: '画风模型', path: 'E:/models/style', children: [] }
] as LoraFolderNode[]

vi.mock('@/services/bridge', () => ({
  bridgeService: {
    loraGetFolderStructure: vi.fn(),
    loraGetScanPaths: vi.fn(),
    loraCreateFolder: vi.fn(),
    loraUpdateFolder: vi.fn(),
    loraDeleteFolder: vi.fn()
  }
}))

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn() }
}))

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) =>
      options?.query ? `${key}:${String(options.query)}` : key,
    i18n: { language: 'zh-CN' }
  })
}))

import { bridgeService } from '@/services/bridge'
import { toast } from '@/utils/toast'

function renderSidebar() {
  const onSelectFolder = vi.fn()
  const utils = render(
    <LoraSidebar
      selectedFolder={null}
      onSelectFolder={onSelectFolder}
      onOpenFolderManage={vi.fn()}
    />
  )
  return { ...utils, onSelectFolder }
}

function getSearchInput() {
  return screen.getByPlaceholderText('lora.sidebar.searchPlaceholder')
}

describe('LoraSidebar', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(bridgeService.loraGetFolderStructure).mockResolvedValue({
      success: true,
      folders: FOLDERS
    } as never)
    vi.mocked(bridgeService.loraGetScanPaths).mockResolvedValue({
      success: true,
      paths: [{ id: 'sp-1', path: 'E:/models', name: '模型目录' }]
    } as never)
    vi.mocked(bridgeService.loraCreateFolder).mockResolvedValue({ success: true } as never)
    vi.mocked(bridgeService.loraUpdateFolder).mockResolvedValue({ success: true } as never)
    vi.mocked(bridgeService.loraDeleteFolder).mockResolvedValue({ success: true } as never)
  })

  it('加载后展示文件夹，首层默认展开', async () => {
    const { container } = renderSidebar()

    await waitFor(() => expect(container.querySelector('[data-folder-id="char"]')).toBeTruthy())
    expect(container.querySelector('[data-folder-id="char-cn"]')).toBeTruthy()
    expect(container.querySelector('[data-folder-id="style"]')).toBeTruthy()
  })

  it('检索命中深层文件夹时连同祖先一起显示', async () => {
    const { container } = renderSidebar()
    await waitFor(() => expect(container.querySelector('[data-folder-id="char"]')).toBeTruthy())

    fireEvent.change(getSearchInput(), { target: { value: '国风' } })

    expect(container.querySelector('[data-folder-id="char-cn"]')).toBeTruthy()
    expect(container.querySelector('[data-folder-id="char"]')).toBeTruthy()
    expect(container.querySelector('[data-folder-id="style"]')).toBeNull()
  })

  it('检索无结果时给提示', async () => {
    renderSidebar()
    await waitFor(() => expect(getSearchInput()).toBeTruthy())

    fireEvent.change(getSearchInput(), { target: { value: 'zzz' } })

    expect(screen.getByText('lora.sidebar.noMatch:zzz')).toBeTruthy()
  })

  it('虚拟项「全部模型 / 未分类」检索时保留', async () => {
    const { container } = renderSidebar()
    await waitFor(() => expect(container.querySelector('[data-folder-id="char"]')).toBeTruthy())

    fireEvent.change(getSearchInput(), { target: { value: 'zzz' } })

    expect(container.querySelector('[data-folder-id="uncategorized"]')).toBeTruthy()
  })

  it('顶部是「新建文件夹」入口，底部不再有「管理分类目录」大按钮', async () => {
    renderSidebar()
    await waitFor(() => expect(getSearchInput()).toBeTruthy())

    expect(screen.getByText('lora.folder.newRoot')).toBeTruthy()
    // 齿轮入口保留（里面还有同步文件夹结构），但不再是大按钮文案
    expect(screen.getByLabelText('lora.sidebar.manageFolders')).toBeTruthy()
    expect(screen.queryByText('lora.sidebar.manageFolders')).toBeNull()
  })

  it('新建顶级文件夹会调用桥接接口并带上扫描路径', async () => {
    renderSidebar()
    await waitFor(() => expect(screen.getByText('lora.folder.newRoot')).toBeTruthy())

    fireEvent.click(screen.getByText('lora.folder.newRoot'))
    const input = screen.getByPlaceholderText('lora.folder.namePlaceholder')
    fireEvent.change(input, { target: { value: '新分组' } })
    fireEvent.keyDown(input, { key: 'Enter' })

    await waitFor(() =>
      expect(bridgeService.loraCreateFolder).toHaveBeenCalledWith('sp-1', '新分组', undefined)
    )
  })

  it('重命名会调用桥接接口', async () => {
    const { container } = renderSidebar()
    await waitFor(() => expect(container.querySelector('[data-folder-id="style"]')).toBeTruthy())

    fireEvent.contextMenu(container.querySelector('[data-folder-id="style"]') as HTMLElement)
    fireEvent.click(screen.getByText('lora.folder.rename'))

    const input = screen.getByDisplayValue('画风模型')
    fireEvent.change(input, { target: { value: '画风' } })
    fireEvent.keyDown(input, { key: 'Enter' })

    await waitFor(() =>
      expect(bridgeService.loraUpdateFolder).toHaveBeenCalledWith('style', '画风')
    )
  })

  it('删除需要确认，确认后才调用桥接接口', async () => {
    const { container } = renderSidebar()
    await waitFor(() => expect(container.querySelector('[data-folder-id="style"]')).toBeTruthy())

    fireEvent.contextMenu(container.querySelector('[data-folder-id="style"]') as HTMLElement)
    fireEvent.click(screen.getByText('lora.folder.delete'))

    // 弹确认框，此时还没删
    expect(bridgeService.loraDeleteFolder).not.toHaveBeenCalled()

    fireEvent.click(screen.getByText('common.confirm'))

    await waitFor(() => expect(bridgeService.loraDeleteFolder).toHaveBeenCalledWith('style'))
  })

  it('没有扫描路径时新建给出提示而不是静默失败', async () => {
    vi.mocked(bridgeService.loraGetScanPaths).mockResolvedValue({
      success: true,
      paths: []
    } as never)

    renderSidebar()
    await waitFor(() => expect(screen.getByText('lora.folder.newRoot')).toBeTruthy())

    fireEvent.click(screen.getByText('lora.folder.newRoot'))

    expect(toast.error).toHaveBeenCalledWith('lora.folder.noScanPath')
    expect(bridgeService.loraCreateFolder).not.toHaveBeenCalled()
  })
})
