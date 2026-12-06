/**
 * 构建产物更新后的自愈
 *
 * Vite 按内容哈希给 chunk 命名。重新构建 `dist/` 之后，已经打开的窗口里仍是旧
 * index.html，用户点进尚未访问过的路由时会去拉旧哈希的 chunk（如
 * `DependencyManagePage-hkgOlIhP.js`），文件已不存在 → 404 →
 * 整页报 "Failed to fetch dynamically imported module"。
 *
 * 这不是代码错误，而是"窗口里的版本"与"磁盘上的版本"对不上，刷新即恢复。
 * 这里监听 Vite 在动态 import 失败时派发的 `vite:preloadError`，自动刷新一次拿新版本。
 *
 * 用 sessionStorage 记时间戳，同一窗口 10 秒内只自愈一次：
 * 万一真是文件缺失（而不是版本错配），第二次就让错误照常抛出，避免刷新死循环。
 */

const RELOAD_GUARD_KEY = 'chunk-reload-at'
const RELOAD_GUARD_WINDOW_MS = 10_000

/** 只依赖用到的那几个成员，便于在测试里传替身 */
export interface ChunkReloadTarget {
  addEventListener: (type: string, listener: (event: Event) => void) => void
  location: { reload: () => void }
}

export interface ChunkReloadStorage {
  getItem: (key: string) => string | null
  setItem: (key: string, value: string) => void
}

export function installChunkReloadGuard(
  target: ChunkReloadTarget = window,
  storage: ChunkReloadStorage = sessionStorage
): void {
  target.addEventListener('vite:preloadError', (event: Event) => {
    const lastReloadAt = Number(storage.getItem(RELOAD_GUARD_KEY) ?? 0)
    if (Date.now() - lastReloadAt < RELOAD_GUARD_WINDOW_MS) {
      // 刚刷过还是失败，说明不是版本错配，让错误边界照常显示
      return
    }

    // 阻止 Vite 继续把异常抛到 window，否则会先被 React Router 的错误边界吃掉
    event.preventDefault()
    storage.setItem(RELOAD_GUARD_KEY, String(Date.now()))
    target.location.reload()
  })
}
