/**
 * 路由内容错误边界
 *
 * 兜住两类问题：
 * 1. 懒加载路由 chunk 拉取失败（应用更新后旧窗口请求旧哈希 chunk、网络异常等）
 * 2. 页面组件渲染异常
 *
 * 没有它时，这类错误会冒泡到根节点导致整页白屏/卡在旧页面，用户既看不到原因也没有重试入口。
 * 这里给出明确提示 + 「重新加载」按钮，并在路由切换时自动复位。
 */

import { Component, type ErrorInfo, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { TFunction } from 'i18next'
import { AlertTriangle, RotateCw } from 'lucide-react'
import { Button } from '@/components/ui/Button'

const CHUNK_ERROR_PATTERN =
  /Failed to fetch dynamically imported module|Importing a module script failed|error loading dynamically imported module|Loading chunk .* failed|ChunkLoadError|Expected a JavaScript module script/i

// eslint-disable-next-line react-refresh/only-export-components
export function isChunkLoadError(error: unknown): boolean {
  if (error instanceof Error) {
    return CHUNK_ERROR_PATTERN.test(error.message)
  }
  return typeof error === 'string' && CHUNK_ERROR_PATTERN.test(error)
}

interface RouteErrorBoundaryInnerProps {
  children: ReactNode
  resetKey?: string
  t: TFunction
  onReload?: () => void
}

interface RouteErrorBoundaryInnerState {
  error: Error | null
}

class RouteErrorBoundaryInner extends Component<RouteErrorBoundaryInnerProps, RouteErrorBoundaryInnerState> {
  state: RouteErrorBoundaryInnerState = { error: null }

  static getDerivedStateFromError(error: Error): RouteErrorBoundaryInnerState {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('[RouteErrorBoundary] 页面加载失败:', error, info)
  }

  componentDidUpdate(previousProps: RouteErrorBoundaryInnerProps): void {
    if (this.state.error && previousProps.resetKey !== this.props.resetKey) {
      this.setState({ error: null })
    }
  }

  private handleReload = (): void => {
    if (this.props.onReload) {
      this.props.onReload()
      return
    }
    window.location.reload()
  }

  render(): ReactNode {
    const { error } = this.state
    if (!error) {
      return this.props.children
    }

    const { t } = this.props
    const chunkFailed = isChunkLoadError(error)

    return (
      <div className="flex h-full items-center justify-center p-8" role="alert">
        <div className="flex max-w-md flex-col items-center gap-4 text-center">
          <div className="flex size-12 items-center justify-center rounded-full bg-destructive/10 text-destructive">
            <AlertTriangle className="size-6" />
          </div>
          <div className="space-y-1">
            <h2 className="text-base font-semibold text-foreground">
              {t(chunkFailed ? 'common.routeError.chunkTitle' : 'common.routeError.title')}
            </h2>
            <p className="text-sm text-muted-foreground">
              {t(chunkFailed ? 'common.routeError.chunkDescription' : 'common.routeError.description')}
            </p>
          </div>
          <Button onClick={this.handleReload} className="gap-2">
            <RotateCw className="size-4" />
            {t('common.routeError.reload')}
          </Button>
        </div>
      </div>
    )
  }
}

interface RouteErrorBoundaryProps {
  children: ReactNode
  /** 路由变化时传入新的值，用于清掉上一次的错误状态 */
  resetKey?: string
  /** 仅测试或特殊场景注入自定义重载行为 */
  onReload?: () => void
}

export function RouteErrorBoundary({ children, resetKey, onReload }: RouteErrorBoundaryProps) {
  const { t } = useTranslation()
  return (
    <RouteErrorBoundaryInner resetKey={resetKey} t={t} onReload={onReload}>
      {children}
    </RouteErrorBoundaryInner>
  )
}
