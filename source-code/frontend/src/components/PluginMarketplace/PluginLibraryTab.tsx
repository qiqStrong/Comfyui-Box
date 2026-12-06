/**
 * 插件库选项卡组件
 * 
 * 显示全量插件列表，支持搜索、过滤和分页加载
 * 采用 Glassmorphism 风格
 */

import React, { useState, useEffect, useCallback, useRef, useMemo, forwardRef, useImperativeHandle } from 'react'
import { useTranslation } from 'react-i18next'
import { Loader2, Search, AlertCircle, ChevronLeft, ChevronRight, ExternalLink, Download, Check, Ban, Clock, ArrowLeft, Sparkles, X } from 'lucide-react'
import { VirtualPluginGrid } from './VirtualPluginGrid'
import { pluginMarketplaceService } from '@/services/pluginMarketplaceService'
import { Plugin, PluginLibraryTabProps, InstallStatusType } from '@/types/plugin-marketplace'
import { Input } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'
import { useEnvStore } from '@/stores/useEnvStore'

interface PluginLibraryTabState {
  plugins: Plugin[]
  filteredPlugins: Plugin[]
  searchKeyword: string
  githubUrl: string
  currentPage: number
  pageSize: number
  isLoading: boolean
  error: string | null
  selectedPlugin: Plugin | null
}

/**
 * 多字段匹配 + 相关性评分：名称、仓库地址、作者、标签或简介包含关键词（不区分大小写）。
 * 返回分数，0 表示不匹配；分数越高越相关。
 * 排序规则：name 精确 > name 前缀 > repository > name 子串 > author > tags > description
 */
function getRelevanceScore(plugin: Plugin, keyword: string): number {
  const kw = String(keyword || '').trim().toLowerCase()
  if (!kw) return 1 // 空关键词：所有插件都算匹配，统一分数
  const name = String(plugin.name || '').toLowerCase()
  const description = String(plugin.description || '').toLowerCase()
  const repository = String(plugin.repository || '').toLowerCase()
  const author = String(plugin.author || '').toLowerCase()
  const tags = Array.isArray(plugin.tags) ? plugin.tags : []
  const tagText = tags.map(t => String(t || '').toLowerCase()).join(' ')

  // name 精确匹配（最高优先级）
  if (name === kw) return 100
  // name 前缀匹配
  if (name.startsWith(kw)) return 80
  // repository URL 包含关键词
  if (repository.includes(kw)) return 60
  // name 子串匹配
  if (name.includes(kw)) return 50
  // author 包含关键词
  if (author.includes(kw)) return 40
  // tags 包含关键词
  if (tagText.includes(kw)) return 30
  // description 子串匹配（最低优先级）
  if (description.includes(kw)) return 10
  return 0
}

/** 兼容旧调用：返回是否匹配 */
function matchesKeyword(plugin: Plugin, keyword: string): boolean {
  return getRelevanceScore(plugin, keyword) > 0
}

/** 缓存状态：用于顶部提示条 */
interface CacheState {
  /** 数据是否来自已过期的缓存 */
  stale: boolean
  /** 缓存写入时间戳（秒），0 表示没有缓存信息 */
  cachedAt: number
  /** 是否正在后台更新 */
  refreshing: boolean
  /** 非致命提示 */
  warning?: string
}

