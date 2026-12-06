/**
 * chunk 加载失败自愈测试
 *
 * 锁两条：旧哈希 chunk 404 时自动刷新一次；刚刷过又失败时不刷新，
 * 否则文件真的缺失会陷入刷新死循环。
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { installChunkReloadGuard } from './chunkReloadGuard'

function createHarness() {
  const listeners = new Map<string, (event: Event) => void>()
  const target = {
    addEventListener: (type: string, listener: (event: Event) => void) => {
      listeners.set(type, listener)
    },
    location: { reload: vi.fn() }
  }

  const store = new Map<string, string>()
  const storage = {
    getItem: (key: string) => (store.has(key) ? (store.get(key) as string) : null),
    setItem: (key: string, value: string) => {
      store.set(key, value)
    }
  }

  installChunkReloadGuard(target, storage)

  const emit = () => {
    const listener = listeners.get('vite:preloadError')
    if (!listener) throw new Error('未注册 vite:preloadError 监听')
    const event = new Event('vite:preloadError', { cancelable: true })
    listener(event)
    return event
  }

  return { target, storage, store, emit, listeners }
}

describe('installChunkReloadGuard', () => {
  beforeEach(() => {
    vi.useRealTimers()
  })

  it('注册 vite:preloadError 监听', () => {
    const { listeners } = createHarness()
    expect(listeners.has('vite:preloadError')).toBe(true)
  })

  it('首次失败会阻止默认行为并刷新页面', () => {
    const { target, emit } = createHarness()

    const event = emit()

    expect(event.defaultPrevented).toBe(true)
    expect(target.location.reload).toHaveBeenCalledTimes(1)
  })

  it('刷新后记录时间戳，用于去重', () => {
    const { store, emit } = createHarness()

    const before = Date.now()
    emit()

    const recorded = Number(store.get('chunk-reload-at'))
    expect(Number.isFinite(recorded)).toBe(true)
    expect(recorded).toBeGreaterThanOrEqual(before)
  })

  it('10 秒内再次失败不再刷新，交给错误边界', () => {
    const { target, store, emit } = createHarness()
    store.set('chunk-reload-at', String(Date.now()))

    const event = emit()

    expect(event.defaultPrevented).toBe(false)
    expect(target.location.reload).not.toHaveBeenCalled()
  })

  it('超过 10 秒的旧记录不会阻止刷新', () => {
    const { target, store, emit } = createHarness()
    store.set('chunk-reload-at', String(Date.now() - 11_000))

    emit()

    expect(target.location.reload).toHaveBeenCalledTimes(1)
  })
})
