/**
 * 资产卡片组件
 */

import { forwardRef, memo, useState, useCallback, useRef, useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { Copy, Check, Eye, EyeOff, Maximize2, Send, Trash2, ImageOff, Film } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { useAssetStore } from '@/stores/useAssetStore'
import { useAssetDragContext } from './AssetDragContext'
import { useProcessStore } from '@/stores/useProcessStore'
import { useToast } from '@/hooks/useToast'
import type { Asset } from '@/mocks/asset'
import { cn } from '@/lib/utils'

interface AssetCardProps {
  asset: Asset
  /** 回调统一接收 asset，便于父容器传稳定函数引用（避免匿名闭包击穿 memo） */
  onClick?: (asset: Asset) => void
  onDoubleClick?: (asset: Asset) => void
  /** 显式进入影院模式；不传时仅能用双击触发 */
  onView?: (asset: Asset) => void
  onContextMenu?: (e: React.MouseEvent, asset: Asset) => void
  isBatchMode?: boolean
  /** masonry：瀑布流，按原图比例撑高；grid：网格，固定方形缩略图 */
  variant?: 'masonry' | 'grid'
}

const AssetCardInner = forwardRef<HTMLDivElement, AssetCardProps>(
  function AssetCardInner({ asset, onClick, onDoubleClick, onView, onContextMenu, isBatchMode, variant = 'masonry' }, ref) {
    const { t } = useTranslation()
    // 精确订阅：只取本卡片的选中布尔值，避免 selectedAssetIds 数组变化
    // 触发所有卡片重渲染（zustand 默认用 Object.is 比较 selector 结果）
    const isSelected = useAssetStore((state) => state.selectedAssetIds.includes(asset.id))
    const toggleAssetSelection = useAssetStore((state) => state.toggleAssetSelection)
    const updatePreviewBlurred = useAssetStore((state) => state.updatePreviewBlurred)
    const pushImageToComfyUI = useAssetStore((state) => state.pushImageToComfyUI)
    const deleteAssets = useAssetStore((state) => state.deleteAssets)
    const comfyUIStatus = useProcessStore((state) => state.comfyUIStatus)
    const showWorkspaceIframe = useProcessStore((state) => state.showWorkspaceIframe)
    const { success, warning, error } = useToast()
    const [isLoaded, setIsLoaded] = useState(false)
    const [isVideoReady, setIsVideoReady] = useState(false)
    const [thumbnailFailed, setThumbnailFailed] = useState(false)
    const [isLocalDragging, setIsLocalDragging] = useState(false)
    const [isPushing, setIsPushing] = useState(false)
    const [showDeleteConfirm, setShowDeleteConfirm] = useState(false)
    const [isHovered, setIsHovered] = useState(false)
    const videoRef = useRef<HTMLVideoElement>(null)

    const dragContext = useAssetDragContext()
    const isGlobalDragging = dragContext?.isDragging ?? false

    const mouseDownPosRef = useRef({ x: 0, y: 0 })
    const isDragTriggeredRef = useRef(false)
    const isMouseDownRef = useRef(false)

    const isBlurred = asset.previewBlurred ?? false
    const showBlurToggle = true

    useEffect(() => {
      if (isGlobalDragging && isLocalDragging) {
        document.body.style.cursor = 'grabbing'
        document.body.style.userSelect = 'none'
      } else {
        document.body.style.cursor = ''
        document.body.style.userSelect = ''
      }
      
      return () => {
        document.body.style.cursor = ''
        document.body.style.userSelect = ''
      }
    }, [isGlobalDragging, isLocalDragging])

    const handleClick = () => {
      if (isBatchMode && !isDragTriggeredRef.current) {
        toggleAssetSelection(asset.id)
      } else if (!isBatchMode) {
        onClick?.(asset)
      }
    }

    const handleToggleBlur = (e: React.MouseEvent) => {
      e.stopPropagation()
      updatePreviewBlurred(asset.id, !isBlurred)
    }

    const handlePushToComfyUI = async (e: React.MouseEvent) => {
      e.stopPropagation()
      
      if (!comfyUIStatus?.isRunning) {
        warning(t('asset.push.comfyuiNotRunning'))
        return
      }
      
      if (!showWorkspaceIframe) {
        warning(t('asset.push.workspaceNotStarted'))
        return
      }
      
      setIsPushing(true)
      try {
        const result = await pushImageToComfyUI(asset.id)
        
        if (result.success && result.filename) {
          const iframe = document.querySelector('iframe[title="ComfyUI Workspace"]') as HTMLIFrameElement
          if (iframe?.contentWindow) {
            iframe.contentWindow.postMessage({
              type: 'comfyui-box:add_load_image_node',
              data: { filename: result.filename }
            }, '*')
          }
          
          success(t('asset.push.success'))
        } else {
          error(result.error_message || t('asset.push.failed'))
        }
      } catch {
        error(t('asset.push.failed'))
      } finally {
        setIsPushing(false)
      }
    }

    const handleCopyPrompt = async (e: React.MouseEvent) => {
      e.stopPropagation()
      if (!asset.prompt) return

      try {
        await navigator.clipboard.writeText(asset.prompt)
        success(t('asset.toast.copySuccess'))
      } catch {
        error(t('asset.toast.copyFailed'))
      }
    }

    const handleView = (e: React.MouseEvent) => {
      e.stopPropagation()
      onView?.(asset)
    }

    const handleDeleteClick = (e: React.MouseEvent) => {
      e.stopPropagation()
      // 批量模式下删除入口由批量工具栏负责，卡片上不显示，避免误删单个
      if (isBatchMode) return
      setShowDeleteConfirm(true)
    }

    const handleDeleteConfirm = async () => {
      const deleted = await deleteAssets([asset.id])
      setShowDeleteConfirm(false)
      if (deleted) {
        success(t('asset.toast.deleteSuccess'))
      } else {
        error(useAssetStore.getState().error || t('asset.error.deleteFailed'))
      }
    }

    const handleMouseDown = useCallback((e: React.MouseEvent) => {
      if (!dragContext) return
      if (e.button !== 0) return
      if ((e.target as HTMLElement).closest('button')) return
      if (isBatchMode && !isSelected) return
      
      e.preventDefault()
      
      mouseDownPosRef.current = { x: e.clientX, y: e.clientY }
      isDragTriggeredRef.current = false
      isMouseDownRef.current = true
      
      const handleMouseMove = (moveEvent: MouseEvent) => {
        if (!isMouseDownRef.current) return
        
        const dx = moveEvent.clientX - mouseDownPosRef.current.x
        const dy = moveEvent.clientY - mouseDownPosRef.current.y
        const distance = Math.sqrt(dx * dx + dy * dy)
        
        if (distance > 5 && !isDragTriggeredRef.current) {
          isDragTriggeredRef.current = true
          setIsLocalDragging(true)
          // 即时读取当前选中集合，而不是订阅整个数组——订阅会让每张卡片
          // 在任意资产被选中时都重渲染
          const currentSelection = useAssetStore.getState().selectedAssetIds
          dragContext.startDrag(asset.id, currentSelection, moveEvent.clientX, moveEvent.clientY)
        }

        if (isDragTriggeredRef.current) {
          dragContext.updatePosition(moveEvent.clientX, moveEvent.clientY)

          const target = document.elementFromPoint(moveEvent.clientX, moveEvent.clientY)
          const categoryItem = target?.closest('[data-category-id]')
          if (categoryItem) {
            const categoryId = categoryItem.getAttribute('data-category-id')
            const isVirtual = categoryItem.getAttribute('data-is-virtual') === 'true'
            const isFavorites = categoryId === 'favorites'

            if (categoryId && (!isVirtual || isFavorites)) {
              dragContext.setDropTargetId(categoryId)
            } else {
              dragContext.setDropTargetId(null)
            }
          } else {
            dragContext.setDropTargetId(null)
          }
        }
      }

      const handleMouseUp = () => {
        isMouseDownRef.current = false
        document.removeEventListener('mousemove', handleMouseMove)
        document.removeEventListener('mouseup', handleMouseUp)

        if (isDragTriggeredRef.current) {
          setIsLocalDragging(false)
          dragContext.endDrag()
        }

        setTimeout(() => {
          isDragTriggeredRef.current = false
        }, 0)
      }

      document.addEventListener('mousemove', handleMouseMove)
      document.addEventListener('mouseup', handleMouseUp)
    }, [asset.id, dragContext, isBatchMode, isSelected])

    const isVisualDragging = isLocalDragging && isGlobalDragging
    const isGrid = variant === 'grid'
    const isVideo = asset.type === 'video'

  useEffect(() => {
    setIsLoaded(false)
    setIsVideoReady(false)
    setThumbnailFailed(false)
  }, [asset.id])

    // 视频悬停时自动播放，离开时暂停并重置到首帧
    useEffect(() => {
      if (!isVideo || !videoRef.current) return
      const video = videoRef.current
      if (isHovered) {
        video.play().catch(() => {})
      } else {
        video.pause()
        try { video.currentTime = 0 } catch { /* ignore */ }
      }
    }, [isHovered, isVideo])

    return (
      <>
      <div
        ref={ref}
        data-asset-card
        data-asset-id={asset.id}
        className={cn(
          'group relative overflow-hidden rounded-lg border border-border-subtle bg-surface transition-all cursor-grab',
          'hover:-translate-y-1 hover:shadow-soft-lg hover:border-border-strong',
          'active:cursor-grabbing',
          isGrid
            ? 'flex h-full w-full flex-col hover:translate-y-0'
            : 'mb-5 break-inside-avoid',
          isSelected && 'ring-2 ring-success ring-offset-2 ring-offset-background',
          isVisualDragging && 'opacity-50 scale-[0.98] border-primary ring-2 ring-primary/30'
        )}
        onDoubleClick={() => onDoubleClick?.(asset)}
        onContextMenu={(e) => onContextMenu?.(e, asset)}
        onClick={handleClick}
        onMouseDown={handleMouseDown}
        onMouseEnter={() => isVideo && setIsHovered(true)}
        onMouseLeave={() => isVideo && setIsHovered(false)}
      >
        <div
          className={cn('relative w-full', isGrid && 'min-h-0 flex-1')}
          style={isGrid ? undefined : { paddingBottom: `${asset.width > 0 && asset.height > 0 ? (asset.height / asset.width) * 100 : 56.25}%` }}
        >
          {!isLoaded && (
            <div className="absolute inset-0 animate-pulse bg-surface-active" />
          )}
          {isVideo ? (
            <>
              {/* 封面用后端预生成的 webp 缩略图，进入页面即异步加载显示。
                  不能依赖 <video poster> + loadeddata：preload=none/metadata 时该事件
                  在 WebView2 里常常不触发，会把 poster 一起藏成黑块。 */}
              {thumbnailFailed ? (
                <div className="absolute inset-0 flex items-center justify-center bg-surface-active text-muted-foreground" data-testid="video-thumb-fallback">
                  <Film className="size-9 opacity-40" />
                </div>
              ) : (
                <img
                  src={asset.thumbnail}
                  alt={asset.filename}
                  loading="lazy"
                  decoding="async"
                  onLoad={() => setIsLoaded(true)}
                  onError={() => {
                    setThumbnailFailed(true)
                    setIsLoaded(true)
                  }}
                  className={cn(
                    'absolute inset-0 size-full object-cover transition-opacity duration-300',
                    isLoaded ? 'opacity-100' : 'opacity-0',
                    isBlurred && 'scale-[1.15] blur-lg'
                  )}
                />
              )}
              {/* 视频仅在悬浮且缓冲到可播放时叠加；离开即淡出并暂停重置到封面 */}
              <video
                ref={videoRef}
                src={asset.url}
                muted
                loop
                playsInline
                preload="none"
                onCanPlay={() => setIsVideoReady(true)}
                className={cn(
                  'absolute inset-0 size-full object-cover transition-opacity duration-300',
                  isVideoReady && isHovered ? 'opacity-100' : 'opacity-0',
                  isBlurred && 'scale-[1.15] blur-lg'
                )}
              />
            </>
          ) : (
            <>
            {thumbnailFailed ? (
              <div className="absolute inset-0 flex items-center justify-center bg-surface-active text-muted-foreground" data-testid="image-thumb-fallback">
                <ImageOff className="size-9 opacity-40" />
              </div>
            ) : (
              <img
                src={asset.thumbnail}
                alt={asset.filename}
                loading="lazy"
                decoding="async"
                onLoad={() => setIsLoaded(true)}
                onError={() => {
                  setThumbnailFailed(true)
                  setIsLoaded(true)
                }}
                className={cn(
                  'absolute inset-0 size-full object-cover transition-opacity duration-300',
                  isLoaded ? 'opacity-100' : 'opacity-0',
                  isBlurred && 'scale-[1.15] blur-lg'
                )}
              />
            )}
            </>
          )}

          {showBlurToggle && (
            <Button
              variant="ghost"
              size="icon"
              onClick={handleToggleBlur}
              className={cn(
                'absolute bottom-2 left-2 size-7',
                'bg-background/80 backdrop-blur-sm',
                'opacity-0 group-hover:opacity-100 transition-opacity duration-200',
                'hover:bg-background/90'
              )}
              title={isBlurred ? t('asset.showPreview') : t('asset.hidePreview')}
            >
              {isBlurred ? (
                <EyeOff className="size-4 text-muted-foreground" />
              ) : (
                <Eye className="size-4 text-muted-foreground" />
              )}
            </Button>
          )}

          {onView && !isBatchMode && (
            <Button
              variant="ghost"
              size="icon"
              onClick={handleView}
              className={cn(
                'absolute left-2 top-2 size-7',
                'bg-background/80 backdrop-blur-sm',
                'opacity-0 group-hover:opacity-100 transition-opacity duration-200',
                'hover:bg-background/90'
              )}
              title={t('asset.theater.enter')}
            >
              <Maximize2 className="size-4 text-muted-foreground" />
            </Button>
          )}

          <Button
            variant="ghost"
            size="icon"
            onClick={handlePushToComfyUI}
            disabled={isPushing}
            className={cn(
              'absolute bottom-2 right-2 size-7',
              'bg-background/80 backdrop-blur-sm',
              'opacity-0 group-hover:opacity-100 transition-opacity duration-200',
              'hover:bg-background/90',
              isPushing && 'animate-pulse'
            )}
            title={t('asset.push.toComfyui')}
          >
            <Send className="size-4 text-muted-foreground" />
          </Button>

          {(asset.hasWorkflow || asset.prompt) && (
            <Button
              variant="ghost"
              size="icon"
              onClick={asset.prompt ? handleCopyPrompt : undefined}
              disabled={!asset.prompt}
              className={cn(
                'absolute right-2 top-2 size-6',
                'backdrop-blur-sm',
                'opacity-0 group-hover:opacity-100 transition-opacity duration-200',
                asset.prompt
                  ? 'bg-success/80 hover:bg-success/70'
                  : 'bg-background/80 hover:bg-background/90'
              )}
              title={asset.prompt ? t('asset.copyPrompt') : t('asset.copyPromptNoPrompt')}
            >
              <Copy className={cn(
                'size-3',
                asset.prompt ? 'text-success-foreground' : 'text-muted-foreground'
              )} />
            </Button>
          )}

          {!isBatchMode && (
            <Button
              variant="ghost"
              size="icon"
              data-testid={`delete-asset-${asset.id}`}
              onClick={handleDeleteClick}
              className={cn(
                'absolute bottom-2 left-1/2 -translate-x-1/2 size-7',
                'bg-danger/80 backdrop-blur-sm hover:bg-danger',
                'opacity-0 group-hover:opacity-100 transition-opacity duration-200'
              )}
              title={t('asset.contextMenu.delete')}
            >
              <Trash2 className="size-4 text-white" />
            </Button>
          )}

          {isBatchMode && (
            <div
              className={cn(
                'absolute top-2 left-2 flex h-6 w-6 items-center justify-center rounded-full border-2 transition-colors',
                isSelected
                  ? 'border-success bg-success text-foreground'
                  : 'border-border bg-background/80 backdrop-blur-sm'
              )}
            >
              {isSelected && <Check className="size-4" />}
            </div>
          )}
        </div>
        <div className={cn('px-1 py-1.5', isGrid && 'shrink-0 border-t border-border-subtle')}>
          <p className="truncate text-[10px] text-muted-foreground">{asset.filename}</p>
          <p className="text-[10px] text-muted-foreground/70">{asset.width}×{asset.height}</p>
        </div>
      </div>
      <ConfirmDialog
        open={showDeleteConfirm}
        onOpenChange={setShowDeleteConfirm}
        title={t('asset.confirm.deleteTitle')}
        description={t('asset.confirm.deleteSingleDescription')}
        confirmText={t('common.delete')}
        variant="destructive"
        onConfirm={handleDeleteConfirm}
      />
      </>
    )
  }
)

// memo 化：父容器因其他 state 重渲染时，只要 asset 与回调 props 未变就跳过渲染。
// 配合上面的 selector 订阅，选中单个资产只会重渲染该卡片。
export const AssetCard = memo(AssetCardInner)