export const PluginLibraryTab = forwardRef<{ refresh: () => Promise<void>; updateInstallationStatus: () => void }, PluginLibraryTabProps>(({
  autoInstallDeps,
  onInstallStart,
  installingPluginName,
  sortMode
}, ref) => {
  const { t } = useTranslation()
  const { currentEnvId } = useEnvStore()
  
  const [state, setState] = useState<PluginLibraryTabState>({
    plugins: [],
    filteredPlugins: [],
    searchKeyword: '',
    githubUrl: '',
    currentPage: 1,
    pageSize: 20,
    isLoading: false,
    error: null,
    selectedPlugin: null
  })

  const scrollContainerRef = useRef<HTMLDivElement>(null)
  const [containerSize, setContainerSize] = useState({ width: 0, height: 0 })

  useEffect(() => {
    const container = scrollContainerRef.current
    if (!container) return

    const updateSize = () => {
      const rect = container.getBoundingClientRect()
      setContainerSize({
        width: Math.floor(rect.width),
        height: Math.floor(rect.height)
      })
    }

    updateSize()
    const resizeObserver = new ResizeObserver(updateSize)
    resizeObserver.observe(container)

    return () => resizeObserver.disconnect()
  }, [state.filteredPlugins.length])

  const [cacheState, setCacheState] = useState<CacheState>({
    stale: false,
    cachedAt: 0,
    refreshing: false
  })

  /**
   * 两阶段搜索状态：
   * - searchPhase 'initial'：仅基于已加载列表做初步检索（快、省资源）
   * - searchPhase 'extended'：用户点击「拓展检索」后，通过 GitHub Search API 获取市场未收录的插件
   */
  const [searchPhase, setSearchPhase] = useState<'initial' | 'extended'>('initial')
  const [isExtendedSearching, setIsExtendedSearching] = useState(false)
  /** 拓展检索返回的市场未收录插件（source='extended'） */
  const [extendedResults, setExtendedResults] = useState<Plugin[]>([])

  /**
   * 用新数据替换列表，但保留用户当前的搜索词和页码
   * （后台刷新完成时不应该把用户从第 5 页弹回第 1 页）
   */
  const applyPluginsPreservingView = useCallback((plugins: Plugin[]) => {
    setState(prev => {
      const keyword = String(prev.searchKeyword || '').trim().toLowerCase()
      const filtered = keyword ? plugins.filter(plugin => matchesKeyword(plugin, keyword)) : plugins
      return { ...prev, plugins, filteredPlugins: filtered, isLoading: false }
    })
  }, [])

  /**
   * 后台拉取最新列表
   *
   * 拉取失败时后端会保留旧缓存并回传旧数据，所以这里不需要清空界面。
   */
  const refreshInBackground = useCallback(async () => {
    setCacheState(prev => ({ ...prev, refreshing: true, warning: undefined }))

    try {
      const result = await pluginMarketplaceService.refreshPlugins()
      const plugins = result.plugins || []

      if (result.success && plugins.length > 0) {
        applyPluginsPreservingView(plugins)
        setCacheState({
          stale: Boolean(result.stale),
          cachedAt: result.cached_at || 0,
          refreshing: false,
          warning: result.warning
        })
      } else {
        setCacheState(prev => ({
          ...prev,
          refreshing: false,
          warning: result.warning || result.error_message || t('plugin.marketplace.refreshFailedKeepCache')
        }))
      }
    } catch (error) {
      console.error('[PluginLibraryTab] 后台刷新插件列表失败:', error)
      setCacheState(prev => ({ ...prev, refreshing: false }))
    }
  }, [applyPluginsPreservingView, t])

  const loadPlugins = useCallback(async (useCache: boolean = true) => {
    setState(prev => ({ ...prev, isLoading: true, error: null }))

    try {
      const response = await pluginMarketplaceService.getPlugins(useCache)

      if (response.success && response.plugins) {
        setState(prev => ({
          ...prev,
          plugins: response.plugins || [],
          filteredPlugins: response.plugins || [],
          isLoading: false,
          currentPage: 1
        }))
        setCacheState({
          stale: Boolean(response.stale),
          cachedAt: response.cached_at || 0,
          refreshing: false,
          warning: response.warning
        })

        // 缓存已过期：先把旧列表展示出来，再静默拉新数据
        if (useCache && response.stale) {
          void refreshInBackground()
        }
      } else {
        setState(prev => ({
          ...prev,
          isLoading: false,
          error: response.error_message || t('plugin.marketplace.loadFailed')
        }))
      }
    } catch (_error) {
      setState(prev => ({
        ...prev,
        isLoading: false,
        error: t('plugin.marketplace.loadFailedRetry')
      }))
    }
  }, [refreshInBackground, t])

  useEffect(() => {
    loadPlugins(true)
  }, [loadPlugins])
  
  useEffect(() => {
    if (currentEnvId) {
      updateInstallationStatus()
    }
  }, [currentEnvId])

  const updateInstallationStatus = useCallback(async () => {
    try {
      const response = await pluginMarketplaceService.getInstalledPluginsStatus()
      
      if (!response.success) return
      
      const installedPluginNames = new Set(response.installed_plugins)
      const disabledPluginNames = new Set(response.disabled_plugins)
      
      setState(prev => {
        const updatedPlugins = prev.plugins.map(plugin => {
          const repoUrl = plugin.repository || ''
          const pluginName = repoUrl.split('/').pop()?.replace('.git', '') || ''
          const isDisabled = disabledPluginNames.has(pluginName)
          const isInstalled = installedPluginNames.has(pluginName)
          
          const installStatus: InstallStatusType = isDisabled ? 'disabled' : (isInstalled ? 'installed' : 'not_installed')
          
          return { 
            ...plugin, 
            is_installed: isInstalled || isDisabled,
            install_status: installStatus
          }
        })
        
        const updatedFilteredPlugins = prev.filteredPlugins.map(plugin => {
          const repoUrl = plugin.repository || ''
          const pluginName = repoUrl.split('/').pop()?.replace('.git', '') || ''
          const isDisabled = disabledPluginNames.has(pluginName)
          const isInstalled = installedPluginNames.has(pluginName)
          
          const installStatus: InstallStatusType = isDisabled ? 'disabled' : (isInstalled ? 'installed' : 'not_installed')
          
          return { 
            ...plugin, 
            is_installed: isInstalled || isDisabled,
            install_status: installStatus
          }
        })
        
        return { ...prev, plugins: updatedPlugins, filteredPlugins: updatedFilteredPlugins }
      })
    } catch (error) {
      console.error('[PluginLibraryTab] 更新插件安装状态失败:', error)
    }
  }, [])

  useImperativeHandle(ref, () => ({
    refresh: () => refreshInBackground(),
    updateInstallationStatus: () => updateInstallationStatus()
  }), [refreshInBackground, updateInstallationStatus])

  const handleSearch = useCallback(() => {
    const keywordStr = String(state.searchKeyword || '').trim().toLowerCase()

    if (!keywordStr) {
      setSearchPhase('initial')
      setExtendedResults([])
      setState(prev => ({ ...prev, filteredPlugins: prev.plugins, currentPage: 1 }))
      return
    }

    const filtered = state.plugins.filter(plugin => matchesKeyword(plugin, keywordStr))

    setState(prev => ({ ...prev, filteredPlugins: filtered, currentPage: 1 }))
    // 新的初步检索：重置拓展阶段，让用户可以再次触发拓展检索；同时清空旧的拓展结果
    setSearchPhase('initial')
    setExtendedResults([])
  }, [state.searchKeyword, state.plugins])

  /**
   * 拓展检索：通过 GitHub Search API 获取市场未收录的插件。
   * 无论初步检索有没有结果，用户都可以触发；已在市场中的仓库会被后端过滤掉，
   * 只展示市场没有的，让用户看看、需要的直接安装。
   */
  const handleExtendedSearch = useCallback(async () => {
    const keywordStr = String(state.searchKeyword || '').trim().toLowerCase()
    if (!keywordStr || isExtendedSearching) return

    setIsExtendedSearching(true)
    try {
      const response = await pluginMarketplaceService.extendedSearchPlugins(keywordStr)
      if (response.success && response.plugins) {
        setExtendedResults(response.plugins || [])
      } else {
        // 失败或无结果：仍进入拓展阶段，让用户看到空状态 + banner（避免重复点击）
        setExtendedResults([])
      }
      setSearchPhase('extended')
      setState(prev => ({ ...prev, currentPage: 1 }))
    } catch (error) {
      console.error('[PluginLibraryTab] 拓展检索失败:', error)
      setExtendedResults([])
      setSearchPhase('extended')
      setState(prev => ({ ...prev, currentPage: 1 }))
    } finally {
      setIsExtendedSearching(false)
    }
  }, [state.searchKeyword, isExtendedSearching])

  /** 从拓展检索阶段返回初步检索结果 */
  const handleBackToInitial = useCallback(() => {
    setSearchPhase('initial')
    setState(prev => ({ ...prev, currentPage: 1 }))
  }, [])

  const handleSearchInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    // 输入变化时重置拓展阶段，让用户可以重新触发拓展检索；同时清空旧的拓展结果避免残留
    setSearchPhase('initial')
    setExtendedResults([])
    setState(prev => ({ ...prev, searchKeyword: e.target.value }))
  }

  const handleSearchKeyPress = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') handleSearch()
  }

  const handleGithubUrlChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setState(prev => ({ ...prev, githubUrl: e.target.value }))
  }

  const handleInstallFromGithub = () => {
    const urlStr = String(state.githubUrl || '').trim()

    if (!urlStr) {
      setState(prev => ({ ...prev, error: t('plugin.marketplace.enterGithubUrl') }))
      return
    }

    if (!urlStr.startsWith('https://') || !urlStr.includes('github.com/')) {
      setState(prev => ({ ...prev, error: t('plugin.marketplace.invalidGithubUrl') }))
      return
    }

    const urlParts = urlStr.split('/')
    const pluginName = urlParts[urlParts.length - 1] || 'Unknown'
    
    const tempPlugin: Plugin = {
      name: pluginName,
      description: t('plugin.marketplace.installFromGithub'),
      repository: urlStr,
      version_tag: 'latest',
      updated_at: new Date().toISOString(),
      node_count: 0,
      is_installed: false,
      install_status: 'not_installed',
      author: '',
      stars: 0,
      downloads: 0,
      tags: []
    }

    onInstallStart(tempPlugin)
    setState(prev => ({ ...prev, githubUrl: '', error: null }))
  }

  // 拓展检索阶段：展示市场未收录的插件；否则展示初步检索结果
  const activeList = searchPhase === 'extended' ? extendedResults : state.filteredPlugins

  const sortedPlugins = useMemo(() => {
    const list = [...activeList]
    // 初步检索阶段 + 有关键词：按相关性评分排序（name > repository > author > tags > description），
    // 让真正的 name/repository 匹配插件排在前面，而不是被 description 子串误命中淹没。
    const keyword = String(state.searchKeyword || '').trim()
    if (searchPhase === 'initial' && keyword) {
      list.sort((a, b) => getRelevanceScore(b, keyword) - getRelevanceScore(a, keyword))
      return list
    }
    switch (sortMode) {
      case 'stars':
        return list.sort((a, b) => b.stars - a.stars)
      case 'updated':
        return list.sort((a, b) =>
          new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
        )
      default:
        // 拓展检索结果默认按 stars 倒序，让用户先看到最热门的未收录插件
        if (searchPhase === 'extended') {
          return list.sort((a, b) => b.stars - a.stars)
        }
        return list
    }
  }, [activeList, sortMode, searchPhase, state.searchKeyword])

  const totalPages = Math.ceil(sortedPlugins.length / state.pageSize)

  const currentPagePlugins = useMemo(() => {
    const startIndex = (state.currentPage - 1) * state.pageSize
    return sortedPlugins.slice(startIndex, startIndex + state.pageSize)
  }, [sortedPlugins, state.currentPage, state.pageSize])

  const handlePreviousPage = useCallback(() => {
    setState(prev => ({ ...prev, currentPage: Math.max(1, prev.currentPage - 1) }))
    scrollContainerRef.current?.scrollTo({ top: 0, behavior: 'smooth' })
  }, [])

  const handleNextPage = useCallback(() => {
    setState(prev => ({ ...prev, currentPage: Math.min(totalPages, prev.currentPage + 1) }))
    scrollContainerRef.current?.scrollTo({ top: 0, behavior: 'smooth' })
  }, [totalPages])

  const handleGoToPage = useCallback((page: number) => {
    setState(prev => ({ ...prev, currentPage: Math.max(1, Math.min(totalPages, page)) }))
    scrollContainerRef.current?.scrollTo({ top: 0, behavior: 'smooth' })
  }, [totalPages])

  const visiblePlugins = currentPagePlugins

  const handlePluginInstall = (plugin: Plugin) => {
    onInstallStart(plugin)
  }

  const handleShowMore = useCallback((plugin: Plugin) => {
    setState(prev => ({ ...prev, selectedPlugin: plugin }))
  }, [])

  const handleCloseDialog = useCallback(() => {
    setState(prev => ({ ...prev, selectedPlugin: null }))
  }, [])

  const formatUpdateTime = (isoString: string): string => {
    try {
      if (!isoString || isoString === 'null' || isoString === 'undefined') return t('common.unknown')
      const date = new Date(String(isoString))
      if (isNaN(date.getTime())) return t('common.unknown')
      return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
    } catch { return t('common.unknown') }
  }

  /** 把缓存时间戳转成"3 小时前"这类相对时间 */
  const formatCacheAge = (timestamp: number): string => {
    if (!timestamp) return ''
    const seconds = Math.max(0, Math.floor(Date.now() / 1000 - timestamp))
    if (seconds < 60) return t('plugin.marketplace.cacheJustNow')

    const minutes = Math.floor(seconds / 60)
    if (minutes < 60) return t('plugin.marketplace.cacheMinutesAgo', { count: minutes })

    const hours = Math.floor(minutes / 60)
    if (hours < 24) return t('plugin.marketplace.cacheHoursAgo', { count: hours })

    return t('plugin.marketplace.cacheDaysAgo', { count: Math.floor(hours / 24) })
  }

  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden">
      <div className="mb-4 shrink-0 space-y-4">
        <div className="rounded-xl border border-border bg-surface p-3">
          <div className="flex gap-3">
            <div className="flex min-w-0 gap-2" style={{ flexBasis: '33.333%' }}>
              <div className="flex min-w-0 flex-1 items-center gap-2 rounded-lg border border-border bg-muted px-3 py-2">
                <Search className="size-4 shrink-0 text-content-muted" />
                <Input
                  type="text"
                  placeholder={t("common.placeholder.searchNameDesc")}
                  value={state.searchKeyword}
                  onChange={handleSearchInputChange}
                  onKeyPress={handleSearchKeyPress}
                  className="min-w-0 flex-1 border-none bg-transparent text-sm text-content-primary outline-none placeholder:text-content-muted"
                />
                <Button
                  onClick={handleSearch}
                  disabled={state.isLoading}
                  variant="outline"
                  size="sm"
                  className="shrink-0"
                >
                  {t('common.search')}
                </Button>
              </div>
            </div>

            <div className="flex min-w-0 flex-1 gap-2">
              <div className="flex min-w-0 flex-1 items-center gap-2 rounded-lg border border-border bg-muted px-3 py-2">
                <ExternalLink className="size-4 shrink-0 text-content-muted" />
                <Input
                  type="text"
                  placeholder={t("common.placeholder.githubUrl")}
                  value={state.githubUrl}
                  onChange={handleGithubUrlChange}
                  className="min-w-0 flex-1 border-none bg-transparent text-sm text-content-primary outline-none placeholder:text-content-muted"
                />
                <Button
                  onClick={handleInstallFromGithub}
                  disabled={!state.githubUrl.trim() || installingPluginName !== null}
                  size="sm"
                  className="flex shrink-0 items-center gap-1 border border-black/20 dark:border-white/10"
                >
                  <Download className="size-3" />
                  {t('common.install')}
                </Button>
              </div>
            </div>
          </div>
        </div>

        {state.searchKeyword.trim() && searchPhase === 'initial' && (
          <div className="flex items-center justify-between gap-3 rounded-xl border border-border bg-surface p-3">
            <div className="flex min-w-0 flex-1 items-center gap-2">
              <Search className="size-4 shrink-0 text-primary" />
              <span className="text-sm font-medium text-content-primary">{t("plugin.searchKeyword")}:</span>
              <span className="truncate text-sm font-semibold text-primary">"{state.searchKeyword.trim()}"</span>
              <span className="shrink-0 text-sm text-content-secondary">{t('plugin.foundResults', { count: state.filteredPlugins.length })}</span>
            </div>
            <div className="flex shrink-0 items-center gap-2">
              <Button
                onClick={handleExtendedSearch}
                disabled={isExtendedSearching}
                variant="outline"
                size="sm"
                className="gap-1.5"
              >
                {isExtendedSearching ? (
                  <>
                    <Loader2 className="size-3.5 animate-spin" />
                    {t('plugin.marketplace.extendedSearching')}
                  </>
                ) : (
                  <>
                    <Sparkles className="size-3.5" />
                    {t('plugin.marketplace.extendedSearch')}
                  </>
                )}
              </Button>
              <Button
                onClick={() => {
                  setSearchPhase('initial')
                  setExtendedResults([])
                  setState(prev => ({ ...prev, searchKeyword: '', filteredPlugins: prev.plugins, currentPage: 1 }))
                }}
                variant="ghost"
                size="sm"
                className="text-content-secondary hover:text-primary"
              >
                {t('plugin.cancelSearch')}
              </Button>
            </div>
          </div>
        )}

        {state.searchKeyword.trim() && searchPhase === 'extended' && (
          <div className="flex items-center justify-between gap-3 rounded-xl border border-primary/30 bg-primary/5 p-3">
            <div className="flex min-w-0 flex-1 items-center gap-2">
              <Sparkles className="size-4 shrink-0 text-primary" />
              <span className="text-sm font-medium text-content-primary">{t('plugin.marketplace.extendedBannerTitle')}</span>
              <span className="shrink-0 text-sm text-content-secondary">{t('plugin.foundResults', { count: extendedResults.length })}</span>
            </div>
            <Button
              onClick={handleBackToInitial}
              variant="ghost"
              size="sm"
              className="shrink-0 gap-1.5 text-content-secondary hover:text-primary"
            >
              <ArrowLeft className="size-3.5" />
              {t('plugin.marketplace.backToInitialSearch')}
            </Button>
          </div>
        )}

        {state.error && (
          <div className="flex items-center gap-2 rounded-lg border border-danger/20 bg-danger/10 p-3 text-danger">
            <AlertCircle className="size-4" />
            <span className="text-sm">{state.error}</span>
          </div>
        )}

        {cacheState.cachedAt > 0 && state.plugins.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-muted/60 px-3 py-2 text-xs text-content-secondary">
            <Clock className="size-3.5 shrink-0" />
            <span>
              {cacheState.stale
                ? t('plugin.marketplace.cacheStale', { time: formatCacheAge(cacheState.cachedAt) })
                : t('plugin.marketplace.cacheFresh', { time: formatCacheAge(cacheState.cachedAt) })}
            </span>
            {cacheState.refreshing && (
              <span className="flex items-center gap-1.5 text-primary">
                <Loader2 className="size-3 animate-spin" />
                {t('plugin.marketplace.refreshingInBackground')}
              </span>
            )}
            {cacheState.warning && (
              <span className="text-warning">{cacheState.warning}</span>
            )}
          </div>
        )}
      </div>

      {state.isLoading && state.plugins.length === 0 && (
        <div className="flex flex-col items-center justify-center rounded-xl border border-border bg-surface py-16">
          <Loader2 className="size-10 animate-spin text-primary" />
          <span className="mt-4 font-medium text-content-secondary">{t("plugin.loadingPluginList")}</span>
        </div>
      )}

      {!state.isLoading && searchPhase === 'initial' && state.filteredPlugins.length === 0 && state.plugins.length > 0 && (
        <div className="flex flex-col items-center justify-center rounded-xl border border-border bg-surface py-16">
          <div className="mb-4 flex size-16 items-center justify-center rounded-full bg-primary/10">
            <AlertCircle className="size-8 text-primary" />
          </div>
          <p className="text-base font-semibold text-content-primary">{t("plugin.noMatchingPlugins")}</p>
          {state.searchKeyword.trim() ? (
            <p className="mt-2 text-sm text-content-secondary">{t('plugin.marketplace.extendedSearchHint')}</p>
          ) : (
            <p className="mt-2 text-sm text-content-secondary">{t("plugin.tryOtherKeywords")}</p>
          )}
        </div>
      )}

      {!state.isLoading && searchPhase === 'extended' && extendedResults.length === 0 && (
        <div className="flex flex-col items-center justify-center rounded-xl border border-border bg-surface py-16">
          <div className="mb-4 flex size-16 items-center justify-center rounded-full bg-primary/10">
            <Sparkles className="size-8 text-primary" />
          </div>
          <p className="text-base font-semibold text-content-primary">{t('plugin.marketplace.extendedEmptyTitle')}</p>
          <p className="mt-2 text-sm text-content-secondary">{t('plugin.marketplace.extendedEmptyDesc')}</p>
        </div>
      )}

      {!state.isLoading && state.plugins.length === 0 && searchPhase === 'initial' && (
        <div className="flex flex-col items-center justify-center rounded-xl border border-border bg-surface py-16">
          <div className="mb-4 flex size-16 items-center justify-center rounded-full bg-muted">
            <AlertCircle className="size-8 text-content-muted" />
          </div>
          <p className="text-base font-semibold text-content-primary">{t("plugin.noPluginData")}</p>
          <p className="mt-2 text-sm text-content-secondary">{t("plugin.retryOrCheckNetwork")}</p>
        </div>
      )}

      <div ref={scrollContainerRef} className="relative min-h-0 flex-1 overflow-hidden">
        {visiblePlugins.length > 0 && containerSize.width > 0 && containerSize.height > 0 ? (
          <VirtualPluginGrid
            plugins={visiblePlugins}
            autoInstallDeps={autoInstallDeps}
            onInstall={handlePluginInstall}
            installingPluginName={installingPluginName}
            width={containerSize.width}
            height={containerSize.height}
            onShowMore={handleShowMore}
          />
        ) : visiblePlugins.length > 0 ? (
          <div className="flex h-full items-center justify-center">
            <Loader2 className="size-8 animate-spin text-primary" />
          </div>
        ) : null}
      </div>

      {sortedPlugins.length > 0 && totalPages > 1 && (
        <div className="mt-4 flex shrink-0 items-center justify-between gap-4 rounded-xl border border-border bg-surface p-3">
          <div className="text-sm text-content-secondary">
            {t('plugin.marketplace.totalCount', { count: sortedPlugins.length })}，
            {t('plugin.marketplace.pageInfo', { current: state.currentPage, total: totalPages })}
          </div>

          <div className="flex items-center gap-1.5">
            <Button onClick={handlePreviousPage} disabled={state.currentPage === 1} variant="outline" size="icon" className="size-8 disabled:opacity-30">
              <ChevronLeft className="size-4" />
            </Button>

            {state.currentPage > 3 && (
              <>
                <Button onClick={() => handleGoToPage(1)} variant="outline" size="sm" className="size-8">1</Button>
                {state.currentPage > 4 && <span className="px-1 text-content-muted">...</span>}
              </>
            )}

            {Array.from({ length: totalPages }, (_, i) => i + 1)
              .filter(page => page >= state.currentPage - 2 && page <= state.currentPage + 2)
              .map(page => (
                <Button
                  key={page}
                  onClick={() => handleGoToPage(page)}
                  variant={state.currentPage === page ? "default" : "outline"}
                  size="sm"
                  className="size-8"
                >
                  {page}
                </Button>
              ))}

            {state.currentPage < totalPages - 2 && (
              <>
                {state.currentPage < totalPages - 3 && <span className="px-1 text-content-muted">...</span>}
                <Button onClick={() => handleGoToPage(totalPages)} variant="outline" size="sm" className="size-8">{totalPages}</Button>
              </>
            )}

            <Button onClick={handleNextPage} disabled={state.currentPage === totalPages} variant="outline" size="icon" className="size-8 disabled:opacity-30">
              <ChevronRight className="size-4" />
            </Button>
          </div>
        </div>
      )}

      {state.selectedPlugin && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center p-4 sm:p-6" onClick={handleCloseDialog}>
          <div className="fixed inset-0 bg-black/50 backdrop-blur-sm" onClick={handleCloseDialog} />

          <div className="relative z-[60] w-full max-w-2xl rounded-2xl border border-border bg-surface shadow-2xl overflow-hidden" onClick={e => e.stopPropagation()}>
            {/* Header */}
            <div className="relative border-b border-border px-6 py-5 sm:px-8 sm:py-6">
              <button
                onClick={handleCloseDialog}
                className="absolute right-4 top-4 flex size-9 items-center justify-center rounded-full text-content-muted transition-colors hover:bg-muted hover:text-content-primary"
                aria-label={t('common.close')}
              >
                <X className="size-4" />
              </button>
              <div className="flex flex-col gap-3 pr-10">
                <h2 className="text-xl font-bold leading-tight text-content-primary sm:text-2xl">{state.selectedPlugin.name}</h2>
                <div className="flex flex-wrap items-center gap-2">
                  {state.selectedPlugin.install_status === 'disabled' ? (
                    <span className="status-badge border border-warning/30 bg-warning/10 text-warning">
                      <Ban className="size-3" /> {t('plugin.marketplace.disabled')}
                    </span>
                  ) : state.selectedPlugin.is_installed ? (
                    <span className="status-badge badge-installed">
                      <Check className="size-3" /> {t('plugin.marketplace.installed')}
                    </span>
                  ) : null}
                  {state.selectedPlugin.repository && (
                    <a
                      href={state.selectedPlugin.repository}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="status-badge cursor-pointer border border-border bg-muted text-content-secondary hover:bg-surface-hover hover:text-content-primary transition-colors"
                    >
                      <ExternalLink className="size-3" /> {t('plugin.marketplace.visitGithub')}
                    </a>
                  )}
                  {state.selectedPlugin.category && (
                    <span className="status-badge border border-primary/30 bg-primary/10 text-primary">
                      {state.selectedPlugin.category}
                    </span>
                  )}
                  {state.selectedPlugin.source === 'community' && (
                    <span className="status-badge border border-success/30 bg-success/10 text-success">
                      {t('plugin.marketplace.communitySource')}
                    </span>
                  )}
                  {state.selectedPlugin.source === 'extended' && (
                    <span className="status-badge border border-primary/30 bg-primary/10 text-primary">
                      {t('plugin.marketplace.extendedSource')}
                    </span>
                  )}
                </div>
              </div>
            </div>

            {/* Description */}
            <div className="max-h-[40vh] overflow-y-auto px-6 py-5 sm:px-8 sm:py-6">
              <div className="mb-4 flex items-center gap-3 text-xs font-semibold uppercase tracking-wider text-content-muted">
                {t('plugin.fullPluginIntro')}
                <span className="h-px flex-1 bg-border" />
              </div>
              <p className="whitespace-pre-wrap text-sm leading-7 text-content-secondary sm:text-[15px] sm:leading-8">{state.selectedPlugin.description || t('plugin.noDescription')}</p>
            </div>

            {/* Stats grid */}
            <div className="border-t border-border bg-muted/40 px-6 py-5 sm:px-8">
              <div className="grid grid-cols-2 gap-x-4 gap-y-4 sm:grid-cols-3 lg:grid-cols-4">
                <div className="flex flex-col gap-1.5">
                  <span className="text-[11px] font-medium uppercase tracking-wider text-content-muted">{t('plugin.author')}</span>
                  <span className="truncate text-sm font-semibold text-content-primary" title={state.selectedPlugin.author || t('common.unknown')}>{state.selectedPlugin.author || t('common.unknown')}</span>
                </div>
                <div className="flex flex-col gap-1.5">
                  <span className="text-[11px] font-medium uppercase tracking-wider text-content-muted">{t('plugin.updateTime')}</span>
                  <span className="font-mono text-sm font-semibold text-content-primary">{formatUpdateTime(state.selectedPlugin.updated_at)}</span>
                </div>
                <div className="flex flex-col gap-1.5">
                  <span className="text-[11px] font-medium uppercase tracking-wider text-content-muted">{t('plugin.nodes')}</span>
                  <span className="font-mono text-sm font-semibold text-content-primary">{state.selectedPlugin.node_count || 0}</span>
                </div>
                {state.selectedPlugin.stars > 0 && (
                  <div className="flex flex-col gap-1.5">
                    <span className="text-[11px] font-medium uppercase tracking-wider text-content-muted">{t('plugin.stars')}</span>
                    <span className="font-mono text-sm font-semibold text-warning">⭐ {state.selectedPlugin.stars}</span>
                  </div>
                )}
                {state.selectedPlugin.license && (
                  <div className="flex flex-col gap-1.5">
                    <span className="text-[11px] font-medium uppercase tracking-wider text-content-muted">{t('plugin.marketplace.license')}</span>
                    <span className="truncate font-mono text-sm font-semibold text-content-primary" title={state.selectedPlugin.license}>{state.selectedPlugin.license}</span>
                  </div>
                )}
                {state.selectedPlugin.supported_version && (
                  <div className="flex flex-col gap-1.5">
                    <span className="text-[11px] font-medium uppercase tracking-wider text-content-muted">{t('plugin.marketplace.supportedVersion')}</span>
                    <span className="font-mono text-sm font-semibold text-content-primary">{state.selectedPlugin.supported_version}</span>
                  </div>
                )}
              </div>
            </div>

            {/* Footer with install button */}
            <div className="flex items-center justify-end gap-3 border-t border-border px-6 py-4 sm:px-8">
              {state.selectedPlugin.install_status === 'disabled' ? (
                <Button disabled variant="outline" size="sm" className="cursor-default text-xs opacity-70">
                  <span className="flex items-center gap-1.5">
                    <Ban className="size-3.5 text-warning" />
                    <span>{t('plugin.marketplace.disabled')}</span>
                  </span>
                </Button>
              ) : state.selectedPlugin.is_installed ? (
                <Button disabled variant="outline" size="sm" className="cursor-default text-xs opacity-70">
                  <span className="flex items-center gap-1.5">
                    <Check className="size-3.5 text-success" />
                    <span>{t('plugin.installed')}</span>
                  </span>
                </Button>
              ) : (
                <Button
                  onClick={() => { handlePluginInstall(state.selectedPlugin!); handleCloseDialog() }}
                  variant="default"
                  size="sm"
                  className="text-xs"
                >
                  <span className="flex items-center gap-1.5">
                    <Download className="size-3.5" />
                    <span>{t('plugin.installPlugin')}</span>
                  </span>
                </Button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
})

PluginLibraryTab.displayName = 'PluginLibraryTab'

export default PluginLibraryTab
