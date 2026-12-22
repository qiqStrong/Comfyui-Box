/**
 * 路由错误边界测试：chunk 加载失败提示、普通渲染错误提示、重载按钮、路由切换复位
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { RouteErrorBoundary, isChunkLoadError } from '../RouteErrorBoundary'

function Boom({ error }: { error: Error }): never {
  throw error
}

describe('RouteErrorBoundary', () => {
  beforeEach(() => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('正常渲染子节点', () => {
    render(
      <RouteErrorBoundary>
        <div>页面内容</div>
      </RouteErrorBoundary>
    )
    expect(screen.getByText('页面内容')).toBeInTheDocument()
  })

  it('chunk 加载失败时显示资源加载失败文案与重新加载按钮', () => {
    const error = new TypeError(
      'Failed to fetch dynamically imported module: http://127.0.0.1:5002/assets/PromptManagePage-oldhash.js'
    )
    render(
      <RouteErrorBoundary>
        <Boom error={error} />
      </RouteErrorBoundary>
    )
    expect(screen.getByText('页面资源加载失败')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /重新加载页面/ })).toBeInTheDocument()
  })

  it('普通渲染错误显示通用失败文案', () => {
    render(
      <RouteErrorBoundary>
        <Boom error={new Error('boom')} />
      </RouteErrorBoundary>
    )
    expect(screen.getByText('页面加载失败')).toBeInTheDocument()
  })

  it('点击重新加载触发重载回调', () => {
    const onReload = vi.fn()
    render(
      <RouteErrorBoundary onReload={onReload}>
        <Boom error={new Error('boom')} />
      </RouteErrorBoundary>
    )
    fireEvent.click(screen.getByRole('button', { name: /重新加载页面/ }))
    expect(onReload).toHaveBeenCalledTimes(1)
  })

  it('resetKey 变化后清除错误状态并重新渲染', () => {
    const { rerender } = render(
      <RouteErrorBoundary resetKey="/logs">
        <Boom error={new Error('boom')} />
      </RouteErrorBoundary>
    )
    expect(screen.getByText('页面加载失败')).toBeInTheDocument()

    rerender(
      <RouteErrorBoundary resetKey="/prompt">
        <div>恢复内容</div>
      </RouteErrorBoundary>
    )
    expect(screen.getByText('恢复内容')).toBeInTheDocument()
  })

  it('isChunkLoadError 能识别常见 chunk 失败信息', () => {
    expect(isChunkLoadError(new Error('Importing a module script failed.'))).toBe(true)
    expect(isChunkLoadError(new Error('Failed to fetch dynamically imported module: x'))).toBe(true)
    expect(isChunkLoadError(new Error('boom'))).toBe(false)
    expect(isChunkLoadError('Expected a JavaScript module script but the server responded')).toBe(true)
  })
})
