/**
 * LoRA 左侧文件夹树
 *
 * 与工作流目录树、提示词分类树保持同一套交互：顶部检索 + 新建，树上内联新建/重命名，
 * 悬停 ⋯ 与右键菜单提供「新建子文件夹 / 重命名 / 删除」。
 * 不再用「管理分类目录」批量弹窗那套老入口——那个入口只保留一个齿轮按钮，
 * 因为里面还有「同步文件夹结构」这类不常用但必要的操作。
 *
 * 说明：LoRA 文件夹是磁盘上的真实目录，所有增删改都会落到文件系统，删除前必须确认。
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'
import { cn } from '@/lib/utils'
import {
  Folder,
  FolderOpen,
  Layers,
  Package,
  Loader2,
  Settings,
  FolderPlus,
  MoreVertical,
  Pencil,
  Plus,
  Trash2,
  type LucideIcon
} from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { HighlightedText } from '@/components/common/HighlightedText'
import { InlineEditInput } from '@/components/common/InlineEditInput'
import { SidebarShell, type SidebarFilter, type SidebarShellHandle } from '@/components/common/SidebarShell'
import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { flattenTree } from '@/lib/treeFilter'
import { toast } from '@/utils/toast'
import { bridgeService, type LoraFolderNode } from '@/services/bridge'

interface LoraSidebarProps {
  selectedFolder: string | null
  onSelectFolder: (folderId: string | null) => void
  refreshKey?: number
  dropTargetFolderId?: string | null
  onOpenFolderManage?: () => void
}

interface ScanPath {
  id: string
  path: string
  name?: string
}

type EditingState =
  | { kind: 'rename'; id: string; originalName: string }
  | { kind: 'create'; parentId: string | null; scanPathId: string }
  | null

interface MenuState {
  x: number
  y: number
  node: LoraFolderNode
}

function MenuAction({
  icon: Icon,
  label,
  onClick,
  destructive
}: {
  icon: LucideIcon
  label: string
  onClick: () => void
  destructive?: boolean
}) {
  return (
    <Button
      type="button"
      variant="ghost"
      onClick={onClick}
      className={cn(
        'h-auto w-full justify-start gap-2 rounded-sm px-2 py-1.5 text-sm font-normal',
        destructive
          ? 'text-destructive hover:bg-destructive/10 hover:text-destructive'
          : 'text-foreground hover:bg-surface-hover'
      )}
    >
      <Icon className="size-3.5" />
      <span>{label}</span>
    </Button>
  )
}

function FolderItem({
  node,
  level,
  selectedFolder,
  expandedFolders,
  onToggle,
  onSelect,
  dropTargetFolderId,
  filter,
  editing,
  onCommitEdit,
  onCancelEdit,
  onOpenMenu
}: {
  node: LoraFolderNode
  level: number
  selectedFolder: string | null
  expandedFolders: Set<string>
  onToggle: (id: string) => void
  onSelect: (id: string | null) => void
  dropTargetFolderId?: string | null
  filter: SidebarFilter
  editing: EditingState
  onCommitEdit: (name: string) => void
  onCancelEdit: () => void
  onOpenMenu: (node: LoraFolderNode, x: number, y: number) => void
}) {
  const { t } = useTranslation()
  const allChildren = node.children ?? []
  const children = filter.isFiltering
    ? allChildren.filter((child) => filter.isVisible(child.id))
    : allChildren
  const hasChildren = children.length > 0
  // 检索态强制全展开，否则命中项藏在折叠的父级里等于没搜到
  const isExpanded = filter.isFiltering || expandedFolders.has(node.id)
  const isSelected = selectedFolder === node.id
  const isDropTarget = dropTargetFolderId === node.id
  const renameEditing = editing?.kind === 'rename' && editing.id === node.id ? editing : null
  const isCreatingHere = editing?.kind === 'create' && editing.parentId === node.id
  const FolderIcon = isSelected ? FolderOpen : Folder

  return (
    <div>
      <div
        data-folder-id={node.id}
        onContextMenu={(event) => {
          event.preventDefault()
          onOpenMenu(node, event.clientX, event.clientY)
        }}
        className={cn(
          'group flex cursor-pointer items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-all',
          'border border-transparent',
          isSelected
            ? 'bg-primary/10 text-primary font-medium'
            : 'text-muted-foreground hover:bg-surface-hover hover:text-foreground',
          isDropTarget && 'border-primary border-dashed bg-primary/10'
        )}
        style={{ marginLeft: level * 2 }}
        onClick={() => {
          if (renameEditing) return
          onSelect(node.id)
          if (hasChildren && !filter.isFiltering) onToggle(node.id)
        }}
      >
        <FolderIcon className={cn(
          'size-4 flex-shrink-0',
          isSelected ? 'text-primary' : 'text-muted-foreground'
        )} />

        {renameEditing ? (
          <InlineEditInput
            initial={renameEditing.originalName}
            placeholder={t('lora.folder.namePlaceholder')}
            onCommit={onCommitEdit}
            onCancel={onCancelEdit}
            className="bg-surface"
          />
        ) : (
          <span className="flex-1 truncate">
            <HighlightedText text={node.name} indices={filter.matchIndices(node.id)} />
          </span>
        )}

        {!renameEditing && (
          <Button
            type="button"
            variant="ghost"
            aria-label={t('lora.folder.actions')}
            className={cn(
              'h-6 w-6 shrink-0 rounded p-0 text-muted-foreground',
              'opacity-0 hover:bg-surface-hover hover:text-foreground focus-visible:opacity-100',
              'group-hover:opacity-100'
            )}
            onClick={(event) => {
              event.stopPropagation()
              const rect = event.currentTarget.getBoundingClientRect()
              onOpenMenu(node, rect.right, rect.bottom + 4)
            }}
          >
            <MoreVertical className="size-3.5" />
          </Button>
        )}
      </div>

      {(hasChildren || isCreatingHere) && isExpanded && (
        <div className="ml-3 border-l border-border-subtle pl-0.5">
          {children.map((child) => (
            <FolderItem
              key={child.id}
              node={child}
              level={level + 1}
              selectedFolder={selectedFolder}
              expandedFolders={expandedFolders}
              onToggle={onToggle}
              onSelect={onSelect}
              dropTargetFolderId={dropTargetFolderId}
              filter={filter}
              editing={editing}
              onCommitEdit={onCommitEdit}
              onCancelEdit={onCancelEdit}
              onOpenMenu={onOpenMenu}
            />
          ))}
          {isCreatingHere && (
            <div className="flex items-center gap-2.5 rounded-md border border-primary/40 bg-primary/5 px-3 py-1.5">
              <Folder className="size-4 shrink-0 text-primary" />
              <InlineEditInput
                initial=""
                placeholder={t('lora.folder.namePlaceholder')}
                onCommit={onCommitEdit}
                onCancel={onCancelEdit}
              />
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export function LoraSidebar({
  selectedFolder,
  onSelectFolder,
  refreshKey,
  dropTargetFolderId,
  onOpenFolderManage
}: LoraSidebarProps) {
  const { t } = useTranslation()
  const [expandedFolders, setExpandedFolders] = useState<Set<string>>(new Set())
  const [folders, setFolders] = useState<LoraFolderNode[]>([])
  const [scanPaths, setScanPaths] = useState<ScanPath[]>([])
  const [loading, setLoading] = useState(true)
  const [editing, setEditing] = useState<EditingState>(null)
  const [menu, setMenu] = useState<MenuState | null>(null)
  const [pendingDelete, setPendingDelete] = useState<LoraFolderNode | null>(null)
  const [pathPicker, setPathPicker] = useState<{ x: number; y: number } | null>(null)
  const [busy, setBusy] = useState(false)
  const shellRef = useRef<SidebarShellHandle>(null)

  const loadFolders = useCallback(async () => {
    setLoading(true)
    try {
      const result = await bridgeService.loraGetFolderStructure()
      if (result.success && result.folders) {
        const nextFolders = result.folders
        setFolders(nextFolders)
        setExpandedFolders((prev) => (
          prev.size > 0 ? prev : new Set(nextFolders.slice(0, 1).map((folder) => folder.id))
        ))
      }
    } catch (error) {
      console.error('加载文件夹结构失败:', error)
    } finally {
      setLoading(false)
    }
  }, [])

  const loadScanPaths = useCallback(async () => {
    try {
      const result = await bridgeService.loraGetScanPaths()
      if (result.success && result.paths) setScanPaths(result.paths)
    } catch (error) {
      console.error('加载扫描路径失败:', error)
    }
  }, [])

  useEffect(() => {
    loadFolders()
  }, [loadFolders, refreshKey])

  useEffect(() => {
    loadScanPaths()
  }, [loadScanPaths])

  // 菜单点外部关闭
  useEffect(() => {
    if (!menu && !pathPicker) return
    const handleDown = (event: MouseEvent) => {
      if (!(event.target as HTMLElement).closest('[data-lora-menu]')) {
        setMenu(null)
        setPathPicker(null)
      }
    }
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setMenu(null)
        setPathPicker(null)
      }
    }
    document.addEventListener('mousedown', handleDown)
    document.addEventListener('keydown', handleKey)
    return () => {
      document.removeEventListener('mousedown', handleDown)
      document.removeEventListener('keydown', handleKey)
    }
  }, [menu, pathPicker])

  const filterNodes = useMemo(() => flattenTree(folders), [folders])

  const handleToggle = useCallback((id: string) => {
    setExpandedFolders((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }, [])

  const expandFolder = useCallback((id: string) => {
    setExpandedFolders((prev) => {
      if (prev.has(id)) return prev
      const next = new Set(prev)
      next.add(id)
      return next
    })
  }, [])

  /** 目录节点属于哪个扫描路径：取路径前缀匹配的那条，兜底第一条 */
  const resolveScanPathId = useCallback(
    (node?: LoraFolderNode | null): string | null => {
      if (node?.path) {
        const hit = scanPaths.find((scanPath) => node.path.startsWith(scanPath.path))
        if (hit) return hit.id
      }
      return scanPaths[0]?.id ?? null
    },
    [scanPaths]
  )

  const startCreate = useCallback((node: LoraFolderNode | null, at?: { x: number; y: number }) => {
    setMenu(null)
    shellRef.current?.clearSearch()

    if (scanPaths.length === 0) {
      toast.error(t('lora.folder.noScanPath'))
      return
    }

    // 多个扫描路径且是顶级新建时，先让用户选建在哪个目录下
    if (!node && scanPaths.length > 1) {
      setPathPicker(at ?? { x: window.innerWidth / 2, y: 160 })
      return
    }

    if (node) expandFolder(node.id)
    setEditing({
      kind: 'create',
      parentId: node?.id ?? null,
      scanPathId: resolveScanPathId(node) as string
    })
  }, [expandFolder, resolveScanPathId, scanPaths, t])

  const startRename = useCallback((node: LoraFolderNode) => {
    setMenu(null)
    setEditing({ kind: 'rename', id: node.id, originalName: node.name })
  }, [])

  const commitEditing = useCallback(async (name: string) => {
    if (!editing) return
    const current = editing
    setEditing(null)
    if (!name) return

    if (current.kind === 'rename') {
      if (name === current.originalName) return
      setBusy(true)
      const result = await bridgeService.loraUpdateFolder(current.id, name)
      setBusy(false)
      if (!result.success) {
        toast.error(result.message || t('lora.folder.updateFailed'))
        return
      }
    } else {
      setBusy(true)
      const result = await bridgeService.loraCreateFolder(
        current.scanPathId,
        name,
        current.parentId ?? undefined
      )
      setBusy(false)
      if (!result.success) {
        toast.error(result.message || t('lora.folderManage.createFailed'))
        return
      }
    }

    await loadFolders()
  }, [editing, loadFolders, t])

  const cancelEditing = useCallback(() => setEditing(null), [])

  const confirmDelete = useCallback(async () => {
    if (!pendingDelete) return
    setBusy(true)
    const result = await bridgeService.loraDeleteFolder(pendingDelete.id)
    setBusy(false)
    if (!result.success) {
      toast.error(result.message || t('lora.folderManage.deleteFailed'))
      return
    }
    if (selectedFolder === pendingDelete.id) onSelectFolder(null)
    setPendingDelete(null)
    await loadFolders()
  }, [loadFolders, onSelectFolder, pendingDelete, selectedFolder, t])

  const openMenu = useCallback((node: LoraFolderNode, x: number, y: number) => {
    setMenu({ x, y, node })
  }, [])

  return (
    <>
      <SidebarShell
        ref={shellRef}
        storageKey="lora-folder-tree"
        defaultWidth={224}
        minWidth={180}
        maxWidth={480}
        searchPlaceholder={t('lora.sidebar.searchPlaceholder')}
        clearSearchLabel={t('lora.sidebar.clearSearch')}
        noMatchText={(query) => t('lora.sidebar.noMatch', { query })}
        nodes={filterNodes}
        header={
          <div className="flex items-center gap-1">
            {editing?.kind === 'create' && editing.parentId === null ? (
              <div className="flex flex-1 items-center gap-2.5 rounded-md border border-primary/40 bg-primary/5 px-2 py-1">
                <Folder className="size-4 shrink-0 text-primary" />
                <InlineEditInput
                  initial=""
                  placeholder={t('lora.folder.namePlaceholder')}
                  onCommit={commitEditing}
                  onCancel={cancelEditing}
                />
              </div>
            ) : (
              <Button
                variant="ghost"
                size="sm"
                className="flex-1 justify-start gap-1.5 text-xs text-muted-foreground hover:text-foreground"
                disabled={busy}
                onClick={(event) => {
                  const rect = event.currentTarget.getBoundingClientRect()
                  startCreate(null, { x: rect.left, y: rect.bottom + 4 })
                }}
              >
                <Plus className="size-3.5" />
                {t('lora.folder.newRoot')}
              </Button>
            )}
            <Button
              variant="ghost"
              size="icon"
              aria-label={t('lora.sidebar.manageFolders')}
              title={t('lora.sidebar.manageFolders')}
              className="size-7 shrink-0 text-muted-foreground hover:text-foreground"
              onClick={onOpenFolderManage}
            >
              <Settings className="size-3.5" />
            </Button>
          </div>
        }
      >
        {(filter) => (
          <div className="flex flex-col gap-0.5">
            <div
              className={cn(
                'flex cursor-pointer items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-all',
                'border border-transparent',
                selectedFolder === null
                  ? 'bg-primary/10 text-primary font-medium'
                  : 'text-muted-foreground hover:bg-surface-hover hover:text-foreground'
              )}
              onClick={() => onSelectFolder(null)}
            >
              <Layers className="size-4 shrink-0" />
              <span className="flex-1 truncate">{t('lora.allModels')}</span>
            </div>

            <div
              data-folder-id="uncategorized"
              className={cn(
                'flex cursor-pointer items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-all',
                'border border-transparent',
                selectedFolder === 'uncategorized'
                  ? 'bg-primary/10 text-primary font-medium'
                  : 'text-muted-foreground hover:bg-surface-hover hover:text-foreground',
                dropTargetFolderId === 'uncategorized' && 'border-primary border-dashed bg-primary/10'
              )}
              onClick={() => onSelectFolder('uncategorized')}
            >
              <Package className="size-4 shrink-0" />
              <span className="flex-1 truncate">{t('lora.others')}</span>
            </div>

            <div className="mx-3 my-2 h-px bg-border/50" />

            {loading ? (
              <div className="flex items-center justify-center py-4">
                <Loader2 className="size-4 animate-spin text-muted-foreground" />
              </div>
            ) : folders.length === 0 ? (
              <div className="px-4 py-2 text-center text-xs text-muted-foreground">
                {t('lora.sidebar.noFolders')}
              </div>
            ) : (
              folders
                .filter((folder) => filter.isVisible(folder.id))
                .map((folder) => (
                  <FolderItem
                    key={folder.id}
                    node={folder}
                    level={0}
                    selectedFolder={selectedFolder}
                    expandedFolders={expandedFolders}
                    onToggle={handleToggle}
                    onSelect={onSelectFolder}
                    dropTargetFolderId={dropTargetFolderId}
                    filter={filter}
                    editing={editing}
                    onCommitEdit={commitEditing}
                    onCancelEdit={cancelEditing}
                    onOpenMenu={openMenu}
                  />
                ))
            )}
          </div>
        )}
      </SidebarShell>

      {menu && createPortal(
        <div
          data-lora-menu
          className="fixed z-[9999] min-w-[150px] rounded-lg border border-border bg-background p-1 shadow-lg"
          style={{
            left: Math.min(menu.x, window.innerWidth - 180),
            top: Math.min(menu.y, window.innerHeight - 160)
          }}
        >
          <MenuAction
            icon={FolderPlus}
            label={t('lora.folder.newChild')}
            onClick={() => startCreate(menu.node)}
          />
          <MenuAction
            icon={Pencil}
            label={t('lora.folder.rename')}
            onClick={() => startRename(menu.node)}
          />
          <div className="my-1 h-px bg-border/50" />
          <MenuAction
            icon={Trash2}
            label={t('lora.folder.delete')}
            destructive
            onClick={() => {
              const node = menu.node
              setMenu(null)
              setPendingDelete(node)
            }}
          />
        </div>,
        document.body
      )}

      {pathPicker && createPortal(
        <div
          data-lora-menu
          className="fixed z-[9999] min-w-[200px] rounded-lg border border-border bg-background p-1 shadow-lg"
          style={{
            left: Math.min(pathPicker.x, window.innerWidth - 220),
            top: Math.min(pathPicker.y, window.innerHeight - 200)
          }}
        >
          <p className="px-2 py-1 text-xs text-muted-foreground">
            {t('lora.folder.chooseScanPath')}
          </p>
          {scanPaths.map((scanPath) => (
            <MenuAction
              key={scanPath.id}
              icon={Folder}
              label={scanPath.name || scanPath.path}
              onClick={() => {
                setPathPicker(null)
                setEditing({ kind: 'create', parentId: null, scanPathId: scanPath.id })
              }}
            />
          ))}
        </div>,
        document.body
      )}

      <ConfirmDialog
        open={!!pendingDelete}
        onOpenChange={(open) => !open && setPendingDelete(null)}
        title={t('lora.folder.deleteTitle')}
        description={t('lora.folder.deleteConfirm', { name: pendingDelete?.name ?? '' })}
        confirmText={t('common.confirm')}
        cancelText={t('common.cancel')}
        variant="destructive"
        loading={busy}
        onConfirm={confirmDelete}
      />
    </>
  )
}
