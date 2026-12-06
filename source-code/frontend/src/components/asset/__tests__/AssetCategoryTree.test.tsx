/**
 * 资产库分类树检索测试
 *
 * 这个侧栏此前只有拖拽/菜单逻辑，没有检索。接入统一外壳后锁住：
 * 命中深层分类保留祖先、虚拟项（全部/收藏/未分类）始终保留、无匹配给提示。
 */

import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { AssetCategoryTree } from '../AssetCategoryTree'
import type { AssetCategory } from '@/mocks/asset'

const CATEGORIES = [
  { id: 'portrait', name: '人像', parentId: null },
  { id: 'portrait-cn', name: '国风人像', parentId: 'portrait' },
  { id: 'scene', name: '风景', parentId: null }
] as unknown as AssetCategory[]

const storeState = {
  assets: [],
  categories: CATEGORIES,
  selectedCategoryId: 'all',
  setSelectedCategoryId: vi.fn()
}

vi.mock('@/stores/useAssetStore', () => {
  const hook = () => storeState
  hook.getState = () => storeState
  return { useAssetStore: hook }
})

vi.mock('../AssetDragContext', () => ({
  useAssetDragContext: () => null
}))

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) =>
      options?.query ? `${key}:${String(options.query)}` : key,
    i18n: { language: 'zh-CN' }
  })
}))

function renderTree() {
  return render(
    <AssetCategoryTree
      onCreateCategory={vi.fn()}
      onRenameCategory={vi.fn()}
      onMoveCategory={vi.fn()}
      onDeleteCategoryRequest={vi.fn()}
    />
  )
}

describe('AssetCategoryTree 分类检索', () => {
  it('默认展示全部虚拟项与分类', () => {
    const { container } = renderTree()

    expect(container.querySelector('[data-category-id="all"]')).toBeTruthy()
    expect(container.querySelector('[data-category-id="favorites"]')).toBeTruthy()
    expect(container.querySelector('[data-category-id="uncategorized"]')).toBeTruthy()
    expect(container.querySelector('[data-category-id="portrait"]')).toBeTruthy()
    expect(container.querySelector('[data-category-id="scene"]')).toBeTruthy()
  })

  it('检索命中子分类时保留祖先、过滤无关分类', () => {
    const { container } = renderTree()
    fireEvent.change(screen.getByPlaceholderText('asset.category.searchPlaceholder'), {
      target: { value: '国风' }
    })

    expect(container.querySelector('[data-category-id="portrait-cn"]')).toBeTruthy()
    expect(container.querySelector('[data-category-id="portrait"]')).toBeTruthy()
    expect(container.querySelector('[data-category-id="scene"]')).toBeNull()
  })

  it('检索时虚拟项仍然保留', () => {
    const { container } = renderTree()
    fireEvent.change(screen.getByPlaceholderText('asset.category.searchPlaceholder'), {
      target: { value: '国风' }
    })

    expect(container.querySelector('[data-category-id="all"]')).toBeTruthy()
    expect(container.querySelector('[data-category-id="uncategorized"]')).toBeTruthy()
  })

  it('无匹配时给提示', () => {
    renderTree()
    fireEvent.change(screen.getByPlaceholderText('asset.category.searchPlaceholder'), {
      target: { value: 'zzz' }
    })

    expect(screen.getByText('asset.category.noMatch:zzz')).toBeTruthy()
  })
})
