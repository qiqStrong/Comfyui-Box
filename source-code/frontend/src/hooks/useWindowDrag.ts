/**
 * 窗口标题栏等区域的原生拖动。
 *
 * 不使用 pywebview 的 .pywebview-drag-region：那套实现每个 mousemove 都要经
 * WebMessage 回调 Python 再 SetWindowPos，拖动明显卡顿，松开鼠标后积压的消息
 * 还会让窗口继续漂移。这里只在指针移动超过阈值后调用一次后端，由 Windows
 * 接管系统级模态移动循环，拖动过程不再经过 JS 桥。
 *
 * 阈值判断让单击、双击（最大化/全屏）保持原有的 DOM 事件语义。
 */

import { useCallback, useEffect, useRef } from 'react'
import type { MouseEvent as ReactMouseEvent } from 'react'
import { bridgeService } from '@/services/bridge'

/** 指针移动超过该距离才判定为拖动，避免单击/双击误触发 */
const DRAG_THRESHOLD_PX = 4

/** 命中这些元素时不启动拖动，保证按钮/链接/输入框可用 */
const INTERACTIVE_SELECTOR = 'button, a, input, select, textarea, [role="button"], [data-no-drag]'

export function useWindowDrag(enabled: boolean = true) {
  const startPoint = useRef<{ x: number; y: number } | null>(null)
  const dragStarted = useRef(false)

  const onMouseDown = useCallback(
    (e: ReactMouseEvent) => {
      if (!enabled || e.button !== 0) return
      const target = e.target as HTMLElement | null
      if (target?.closest(INTERACTIVE_SELECTOR)) return
      startPoint.current = { x: e.screenX, y: e.screenY }
      dragStarted.current = false
    },
    [enabled]
  )

  useEffect(() => {
    const handleMouseMove = (e: MouseEvent) => {
      if (!enabled) return
      const start = startPoint.current
      if (!start || dragStarted.current) return
      const dx = e.screenX - start.x
      const dy = e.screenY - start.y
      if (Math.hypot(dx, dy) < DRAG_THRESHOLD_PX) return

      dragStarted.current = true
      startPoint.current = null
      bridgeService.beginWindowDrag().catch((error) => {
        console.error('[useWindowDrag] 启动窗口拖动失败:', error)
      })
    }

    const handleMouseUp = () => {
      startPoint.current = null
      dragStarted.current = false
    }

    document.addEventListener('mousemove', handleMouseMove)
    document.addEventListener('mouseup', handleMouseUp)
    return () => {
      document.removeEventListener('mousemove', handleMouseMove)
      document.removeEventListener('mouseup', handleMouseUp)
    }
  }, [enabled])

  return { onMouseDown }
}
