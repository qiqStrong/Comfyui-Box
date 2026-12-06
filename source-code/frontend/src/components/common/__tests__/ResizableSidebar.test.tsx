/**
 * 可拖拽侧栏测试
 *
 * 拖拽调宽是本项目侧栏的通用交互约定，这里锁住四条：
 * 1. 右缘把手拖动会改宽度，且受 min/max 约束
 * 2. 宽度写进 localStorage，刷新后保持
 * 3. 双击把手恢复默认宽度
 * 4. 折叠后只留窄条，且不再渲染把手
 *
 * 两个环境前提：
 * - src/test/setup.ts 里的 localStorage 是一组不落盘的 vi.fn()，
 *   这里换成真正的内存实现，否则断言不了持久化。
 * - jsdom 没有 PointerEvent，用 fireEvent.pointerDown/Move/Up 走 React 事件通道。
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { ResizableSidebar } from '../ResizableSidebar'

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string) => key,
    i18n: { language: 'zh-CN' }
  })
}))

const STORAGE_KEY = 'test-panel'

/** 装一个会真正存值的内存 localStorage，替换 setup.ts 里的空壳 */
function installMemoryStorage() {
  const store = new Map<string, string>()
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    writable: true,
    value: {
      getItem: (key: string) => (store.has(key) ? (store.get(key) as string) : null),
      setItem: (key: string, value: string) => {
        store.set(key, String(value))
      },
      removeItem: (key: string) => {
        store.delete(key)
      },
      clear: () => store.clear(),
      key: (index: number) => Array.from(store.keys())[index] ?? null,
      get length() {
        return store.size
      }
    }
  })
  return store
}

function renderSidebar(props: Partial<React.ComponentProps<typeof ResizableSidebar>> = {}) {
  const utils = render(
    <ResizableSidebar storageKey={STORAGE_KEY} defaultWidth={200} minWidth={150} maxWidth={400} {...props}>
      <div>内容</div>
    </ResizableSidebar>
  )
  const aside = utils.container.querySelector('aside') as HTMLElement
  const handle = utils.container.querySelector('[role="separator"]') as HTMLElement
  return { ...utils, aside, handle }
}

function dragHandle(handle: HTMLElement, from: number, to: number) {
  fireEvent.pointerDown(handle, { button: 0, clientX: from })
  fireEvent.pointerMove(window, { clientX: to })
  fireEvent.pointerUp(window, { clientX: to })
}

describe('ResizableSidebar', () => {
  beforeEach(() => {
    installMemoryStorage()
  })

  it('默认宽度来自 defaultWidth', () => {
    const { aside } = renderSidebar()
    expect(aside.style.width).toBe('200px')
  })

  it('拖动右缘把手向右变宽，并写入 localStorage', () => {
    const { aside, handle } = renderSidebar()

    dragHandle(handle, 200, 260)

    expect(aside.style.width).toBe('260px')
    expect(localStorage.getItem(`sidebar-width:${STORAGE_KEY}`)).toBe('260')
  })

  it('拖动时受 maxWidth 约束', () => {
    const { aside, handle } = renderSidebar()

    dragHandle(handle, 200, 900)

    expect(aside.style.width).toBe('400px')
  })

  it('向左拖过头时受 minWidth 约束', () => {
    const { aside, handle } = renderSidebar()

    dragHandle(handle, 200, 0)

    expect(aside.style.width).toBe('150px')
  })

  it('读取已存宽度，超出范围的旧值被夹紧', () => {
    localStorage.setItem(`sidebar-width:${STORAGE_KEY}`, '9999')
    const { aside } = renderSidebar()
    expect(aside.style.width).toBe('400px')
  })

  it('刷新后沿用已存宽度', () => {
    localStorage.setItem(`sidebar-width:${STORAGE_KEY}`, '320')
    const { aside } = renderSidebar()
    expect(aside.style.width).toBe('320px')
  })

  it('双击把手恢复默认宽度', () => {
    const { aside, handle } = renderSidebar()

    dragHandle(handle, 200, 300)
    expect(aside.style.width).toBe('300px')

    fireEvent.doubleClick(handle)
    expect(aside.style.width).toBe('200px')
    expect(localStorage.getItem(`sidebar-width:${STORAGE_KEY}`)).toBe('200')
  })

  it('折叠后只剩窄条且不再渲染把手', () => {
    const { container } = renderSidebar()

    fireEvent.click(screen.getByTitle('common.sidebar.collapse'))

    expect(container.querySelector('[role="separator"]')).toBeNull()
    expect(screen.getByTitle('common.sidebar.expand')).toBeTruthy()
    expect(localStorage.getItem(`sidebar-collapsed:${STORAGE_KEY}`)).toBe('true')
  })

  it('side=right 时向左拖才是变宽', () => {
    const { aside, handle } = renderSidebar({ side: 'right' })

    dragHandle(handle, 600, 540)

    expect(aside.style.width).toBe('260px')
  })
})
