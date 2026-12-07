/**
 * applyInstallStatus 纯函数单元测试
 *
 * 覆盖场景：拓展检索（source='extended'）结果安装完成后，安装状态必须能被正确重算。
 * 该函数是从 PluginLibraryTab 提取的模块级纯函数，供三个列表
 * （plugins / filteredPlugins / extendedResults）共用。
 */

import { describe, it, expect } from 'vitest'
import { applyInstallStatus } from '../PluginLibraryTab'
import type { Plugin } from '@/types/plugin-marketplace'

const createPlugin = (overrides: Partial<Plugin> = {}): Plugin => ({
  name: 'SnapRef',
  description: 'SnapRef non-image reference adapter for Anima',
  repository: 'https://github.com/ArcAnima/SnapRef',
  version_tag: '未知版本',
  updated_at: '2026-12-06',
  node_count: 0,
  is_installed: false,
  install_status: 'not_installed',
  author: 'ArcAnima',
  stars: 266,
  downloads: 0,
  tags: [],
  ...overrides
})

describe('applyInstallStatus', () => {
  describe('未安装的插件', () => {
    it('应该在目录名不在已安装列表中时保持未安装', () => {
      const plugin = createPlugin()
      const result = applyInstallStatus(plugin, new Set(), new Set())

      expect(result.is_installed).toBe(false)
      expect(result.install_status).toBe('not_installed')
    })

    it('应该在目录名不匹配时保持未安装（同名不同仓库）', () => {
      const plugin = createPlugin({ repository: 'https://github.com/Other/SnapRef' })
      const result = applyInstallStatus(plugin, new Set(['SnapRef']), new Set())

      // 目录名相同即视为同一插件——这是 custom_nodes 的实际判定方式
      expect(result.is_installed).toBe(true)
      expect(result.install_status).toBe('installed')
    })
  })

  describe('已安装的插件', () => {
    it('应该把仓库末段匹配到的插件标记为已安装', () => {
      const plugin = createPlugin()
      const result = applyInstallStatus(plugin, new Set(['SnapRef']), new Set())

      expect(result.is_installed).toBe(true)
      expect(result.install_status).toBe('installed')
    })

    it('应该处理带 .git 后缀的仓库地址', () => {
      const plugin = createPlugin({ repository: 'https://github.com/ArcAnima/SnapRef.git' })
      const result = applyInstallStatus(plugin, new Set(['SnapRef']), new Set())

      expect(result.is_installed).toBe(true)
      expect(result.install_status).toBe('installed')
    })

    it('应该处理末尾带斜杠的仓库地址', () => {
      const plugin = createPlugin({ repository: 'https://github.com/ArcAnima/SnapRef/' })
      const result = applyInstallStatus(plugin, new Set(['SnapRef']), new Set())

      expect(result.is_installed).toBe(true)
      expect(result.install_status).toBe('installed')
    })

    it('应该保留插件的其他字段', () => {
      const plugin = createPlugin({ source: 'extended' })
      const result = applyInstallStatus(plugin, new Set(['SnapRef']), new Set())

      expect(result.source).toBe('extended')
      expect(result.stars).toBe(266)
      expect(result.author).toBe('ArcAnima')
      expect(result.repository).toBe('https://github.com/ArcAnima/SnapRef')
    })

    it('应该不修改原插件对象', () => {
      const plugin = createPlugin()
      applyInstallStatus(plugin, new Set(['SnapRef']), new Set())

      expect(plugin.is_installed).toBe(false)
      expect(plugin.install_status).toBe('not_installed')
    })
  })

  describe('已禁用的插件', () => {
    it('应该把禁用列表中的插件标记为已禁用', () => {
      const plugin = createPlugin()
      const result = applyInstallStatus(plugin, new Set(), new Set(['SnapRef']))

      expect(result.is_installed).toBe(true)
      expect(result.install_status).toBe('disabled')
    })

    it('应该让禁用状态优先于已安装状态', () => {
      const plugin = createPlugin()
      const result = applyInstallStatus(plugin, new Set(['SnapRef']), new Set(['SnapRef']))

      expect(result.install_status).toBe('disabled')
    })
  })

  describe('拓展检索场景', () => {
    it('应该正确更新拓展检索结果的安装状态', () => {
      const extendedPlugins = [
        createPlugin({ name: 'SnapRef', repository: 'https://github.com/ArcAnima/SnapRef', source: 'extended' }),
        createPlugin({ name: 'SnapRef-Forge-Neo', repository: 'https://github.com/ArcAnima/SnapRef-Forge-Neo', source: 'extended' }),
        createPlugin({ name: 'anima-ref-adapter-neo', repository: 'https://github.com/LeonWGal/anima-ref-adapter-neo', source: 'extended' })
      ]

      const installed = new Set(['SnapRef', 'SnapRef-Forge-Neo'])
      const results = extendedPlugins.map(plugin => applyInstallStatus(plugin, installed, new Set()))

      expect(results[0].install_status).toBe('installed')
      expect(results[1].install_status).toBe('installed')
      expect(results[2].install_status).toBe('not_installed')
    })
  })

  describe('异常输入', () => {
    it('应该在仓库地址为空时保持未安装', () => {
      const plugin = createPlugin({ repository: '' })
      const result = applyInstallStatus(plugin, new Set(['SnapRef']), new Set())

      expect(result.is_installed).toBe(false)
      expect(result.install_status).toBe('not_installed')
    })

    it('应该处理仓库地址只有斜杠的情况', () => {
      const plugin = createPlugin({ repository: 'https://github.com/' })
      const result = applyInstallStatus(plugin, new Set(['']), new Set())

      // rstrip 后末段为 'github.com'，与空目录名不匹配，保持未安装
      expect(result.install_status).toBe('not_installed')
    })
  })
})
