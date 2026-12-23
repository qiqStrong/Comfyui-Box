/**
 * 侧边栏组件
 * 基于 shadcn/ui Sidebar（Radix 版）实现两级分组菜单：
 * - 一级：分组（MENU_GROUPS），可折叠并持久化展开状态
 * - 二级：模块菜单项（MODULE_REGISTRY），保留拖拽排序、启用开关、徽标与折叠提示
 */

import { createElement, useState, useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useLocation } from 'react-router-dom'
import * as Icons from 'lucide-react'
import { ChevronDown, ChevronLeft, ChevronRight, X, ExternalLink, Copy, Github } from 'lucide-react'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@radix-ui/react-collapsible'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/Button'
import { Popover, PopoverTrigger, PopoverContent } from '@/components/ui/popover'
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  useSidebar,
} from '@/components/ui/sidebar'
import { MODULE_REGISTRY, ModuleMetadata } from '@/types/module'
import { useModuleConfigStore } from '@/stores/useModuleConfigStore'
import { useNavigationGuard } from '@/contexts/NavigationGuardContext'
import { usePluginUpdateBadgeStore } from '@/stores/usePluginUpdateBadgeStore'
import { useAppUpdateStore } from '@/stores/useAppUpdateStore'
import { useEnvStore } from '@/stores/useEnvStore'
import { useProcessStore } from '@/stores/useProcessStore'
import { bridgeService } from '@/services/bridge'

import { useToast } from '@/hooks/useToast'
import { useWindowDrag } from '@/hooks/useWindowDrag'
import { DndContext, closestCenter, KeyboardSensor, PointerSensor, useSensor, useSensors, DragEndEvent } from '@dnd-kit/core'
import { restrictToVerticalAxis, restrictToParentElement } from '@dnd-kit/modifiers'
import { SortableContext, sortableKeyboardCoordinates, verticalListSortingStrategy, useSortable } from '@dnd-kit/sortable'
import {
  buildMenuGroups,
  loadGroupExpandedState,
  saveGroupExpandedState,
} from './sidebarMenuConfig'

const FIXED_MODULE_IDS = ['home', 'workspace', 'terminal']
const FOOTER_MODULE_IDS = ['env-manage', 'system-settings', 'about']
const APP_NAME = 'Comfyui-Box'

type LucideIconMap = Record<string, React.ComponentType<{ className?: string }>>

function renderIcon(name: string, className?: string) {
  const IconComponent = (Icons as unknown as LucideIconMap)[name] || Icons.Circle
  return createElement(IconComponent, { className })
}

interface SidebarModuleItemProps {
  module: ModuleMetadata
  isActive: boolean
  isCollapsed: boolean
  onNavigate: (path: string, moduleId: string) => void
  showPluginBadge?: boolean
  updateCount?: number
  showAppUpdateBadge?: boolean
  showCloseButton?: boolean
  onClose?: () => void
}

function SidebarModuleItem({
  module,
  isActive,
  isCollapsed,
  onNavigate,
  showPluginBadge = false,
  updateCount = 0,
  showAppUpdateBadge = false,
  showCloseButton = false,
  onClose,
}: SidebarModuleItemProps) {
  const { t } = useTranslation()
  const moduleName = t(`nav.${module.id}`)
  const hasBadge = showPluginBadge || showAppUpdateBadge

  const handleClick = (event: React.MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault()
    onNavigate(module.path, module.id)
  }

  return (
    <>
      <SidebarMenuButton
        asChild
        isActive={isActive}
        tooltip={moduleName}
        className={cn(!isCollapsed && (hasBadge ? 'pr-12' : 'pr-3'))}
      >
        <a href={module.path} onClick={handleClick} aria-current={isActive ? 'page' : undefined}>
          {isActive && (
            <span className="absolute left-0 top-1/2 h-4 w-[3px] -translate-y-1/2 rounded-r-full bg-primary" />
          )}
          {renderIcon(module.icon, 'size-4 shrink-0')}
          {!isCollapsed && <span className="flex-1 truncate">{moduleName}</span>}

          {isCollapsed && showPluginBadge && (
            <span className="pointer-events-none absolute right-0.5 top-0.5 z-10 flex size-4 items-center justify-center rounded-full bg-destructive text-[10px] font-semibold text-destructive-foreground shadow-sm">
              {updateCount}
            </span>
          )}
          {isCollapsed && showAppUpdateBadge && (
            <span className="pointer-events-none absolute right-1 top-1 z-10 flex size-2.5 rounded-full bg-success shadow-sm" />
          )}
        </a>
      </SidebarMenuButton>

      {!isCollapsed && showPluginBadge && (
        <SidebarMenuBadge className="h-4 min-w-[18px] bg-destructive px-1.5 text-[10px] text-destructive-foreground shadow-none">
          {updateCount}
        </SidebarMenuBadge>
      )}
      {!isCollapsed && showAppUpdateBadge && (
        <SidebarMenuBadge className="h-4 bg-success/15 px-1.5 text-[10px] text-success shadow-none">
          {t('sidebar.newVersion')}
        </SidebarMenuBadge>
      )}

      {/* 关闭工作台按钮 - 幽灵按钮样式，默认隐藏，悬停显示 */}
      {showCloseButton && !isCollapsed && (
        <Button
          onClick={(e) => {
            e.preventDefault()
            e.stopPropagation()
            onClose?.()
          }}
          variant="ghost"
          size="icon"
          className="absolute right-1 top-1/2 z-10 size-6 -translate-y-1/2 rounded-md text-muted-foreground opacity-0 transition-opacity duration-200 hover:bg-muted hover:text-foreground group-hover/menu-item:opacity-100"
          title={t('workspace.closeWorkspace')}
        >
          <X className="size-4" />
        </Button>
      )}
    </>
  )
}

