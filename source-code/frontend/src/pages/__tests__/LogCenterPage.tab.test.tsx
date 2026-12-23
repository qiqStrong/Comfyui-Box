/**
 * 日志中心页签路由测试：支持 /logs?tab=comfyui 直达，切换页签同步 URL
 */

import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { createPortal } from 'react-dom'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import LogCenterPage from '../LogCenterPage'

vi.mock('@/components/log-center/LogFileViewer', () => ({
  LogFileViewer: ({ kind }: { kind: string }) => <div data-testid="viewer">{kind}</div>,
}))

vi.mock('@/components/log-center/LogManagement', () => ({
  LogManagement: ({ saveSlot }: { saveSlot?: HTMLElement | null }) => (
    <div data-testid="management">
      {saveSlot && createPortal(<button type="button">保存日志设置</button>, saveSlot)}
    </div>
  ),
}))

function LocationProbe() {
  const location = useLocation()
  return <div data-testid="location">{location.pathname + location.search}</div>
}

function renderPage(initialEntry: string) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <Routes>
        <Route
          path="/logs"
          element={
            <>
              <LogCenterPage />
              <LocationProbe />
            </>
          }
        />
      </Routes>
    </MemoryRouter>
  )
}

describe('LogCenterPage 页签路由', () => {
  it('默认显示系统日志', () => {
    renderPage('/logs')
    expect(screen.getByTestId('viewer')).toHaveTextContent('system')
  })

  it('支持通过 ?tab=comfyui 直达 ComfyUI 日志', () => {
    renderPage('/logs?tab=comfyui')
    expect(screen.getByTestId('viewer')).toHaveTextContent('comfyui')
    expect(screen.getByTestId('location')).toHaveTextContent('/logs?tab=comfyui')
  })

  it('切换到日志管理时同步更新 URL', () => {
    renderPage('/logs?tab=comfyui')
    fireEvent.click(screen.getByRole('button', { name: /日志管理/ }))
    expect(screen.getByTestId('management')).toBeInTheDocument()
    expect(screen.getByTestId('location')).toHaveTextContent('/logs?tab=manage')
  })

  it('非法 tab 参数回退到系统日志', () => {
    renderPage('/logs?tab=unknown')
    expect(screen.getByTestId('viewer')).toHaveTextContent('system')
  })

  it('日志管理页签把保存按钮挂到顶部标题行右侧容器', () => {
    renderPage('/logs?tab=manage')
    const saveButton = screen.getByRole('button', { name: '保存日志设置' })
    const heading = screen.getByRole('heading', { name: '日志中心' })
    // 按钮位于标题行内（同一父容器），而非页面底部
    expect(heading.parentElement?.parentElement).toContainElement(saveButton)
  })
})
