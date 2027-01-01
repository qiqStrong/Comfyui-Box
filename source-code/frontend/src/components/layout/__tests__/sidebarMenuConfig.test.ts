/**
 * 侧边栏菜单分组构建逻辑单测
 */

import { describe, it, expect } from 'vitest'
import { MODULE_REGISTRY, MENU_GROUPS, type ModuleMetadata } from '@/types/module'
import { buildMenuGroups } from '../sidebarMenuConfig'

const FIXED_OR_FOOTER_IDS = ['home', 'workspace', 'terminal', 'env-manage', 'system-settings', 'about']

describe('sidebarMenuConfig - 两级菜单分组', () => {
  it('所有可滚动菜单模块都配置了合法的 menuGroup', () => {
    const groupIds = new Set(MENU_GROUPS.map((group) => group.id))

    Object.values(MODULE_REGISTRY)
      .filter((module) => !FIXED_OR_FOOTER_IDS.includes(module.id))
      .forEach((module) => {
        expect(module.menuGroup, `模块 ${module.id} 缺少 menuGroup`).toBeDefined()
        expect(groupIds.has(module.menuGroup!)).toBe(true)
      })
  })

  it('分组 ID 唯一且顺序稳定', () => {
    const ids = MENU_GROUPS.map((group) => group.id)
    expect(new Set(ids).size).toBe(ids.length)

    const ordered = [...MENU_GROUPS].sort((left, right) => left.order - right.order)
    expect(ordered.map((group) => group.id)).toEqual(['environment', 'plugins', 'creation', 'monitoring'])
  })

  it('按分组装配模块并过滤空分组', () => {
    const modules = Object.values(MODULE_REGISTRY).filter(
      (module) => !FIXED_OR_FOOTER_IDS.includes(module.id)
    )

    const groups = buildMenuGroups(modules)
    expect(groups.map((group) => group.id)).toEqual(['environment', 'plugins', 'creation', 'monitoring'])
    expect(groups.find((group) => group.id === 'environment')?.modules.map((m) => m.id)).toEqual([
      'version-manage',
      'dependency-manage',
    ])
    expect(groups.find((group) => group.id === 'plugins')?.modules.map((m) => m.id)).toEqual([
      'plugin-manage',
      'plugin-market',
    ])
    expect(groups.find((group) => group.id === 'creation')?.modules.map((m) => m.id)).toEqual([
      'model-manage',
      'ai-assistant',
      'workflow-manage',
      'prompt-manage',
      'output-gallery',
      'tela-config',
    ])
    expect(groups.find((group) => group.id === 'monitoring')?.modules.map((m) => m.id)).toEqual([
      'monitor-center',
      'log-center',
    ])

    const onlyMonitoring: ModuleMetadata[] = [MODULE_REGISTRY['monitor-center']]
    expect(buildMenuGroups(onlyMonitoring).map((group) => group.id)).toEqual(['monitoring'])
    expect(buildMenuGroups([])).toEqual([])
  })
})