function SortableModuleItem(props: SidebarModuleItemProps) {
  const { module } = props
  const {
    attributes,
    listeners,
    setNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id: module.id })

  const style = {
    transform: transform ? `translate3d(0, ${transform.y}px, 0)` : undefined,
    transition: isDragging ? 'none' : transition,
    zIndex: isDragging ? 50 : undefined,
  }

  return (
    <SidebarMenuItem
      ref={setNodeRef}
      style={style}
      {...attributes}
      {...listeners}
      className={cn(
        'touch-none transition-shadow duration-200',
        isDragging && 'z-50 opacity-50'
      )}
    >
      <SidebarModuleItem {...props} />
    </SidebarMenuItem>
  )
}

function SidebarBody() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const { success } = useToast()
  const [githubPopoverOpen, setGithubPopoverOpen] = useState(false)
  const { isModuleEnabled, modules, reorderModules, saveConfig } = useModuleConfigStore()
  const { currentEnvId } = useEnvStore()
  const markAsViewed = usePluginUpdateBadgeStore((state) => state.markAsViewed)
  const badgeEnabled = usePluginUpdateBadgeStore((state) => state.badgeEnabled)
  const badgeState = usePluginUpdateBadgeStore((state) => state.badgeStates[currentEnvId || '__global__'])
  const updateCount = badgeState?.updateCount ?? 0
  const hasViewed = badgeState?.hasViewed ?? false
  const { hasUpdate: appHasUpdate, hasViewed: appHasViewed, markAsViewed: markAppUpdateAsViewed } = useAppUpdateStore()
  const { showWorkspaceIframe, setShowWorkspaceIframe } = useProcessStore()
  const { isCollapsed, toggleSidebar } = useSidebar()
  const [appVersion, setAppVersion] = useState('')
  const [expandedGroups, setExpandedGroups] = useState<Record<string, boolean>>(() => loadGroupExpandedState())
  // 侧栏顶部品牌区可拖动窗口；按钮/链接由 useWindowDrag 内部排除
  const { onMouseDown: handleHeaderMouseDown } = useWindowDrag(true)

  useEffect(() => {
    bridgeService.getAppVersion()
      .then((version) => setAppVersion(version.trim()))
      .catch(() => setAppVersion(''))
  }, [])

  let canNavigate: (path: string) => boolean
  try {
    const guard = useNavigationGuard()
    canNavigate = guard.canNavigate
  } catch {
    canNavigate = () => true
  }

  const sensors = useSensors(
    useSensor(PointerSensor, {
      activationConstraint: {
        delay: 500,
        tolerance: 8,
      },
    }),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    })
  )

  const enabledModules = Object.values(MODULE_REGISTRY)
    .filter((module) => isModuleEnabled(module.id))
    .sort((left, right) => {
      const orderLeft = modules[left.id]?.order ?? left.order
      const orderRight = modules[right.id]?.order ?? right.order
      return orderLeft - orderRight
    })

  const fixedModules = enabledModules.filter((module) => FIXED_MODULE_IDS.includes(module.id))
  const scrollableModules = enabledModules.filter(
    (module) => !FIXED_MODULE_IDS.includes(module.id) && !FOOTER_MODULE_IDS.includes(module.id)
  )
  const footerModules = enabledModules.filter((module) => FOOTER_MODULE_IDS.includes(module.id))
  const menuGroups = buildMenuGroups(scrollableModules)

  // 当前路由落在被折叠的分组内时自动展开，避免页面可见但菜单项找不到
  const activeGroupId = menuGroups.find((group) =>
    group.modules.some((module) => module.path === location.pathname)
  )?.id

  useEffect(() => {
    if (!activeGroupId) return
    setExpandedGroups((previous) => {
      if (previous[activeGroupId] !== false) return previous
      const next = { ...previous, [activeGroupId]: true }
      saveGroupExpandedState(next)
      return next
    })
  }, [activeGroupId])

  const toggleGroup = (groupId: string) => {
    setExpandedGroups((previous) => {
      const isExpanded = previous[groupId] !== false
      const next = { ...previous, [groupId]: !isExpanded }
      saveGroupExpandedState(next)
      return next
    })
  }

  const handleDragEnd = async (event: DragEndEvent) => {
    const { active, over } = event
    if (!over || active.id === over.id) return

    // 只允许同分组内排序，跨分组拖拽不改变模块归属
    const activeModule = MODULE_REGISTRY[active.id as string]
    const overModule = MODULE_REGISTRY[over.id as string]
    if (!activeModule || !overModule || activeModule.menuGroup !== overModule.menuGroup) return

    reorderModules(active.id as string, over.id as string)
    await saveConfig()
  }

  const handleNavigate = (path: string, moduleId: string) => {
    if (moduleId === 'plugin-manage') {
      markAsViewed(currentEnvId)
    }

    if (moduleId === 'about') {
      markAppUpdateAsViewed()
    }

    if (canNavigate(path)) {
      navigate(path)
    }
  }

  const showPluginBadge = badgeEnabled && updateCount > 0 && !hasViewed
  const showAppUpdateBadge = appHasUpdate && !appHasViewed

  return (
    <>
      <SidebarHeader
        className={cn(
          'select-none gap-0',
          isCollapsed ? 'items-center px-0 pb-4 pt-6' : 'px-[15px] pb-4 pt-6'
        )}
      >
        <div
          className={cn(
            'flex items-center gap-3 app-drag-region',
            isCollapsed ? 'justify-center' : 'justify-start'
          )}
          onMouseDown={handleHeaderMouseDown}
        >
          <div className="size-8 shrink-0 overflow-hidden rounded-lg">
            <img
              src="/logo/app-icon.png"
              alt="Comfyui-Box"
              className="size-full object-cover"
            />
          </div>

          {!isCollapsed && (
            <div className="flex min-w-0 flex-col overflow-hidden">
              <span className="truncate text-base font-bold tracking-wide text-foreground">{APP_NAME}</span>
              <div className="mt-0.5 flex items-center gap-1.5">
                {appVersion && (
                  <span className="text-[11px] font-medium text-muted-foreground opacity-70">{appVersion}</span>
                )}
                <Popover open={githubPopoverOpen} onOpenChange={setGithubPopoverOpen}>
                  <PopoverTrigger asChild>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="size-5 rounded p-0.5 transition-all hover:bg-accent"
                      title="GitHub"
                    >
                      <Github className="size-3.5" />
                    </Button>
                  </PopoverTrigger>
                  <PopoverContent align="start" side="bottom" className="min-w-[160px] p-1">
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => {
                        window.open('https://github.com/qiqStrong/Comfyui-Box', '_blank', 'noopener,noreferrer')
                        setGithubPopoverOpen(false)
                      }}
                      className="h-auto w-full justify-start gap-2 rounded px-3 py-2 text-sm font-normal"
                    >
                      <ExternalLink className="size-4" />
                      {t('sidebar.visitGithub')}
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => {
                        navigator.clipboard.writeText('https://github.com/qiqStrong/Comfyui-Box.git')
                        success(t('sidebar.linkCopied'))
                        setGithubPopoverOpen(false)
                      }}
                      className="h-auto w-full justify-start gap-2 rounded px-3 py-2 text-sm font-normal"
                    >
                      <Copy className="size-4" />
                      {t('sidebar.copyLink')}
                    </Button>
                  </PopoverContent>
                </Popover>
              </div>
            </div>
          )}
        </div>
      </SidebarHeader>

      <div
        className={cn(
          'relative shrink-0 flex flex-col gap-0.5',
          isCollapsed ? 'items-center px-2 pt-2' : 'px-3 pt-2',
          !isCollapsed && 'border-b border-sidebar-border/60 pb-2'
        )}
      >
        <SidebarMenu>
          {fixedModules.map((module) => (
            <SidebarMenuItem key={module.id} className="relative">
              <SidebarModuleItem
                module={module}
                isActive={location.pathname === module.path}
                isCollapsed={isCollapsed}
                onNavigate={handleNavigate}
                showCloseButton={module.id === 'workspace' && showWorkspaceIframe}
                onClose={() => setShowWorkspaceIframe(false)}
              />
            </SidebarMenuItem>
          ))}
        </SidebarMenu>

        <Button
          onClick={toggleSidebar}
          variant="outline"
          size="icon"
          className="absolute right-0 top-[calc(50%+60px)] z-20 h-11 w-[22px] -translate-y-1/2 rounded-l-lg rounded-r-none border-r-0 p-0 text-muted-foreground shadow-md hover:w-[26px] hover:text-foreground"
          title={isCollapsed ? t('sidebar.expand') : t('sidebar.collapse')}
        >
          {isCollapsed ? (
            <ChevronRight className="size-4 transition-transform duration-300" />
          ) : (
            <ChevronLeft className="size-4 transition-transform duration-300" />
          )}
        </Button>
      </div>

      <DndContext
        sensors={sensors}
        collisionDetection={closestCenter}
        onDragEnd={handleDragEnd}
        modifiers={[restrictToVerticalAxis, restrictToParentElement]}
      >
        <SidebarContent
          className={cn(
            'flex-1 gap-0 pt-2 pb-3',
            '[&::-webkit-scrollbar]:w-1',
            '[&::-webkit-scrollbar-track]:bg-transparent',
            '[&::-webkit-scrollbar-thumb]:rounded [&::-webkit-scrollbar-thumb]:bg-transparent',
            'hover:[&::-webkit-scrollbar-thumb]:bg-muted-foreground/30',
            '[&::-webkit-scrollbar-thumb:hover]:bg-muted-foreground/50',
            isCollapsed ? 'items-center px-0' : 'px-2'
          )}
        >
          {menuGroups.map((group, index) => {
            const isGroupExpanded = isCollapsed || expandedGroups[group.id] !== false

            return (
              <Collapsible
                key={group.id}
                asChild
                open={isGroupExpanded}
                onOpenChange={() => {
                  if (!isCollapsed) toggleGroup(group.id)
                }}
              >
                <SidebarGroup
                  className={cn(
                    'py-0.5',
                    index > 0 && !isCollapsed && 'mt-1 border-t border-sidebar-border/60 pt-2.5',
                    isCollapsed ? 'px-0' : 'px-1'
                  )}
                >
                  <SidebarGroupLabel asChild>
                    <CollapsibleTrigger
                      type="button"
                      className={cn(
                        'group/trigger flex w-full items-center gap-2 rounded-md px-2 py-1',
                        'text-[11px] font-medium uppercase tracking-wider text-muted-foreground/75',
                        'transition-colors hover:text-foreground',
                        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring'
                      )}
                    >
                      <span className="flex-1 truncate text-left">{t(group.labelKey)}</span>
                      <ChevronDown
                        className={cn(
                          'size-3 shrink-0 opacity-70 transition-transform duration-200',
                          !isGroupExpanded && '-rotate-90'
                        )}
                      />
                    </CollapsibleTrigger>
                  </SidebarGroupLabel>

                  <CollapsibleContent>
                    <SidebarGroupContent>
                      <SortableContext
                        items={group.modules.map((module) => module.id)}
                        strategy={verticalListSortingStrategy}
                      >
                        <SidebarMenu>
                          {group.modules.map((module) => (
                            <SortableModuleItem
                              key={module.id}
                              module={module}
                              isActive={location.pathname === module.path}
                              isCollapsed={isCollapsed}
                              onNavigate={handleNavigate}
                              showPluginBadge={module.id === 'plugin-manage' && showPluginBadge}
                              updateCount={updateCount}
                            />
                          ))}
                        </SidebarMenu>
                      </SortableContext>
                    </SidebarGroupContent>
                  </CollapsibleContent>
                </SidebarGroup>
              </Collapsible>
            )
          })}
        </SidebarContent>
      </DndContext>

      <SidebarFooter
        className={cn(
          'gap-1 border-t border-sidebar-border bg-muted/50',
          isCollapsed ? 'items-center px-2 py-3' : 'px-3 py-3'
        )}
      >
        <SidebarMenu>
          {footerModules.map((module) => (
            <SidebarMenuItem key={module.id} className="relative">
              <SidebarModuleItem
                module={module}
                isActive={location.pathname === module.path}
                isCollapsed={isCollapsed}
                onNavigate={handleNavigate}
                showAppUpdateBadge={module.id === 'about' && showAppUpdateBadge}
              />
            </SidebarMenuItem>
          ))}
        </SidebarMenu>
      </SidebarFooter>
    </>
  )
}

export function SideBar() {
  const [isCollapsed, setIsCollapsed] = useState(false)

  return (
    <SidebarProvider open={!isCollapsed} onOpenChange={(open) => setIsCollapsed(!open)}>
      <Sidebar collapsible="icon">
        <SidebarBody />
      </Sidebar>
    </SidebarProvider>
  )
}
