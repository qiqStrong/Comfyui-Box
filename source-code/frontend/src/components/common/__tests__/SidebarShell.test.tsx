/**
 * 侧栏统一外壳测试
 *
 * 这个组件是四个侧栏（工作流 / 提示词 / AI / LoRA / 资产库）的公共底座，
 * 它挂了就是全线挂，所以单独锁行为：
 * 1. 检索框输入 → isVisible / matchIndices 正确
 * 2. 无匹配 → 显示提示；有匹配 → 不显示
 * 3. clearSearch 能通过 ref 从外部触发（新建节点前要用）
 * 4. 滚动容器带 min-h-0（否则 flex 子项撑不回去，滚动条永远不出现）
 */

import { createRef } from 'react'
import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent, act } from '@testing-library/react'
import { SidebarShell, type SidebarFilter, type SidebarShellHandle } from '../SidebarShell'

vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key: string) => key, i18n: { language: 'zh-CN' } })
}))

const NODES = [
  { id: 'a', name: 'AIGC工具箱', parentId: null },
  { id: 'b', name: 'AI影视创作', parentId: null },
  { id: 'b1', name: 'LTX2.5 工作流', parentId: 'b' }
]

function renderShell(overrides: { noMatchText?: (q: string) => string } = {}) {
  const ref = createRef<SidebarShellHandle>()
  let lastFilter: SidebarFilter | null = null

  const utils = render(
    <SidebarShell
      ref={ref}
      storageKey="test-shell"
      searchPlaceholder="搜索"
      clearSearchLabel="清空"
      noMatchText={overrides.noMatchText}
      nodes={NODES}
    >
      {(filter) => {
        lastFilter = filter
        return (
          <ul>
            {NODES.filter((node) => filter.isVisible(node.id)).map((node) => (
              <li key={node.id} data-node-id={node.id}>
                {node.name}
                <span data-marks={filter.matchIndices(node.id).join(',')} />
              </li>
            ))}
          </ul>
        )
      }}
    </SidebarShell>
  )

  return { ...utils, ref, getFilter: () => lastFilter as SidebarFilter }
}

describe('SidebarShell', () => {
  it('渲染检索框并默认展示全部节点', () => {
    const { container } = renderShell()
    expect(screen.getByPlaceholderText('搜索')).toBeTruthy()
    expect(container.querySelectorAll('[data-node-id]')).toHaveLength(3)
  })

  it('输入检索后只保留命中项与其祖先', () => {
    const { container } = renderShell()
    fireEvent.change(screen.getByPlaceholderText('搜索'), { target: { value: 'ltx' } })

    expect(container.querySelector('[data-node-id="b1"]')).toBeTruthy()
    expect(container.querySelector('[data-node-id="b"]')).toBeTruthy()
    expect(container.querySelector('[data-node-id="a"]')).toBeNull()
  })

  it('matchIndices 只给命中项，祖先为空', () => {
    const { getFilter } = renderShell()
    fireEvent.change(screen.getByPlaceholderText('搜索'), { target: { value: 'ltx' } })

    expect(getFilter().matchIndices('b1')).toEqual([0, 1, 2])
    expect(getFilter().matchIndices('b')).toEqual([])
  })

  it('无匹配时显示提示，有匹配时不显示', () => {
    const { container } = renderShell({ noMatchText: (q) => `没有匹配「${q}」的条目` })
    const input = screen.getByPlaceholderText('搜索')

    fireEvent.change(input, { target: { value: 'zzz' } })
    expect(screen.getByText('没有匹配「zzz」的条目')).toBeTruthy()

    fireEvent.change(input, { target: { value: 'ltx' } })
    expect(container.textContent).not.toContain('没有匹配')
  })

  it('通过 ref 可以清空检索', () => {
    const { ref, container } = renderShell()
    fireEvent.change(screen.getByPlaceholderText('搜索'), { target: { value: 'zzz' } })
    expect(container.querySelectorAll('[data-node-id]')).toHaveLength(0)

    act(() => ref.current?.clearSearch())

    expect(container.querySelectorAll('[data-node-id]')).toHaveLength(3)
  })

  it('滚动容器带 min-h-0，保证能出现滚动条', () => {
    const { container } = renderShell()
    const scroll = container.querySelector('.overflow-auto')
    expect(scroll?.className).toContain('min-h-0')
  })
})
