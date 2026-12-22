/**
 * 侧边栏两级菜单的纯数据构建逻辑
 * 与组件解耦，便于单测覆盖分组、排序和折叠态持久化
 */

import { MENU_GROUPS, type MenuGroupId, type ModuleMetadata } from '@/types/module'

export const SIDEBAR_GROUP_STORAGE_KEY = 'sidebar:menu-groups:expanded'

export interface SidebarMenuGroup {
  id: MenuGroupId
  labelKey: string
  icon: string
  order: number
  modules: ModuleMetadata[]
}

/**
 * 把已启用模块按 MENU_GROUPS 顺序装配为「分组 → 模块」两级结构
 * 空分组会被过滤，模块顺序保持入参顺序（调用方已按 order 排好）
 */
export function buildMenuGroups(enabledModules: ModuleMetadata[]): SidebarMenuGroup[] {
  return [...MENU_GROUPS]
    .sort((left, right) => left.order - right.order)
    .map((group) => ({
      id: group.id,
      labelKey: group.labelKey,
      icon: group.icon,
      order: group.order,
      modules: enabledModules.filter((module) => module.menuGroup === group.id),
    }))
    .filter((group) => group.modules.length > 0)
}

/**
 * 读取分组展开状态，缺省全部展开
 */
export function loadGroupExpandedState(): Record<string, boolean> {
  try {
    const raw = window.localStorage.getItem(SIDEBAR_GROUP_STORAGE_KEY)
    if (!raw) return {}
    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
    return Object.fromEntries(
      Object.entries(parsed as Record<string, unknown>).filter(
        (entry): entry is [string, boolean] => typeof entry[1] === 'boolean'
      )
    )
  } catch {
    return {}
  }
}

/**
 * 持久化分组展开状态（失败不影响菜单使用）
 */
export function saveGroupExpandedState(state: Record<string, boolean>): void {
  try {
    window.localStorage.setItem(SIDEBAR_GROUP_STORAGE_KEY, JSON.stringify(state))
  } catch {
    // 存储不可用时静默降级为仅本次会话有效
  }
}
