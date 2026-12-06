/**
 * 插件侧边栏组件
 *
 * 显示插件列表，用于过滤依赖列表。侧栏的调宽 / 检索 / 滚动统一走 SidebarShell，
 * 这里只负责渲染插件项（图标、计数、选中态）。
 */

import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/Button'
import { SidebarShell } from '@/components/common/SidebarShell'
import { HighlightedText } from '@/components/common/HighlightedText'

export interface Plugin {
  name: string
  path: string
  hasRequirements: boolean
  dependencyCount: number
}

interface PluginSidebarProps {
  plugins: Plugin[]
  selectedPlugin: string | null
  onSelect: (pluginName: string | null) => void
  dependencyCounts: Record<string, number>
  loading?: boolean
}

export default function PluginSidebar({
  plugins,
  selectedPlugin,
  onSelect,
  dependencyCounts,
  loading = false
}: PluginSidebarProps) {
  const { t } = useTranslation()

  // 固定选项（核心 / 全部）是导航入口，不参与检索过滤
  const fixedOptions = [
    { id: 'core', label: t('dependency.pluginList.core'), count: dependencyCounts['core'] || 0 },
    { id: 'all', label: t('dependency.pluginList.all'), count: dependencyCounts['all'] || 0 }
  ]

  const sortedPlugins = useMemo(
    () => [...plugins].sort((a, b) => a.name.localeCompare(b.name)),
    [plugins]
  )

  const filterNodes = useMemo(
    () => sortedPlugins.map((plugin) => ({ id: plugin.name, name: plugin.name, parentId: null })),
    [sortedPlugins]
  )

  const itemClass = cn(
    'h-auto w-full justify-start gap-2 rounded-md px-3 py-2 text-left text-sm font-normal',
    'text-content-primary hover:bg-accent hover:text-accent-foreground'
  )

  return (
    <SidebarShell
      storageKey="dependency-plugin-list"
      defaultWidth={256}
      minWidth={200}
      maxWidth={420}
      title={t('dependency.pluginList.title')}
      searchPlaceholder={t('dependency.pluginList.searchPlaceholder')}
      clearSearchLabel={t('dependency.pluginList.clearSearch')}
      noMatchText={(query) => t('dependency.pluginList.noMatch', { query })}
      nodes={filterNodes}
      header={
        <div className="space-y-1">
          {fixedOptions.map((option) => (
            <Button
              key={option.id}
              variant="ghost"
              onClick={() => onSelect(option.id)}
              className={cn(
                itemClass,
                selectedPlugin === option.id && 'bg-primary/10 text-primary font-medium'
              )}
            >
              <span>{option.label}</span>
              <span className={cn(
                'ml-auto rounded-full px-2 py-0.5 text-xs',
                selectedPlugin === option.id
                  ? 'bg-primary/20 text-primary'
                  : 'bg-muted text-content-muted'
              )}>
                {option.count}
              </span>
            </Button>
          ))}
        </div>
      }
    >
      {(filter) => (
        <div className="space-y-1">
          {loading ? (
            <div className="px-3 py-2 text-sm text-content-muted">
              {t('dependency.pluginList.loading')}
            </div>
          ) : sortedPlugins.length === 0 ? (
            <div className="px-3 py-2 text-sm text-content-muted">
              {t('dependency.pluginList.empty')}
            </div>
          ) : (
            sortedPlugins
              .filter((plugin) => filter.isVisible(plugin.name))
              .map((plugin) => (
                <Button
                  key={plugin.name}
                  variant="ghost"
                  onClick={() => onSelect(plugin.name)}
                  className={cn(
                    itemClass,
                    selectedPlugin === plugin.name && 'bg-primary/10 text-primary font-medium'
                  )}
                  title={plugin.name}
                >
                  <span className="flex-1 truncate">
                    <HighlightedText
                      text={plugin.name}
                      indices={filter.matchIndices(plugin.name)}
                    />
                  </span>
                  {plugin.dependencyCount > 0 && (
                    <span className={cn(
                      'ml-auto flex-shrink-0 rounded-full px-2 py-0.5 text-xs',
                      selectedPlugin === plugin.name
                        ? 'bg-primary/20 text-primary'
                        : 'bg-muted text-content-muted'
                    )}>
                      {plugin.dependencyCount}
                    </span>
                  )}
                </Button>
              ))
          )}
        </div>
      )}
    </SidebarShell>
  )
}
