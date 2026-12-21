/**
 * 窗口大小调整手柄组件
 * 在四个角添加透明的拖动区域，mousedown 时交给后端进入 Windows 原生缩放循环
 */

import { useCallback } from 'react'
import { bridgeService } from '@/services/bridge'
import { useFullscreenStore } from '@/stores/useFullscreenStore'

type Corner = 'top-left' | 'top-right' | 'bottom-left' | 'bottom-right'

const HANDLE_SIZE = 16

export function ResizeHandles() {
  const { isFullscreen } = useFullscreenStore()

  const handleMouseDown = useCallback((e: React.MouseEvent, corner: Corner) => {
    if (e.button !== 0) return
    e.preventDefault()
    e.stopPropagation()
    bridgeService.beginWindowResize(corner).catch((error) => {
      console.error('[ResizeHandles] 启动窗口缩放失败:', error)
    })
  }, [])

  if (isFullscreen) {
    return null
  }

  const handleStyle: React.CSSProperties = {
    position: 'fixed',
    width: HANDLE_SIZE,
    height: HANDLE_SIZE,
    zIndex: 9999,
    pointerEvents: 'auto',
  }

  const corners: { corner: Corner; style: React.CSSProperties }[] = [
    {
      corner: 'top-left',
      style: {
        ...handleStyle,
        top: 0,
        left: 0,
        cursor: 'nwse-resize',
      },
    },
    {
      corner: 'top-right',
      style: {
        ...handleStyle,
        top: 0,
        right: 0,
        cursor: 'nesw-resize',
      },
    },
    {
      corner: 'bottom-left',
      style: {
        ...handleStyle,
        bottom: 0,
        left: 0,
        cursor: 'nesw-resize',
      },
    },
    {
      corner: 'bottom-right',
      style: {
        ...handleStyle,
        bottom: 0,
        right: 0,
        cursor: 'nwse-resize',
      },
    },
  ]

  return (
    <>
      {corners.map(({ corner, style }) => (
        <div
          key={corner}
          style={style}
          onMouseDown={(e) => handleMouseDown(e, corner)}
          className="resize-handle"
        />
      ))}
    </>
  )
}
