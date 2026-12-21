/**
 * useWindowDrag 原生窗口拖动钩子测试
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, fireEvent } from '@testing-library/react'
import { useWindowDrag } from '@/hooks/useWindowDrag'
import { bridgeService } from '@/services/bridge'

vi.mock('@/services/bridge', () => ({
  bridgeService: {
    beginWindowDrag: vi.fn(),
  },
}))

function DragRegion({ enabled = true }: { enabled?: boolean }) {
  const { onMouseDown } = useWindowDrag(enabled)
  return (
    <div data-testid="drag-region" onMouseDown={onMouseDown}>
      <button data-testid="inner-button">btn</button>
    </div>
  )
}

describe('useWindowDrag', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(bridgeService.beginWindowDrag).mockResolvedValue({ success: true })
  })

  it('指针移动超过阈值后调用一次 beginWindowDrag', () => {
    const { getByTestId } = render(<DragRegion />)

    fireEvent.mouseDown(getByTestId('drag-region'), { button: 0, screenX: 100, screenY: 100 })
    fireEvent.mouseMove(document, { screenX: 110, screenY: 100 })
    fireEvent.mouseMove(document, { screenX: 130, screenY: 100 })

    expect(bridgeService.beginWindowDrag).toHaveBeenCalledTimes(1)
  })

  it('移动距离小于阈值时不触发拖动', () => {
    const { getByTestId } = render(<DragRegion />)

    fireEvent.mouseDown(getByTestId('drag-region'), { button: 0, screenX: 100, screenY: 100 })
    fireEvent.mouseMove(document, { screenX: 101, screenY: 101 })

    expect(bridgeService.beginWindowDrag).not.toHaveBeenCalled()
  })

  it('松手后再次拖动会重新触发', () => {
    const { getByTestId } = render(<DragRegion />)

    fireEvent.mouseDown(getByTestId('drag-region'), { button: 0, screenX: 100, screenY: 100 })
    fireEvent.mouseMove(document, { screenX: 120, screenY: 100 })
    fireEvent.mouseUp(document)
    fireEvent.mouseDown(getByTestId('drag-region'), { button: 0, screenX: 200, screenY: 200 })
    fireEvent.mouseMove(document, { screenX: 230, screenY: 200 })

    expect(bridgeService.beginWindowDrag).toHaveBeenCalledTimes(2)
  })

  it('非左键不触发拖动', () => {
    const { getByTestId } = render(<DragRegion />)

    fireEvent.mouseDown(getByTestId('drag-region'), { button: 2, screenX: 100, screenY: 100 })
    fireEvent.mouseMove(document, { screenX: 150, screenY: 100 })

    expect(bridgeService.beginWindowDrag).not.toHaveBeenCalled()
  })

  it('enabled 为 false 时不触发拖动', () => {
    const { getByTestId } = render(<DragRegion enabled={false} />)

    fireEvent.mouseDown(getByTestId('drag-region'), { button: 0, screenX: 100, screenY: 100 })
    fireEvent.mouseMove(document, { screenX: 150, screenY: 100 })

    expect(bridgeService.beginWindowDrag).not.toHaveBeenCalled()
  })

  it('从按钮上按下时不触发拖动', () => {
    const { getByTestId } = render(<DragRegion />)

    fireEvent.mouseDown(getByTestId('inner-button'), { button: 0, screenX: 100, screenY: 100 })
    fireEvent.mouseMove(document, { screenX: 150, screenY: 100 })

    expect(bridgeService.beginWindowDrag).not.toHaveBeenCalled()
  })
})
