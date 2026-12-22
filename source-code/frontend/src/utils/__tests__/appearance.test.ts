/**
 * 界面外观工具单测：字体栈解析、范围夹紧、根元素应用与缓存
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import {
  APPEARANCE_STORAGE_KEY,
  DEFAULT_APPEARANCE,
  applyAppearance,
  loadCachedAppearance,
  normalizeAppearance,
  resolveFontFamilyStack,
} from '../appearance'

function installMemoryStorage() {
  const store = new Map<string, string>()
  const storage = {
    getItem: vi.fn((key: string) => store.get(key) ?? null),
    setItem: vi.fn((key: string, value: string) => {
      store.set(key, String(value))
    }),
    removeItem: vi.fn((key: string) => {
      store.delete(key)
    }),
    clear: vi.fn(() => store.clear()),
  }
  Object.defineProperty(globalThis, 'localStorage', {
    value: storage,
    configurable: true,
    writable: true,
  })
  return storage
}

describe('appearance 工具', () => {
  beforeEach(() => {
    installMemoryStorage()
    document.documentElement.removeAttribute('style')
  })

  it('normalizeAppearance 补齐缺省值并夹紧范围', () => {
    expect(normalizeAppearance(undefined)).toEqual(DEFAULT_APPEARANCE)
    expect(
      normalizeAppearance({ fontFamily: 'yahei', fontSize: 99, uiScale: 9 })
    ).toEqual({ fontFamily: 'yahei', fontSize: 20, uiScale: 1.3 })
    expect(
      normalizeAppearance({ fontFamily: '', fontSize: 1, uiScale: 0.1 })
    ).toEqual({ fontFamily: 'system', fontSize: 12, uiScale: 0.8 })
  })

  it('resolveFontFamilyStack 支持预设与自定义字体', () => {
    expect(resolveFontFamilyStack('mono')).toContain('monospace')
    expect(resolveFontFamilyStack('yahei')).toContain('Microsoft YaHei')
    expect(resolveFontFamilyStack('Comic Sans MS')).toBe("'Comic Sans MS', sans-serif")
    expect(resolveFontFamilyStack(undefined)).toContain('sans-serif')
  })

  it('applyAppearance 写入根元素样式与缓存', () => {
    applyAppearance({ fontFamily: 'mono', fontSize: 18, uiScale: 1.1 })

    const root = document.documentElement
    expect(root.style.getPropertyValue('--app-font-family')).toContain('monospace')
    // 18 * 1.1 = 19.8px
    expect(parseFloat(root.style.fontSize)).toBeCloseTo(19.8, 2)

    const cached = JSON.parse(localStorage.getItem(APPEARANCE_STORAGE_KEY) || '{}')
    expect(cached).toEqual({ fontFamily: 'mono', fontSize: 18, uiScale: 1.1 })
  })

  it('loadCachedAppearance 读取缓存并在损坏时回退默认值', () => {
    applyAppearance({ fontFamily: 'simsun', fontSize: 14, uiScale: 1 })
    expect(loadCachedAppearance()).toEqual({ fontFamily: 'simsun', fontSize: 14, uiScale: 1 })

    localStorage.setItem(APPEARANCE_STORAGE_KEY, '{broken')
    expect(loadCachedAppearance()).toEqual(DEFAULT_APPEARANCE)
  })
})
