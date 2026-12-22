/**
 * 路由导航即时反馈测试
 *
 * 回归背景：React Router v7 默认把导航状态更新包在 startTransition 里。
 * 目标路由的懒加载 chunk 未就绪时，过渡更新会保留旧页面、不显示 Suspense 兜底，
 * 菜单高亮变了但内容停在旧页，chunk 慢或失败时看起来就是“点了没反应”。
 * 关闭过渡后（unstable_useTransitions={false}），点击应立即切到加载态并更新菜单高亮。
 */

import { describe, it, expect } from 'vitest'
import { Suspense, lazy, act } from 'react'
import type { ReactElement } from 'react'
import { render, screen, fireEvent } from '@testing-library/react'
import {
  createMemoryRouter,
  Outlet,
  RouterProvider,
  useLocation,
  useNavigate,
} from 'react-router-dom'

let resolvePromptChunk: (() => void) | null = null

const LazyPromptPage = lazy(
  () =>
    new Promise<{ default: () => ReactElement }>((resolve) => {
      resolvePromptChunk = () => resolve({ default: () => <div>提示词库页面</div> })
    })
)

function TestLayout() {
  const location = useLocation()
  const navigate = useNavigate()

  return (
    <div>
      <a
        href="/prompt"
        data-active={location.pathname === '/prompt' ? 'true' : 'false'}
        onClick={(event) => {
          event.preventDefault()
          navigate('/prompt')
        }}
      >
        提示词库
      </a>
      <div data-testid="page">
        <Suspense fallback={<div>加载中...</div>}>
          <Outlet />
        </Suspense>
      </div>
    </div>
  )
}

describe('路由导航即时反馈', () => {
  it('目标路由 chunk 未就绪时立即更新菜单高亮并显示加载态，而不是停留在旧页面', async () => {
    const router = createMemoryRouter(
      [
        {
          path: '/',
          element: <TestLayout />,
          children: [
            { path: 'logs', element: <div>日志中心页面</div> },
            { path: 'prompt', element: <LazyPromptPage /> },
          ],
        },
      ],
      { initialEntries: ['/logs'] }
    )

    render(<RouterProvider router={router} unstable_useTransitions={false} />)
    expect(screen.getByText('日志中心页面')).toBeInTheDocument()

    fireEvent.click(screen.getByText('提示词库'))

    expect(screen.getByText('提示词库')).toHaveAttribute('data-active', 'true')
    expect(screen.getByText('加载中...')).toBeInTheDocument()
    // 旧页面已被隐藏，不再作为当前可见内容
    expect(screen.getByText('日志中心页面')).not.toBeVisible()

    await act(async () => {
      resolvePromptChunk?.()
    })
    expect(await screen.findByText('提示词库页面')).toBeInTheDocument()
  })
})
