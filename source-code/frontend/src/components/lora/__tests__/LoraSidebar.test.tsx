/**
 * LoRA 文件夹树测试
 *
 * 这个侧栏原来完全没有测试，本次接入了统一外壳（SidebarShell），
 * 至少锁住三件事：默认展开首层、检索能筛到深层文件夹并保留祖先、无匹配给提示。
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { LoraSidebar } from '../LoraSidebar'
import type { LoraFolderNode } from '@/services/bridge'

const FOLDERS: LoraFolderNode[] = [
  {
    id: 'char',
    name: '角色模型',
    children: [
      { id: 'char-cn', name: '国风角色', children: [] },
      { id: 'char-jp', name: '日系角色', children: [] }
    ]
  },
  { id: 'style', name: '画风模型', children: [] }
] as LoraFolderNode[]

vi.mock('@/services/bridge', () => ({
  bridgeService: {
    loraGetFolderStructure: vi.fn()
  }
}))

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) =>
      options?.query ? `${key}:${String(options.query)}` : key,
    i18n: { language: 'zh-CN' }
  })
}))

import { bridgeService } from '@/services/bridge'

function renderSidebar() {
  return render(
    <LoraSidebar selectedFolder={null} onSelectFolder={vi.fn()} onOpenFolderManage={vi.fn()} />
  )
}

describe('LoraSidebar', () => {
  beforeEach(() => {
    vi.mocked(bridgeService.loraGetFolderStructure).mockResolvedValue({
      success: true,
      folders: FOLDERS
    } as never)
  })

  it('加载后展示文件夹，首层默认展开', async () => {
    const { container } = renderSidebar()

    await waitFor(() => expect(container.querySelector('[data-folder-id="char"]')).toBeTruthy())
    // 首层展开后子文件夹可见
    expect(container.querySelector('[data-folder-id="char-cn"]')).toBeTruthy()
    expect(container.querySelector('[data-folder-id="style"]')).toBeTruthy()
  })

  it('检索命中深层文件夹时连同祖先一起显示', async () => {
    const { container } = renderSidebar()
    await waitFor(() => expect(container.querySelector('[data-folder-id="char"]')).toBeTruthy())

    fireEvent.change(screen.getByPlaceholderText('lora.sidebar.searchPlaceholder'), {
      target: { value: '国风' }
    })

    expect(container.querySelector('[data-folder-id="char-cn"]')).toBeTruthy()
    expect(container.querySelector('[data-folder-id="char"]')).toBeTruthy()
    expect(container.querySelector('[data-folder-id="style"]')).toBeNull()
  })

  it('检索无结果时给提示', async () => {
    renderSidebar()
    await waitFor(() =>
      expect(screen.getByPlaceholderText('lora.sidebar.searchPlaceholder')).toBeTruthy()
    )

    fireEvent.change(screen.getByPlaceholderText('lora.sidebar.searchPlaceholder'), {
      target: { value: 'zzz' }
    })

    expect(screen.getByText('lora.sidebar.noMatch:zzz')).toBeTruthy()
  })

  it('虚拟项「全部模型 / 未分类」检索时保留', async () => {
    const { container } = renderSidebar()
    await waitFor(() => expect(container.querySelector('[data-folder-id="char"]')).toBeTruthy())

    fireEvent.change(screen.getByPlaceholderText('lora.sidebar.searchPlaceholder'), {
      target: { value: 'zzz' }
    })

    expect(container.querySelector('[data-folder-id="uncategorized"]')).toBeTruthy()
  })
})
