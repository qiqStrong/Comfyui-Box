/**
 * 系统提示词选择器组件
 *
 * 在 AI 助手页面顶部显示，允许用户选择当前对话使用的系统提示词预设。
 * 未显式设置的对话（含新对话）自动使用全局“默认预设”。
 */

import React, { useEffect, useMemo, useCallback } from 'react'
import { useTranslation } from 'react-i18next'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../ui/Select'
import { useSystemPromptStore } from '../../stores/useSystemPromptStore'

interface PromptSelectorProps {
  topicId: string | null
}

/** Select 里代表“跟随全局默认预设”的占位值 */
const DEFAULT_OPTION_VALUE = '__default__'
/** Select 里代表“显式无系统提示词”的占位值 */
const NONE_OPTION_VALUE = 'none'

export const PromptSelector: React.FC<PromptSelectorProps> = React.memo(({
  topicId
}) => {
  const { t } = useTranslation()
  // 获取预设列表和状态管理方法
  const {
    presets,
    activePresets,
    defaultPresetId,
    loadPresets,
    setActivePreset,
    getActivePreset,
    isLoading
  } = useSystemPromptStore()

  // 加载预设列表（只在组件挂载时执行一次）
  useEffect(() => {
    loadPresets()
  }, [loadPresets])

  // 当对话 ID 变化时，加载对话的激活预设（内部会异步回填显式记录）
  useEffect(() => {
    if (!topicId) return
    getActivePreset(topicId)
  }, [topicId, getActivePreset])

  // 当前全局默认预设
  const defaultPreset = useMemo(() => {
    if (!defaultPresetId) return null
    return presets.find(p => p.id === defaultPresetId) ?? null
  }, [presets, defaultPresetId])

  // 当前 Select 显示的值
  const selectValue = useMemo(() => {
    if (!topicId) return DEFAULT_OPTION_VALUE
    if (!activePresets.has(topicId)) return DEFAULT_OPTION_VALUE
    const explicitId = activePresets.get(topicId) ?? null
    if (explicitId === null) return NONE_OPTION_VALUE
    // 显式选中的就是当前默认预设时，也显示为“默认”
    if (defaultPresetId && explicitId === defaultPresetId) return DEFAULT_OPTION_VALUE
    return explicitId
  }, [topicId, activePresets, defaultPresetId])

  // 处理预设选择
  const handlePresetChange = useCallback(async (value: string) => {
    if (!topicId) return

    if (value === DEFAULT_OPTION_VALUE) {
      // 跟随默认 = 记录为当前默认预设 ID（没有默认预设时退化为“无”）
      await setActivePreset(topicId, defaultPresetId ?? null)
      return
    }

    const presetId = value === NONE_OPTION_VALUE ? null : value
    await setActivePreset(topicId, presetId)
  }, [topicId, defaultPresetId, setActivePreset])

  // 使用 useMemo 缓存当前选中的预设
  const selectedPreset = useMemo(() => {
    if (selectValue === DEFAULT_OPTION_VALUE) return null
    if (selectValue === NONE_OPTION_VALUE) return null
    return presets.find(p => p.id === selectValue)
  }, [presets, selectValue])

  // 使用 useMemo 缓存排序后的预设列表（按创建时间倒序）
  const sortedPresets = useMemo(() => {
    return [...presets].sort((a, b) => {
      return new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
    })
  }, [presets])

  const isDisabled = isLoading || !topicId

  return (
    <Select
      value={selectValue}
      onValueChange={handlePresetChange}
      disabled={isDisabled}
    >
      <SelectTrigger className="w-[200px]">
        <SelectValue placeholder={t("common.placeholder.none")}>
          {selectValue === DEFAULT_OPTION_VALUE && defaultPreset ? (
            <span className="truncate">{`默认 · ${defaultPreset.name}`}</span>
          ) : selectedPreset ? (
            <span className="truncate">{selectedPreset.name}</span>
          ) : (
            '无'
          )}
        </SelectValue>
      </SelectTrigger>

      <SelectContent>
        {/* “默认”选项：跟随全局默认预设 */}
        {defaultPreset && (
          <SelectItem value={DEFAULT_OPTION_VALUE}>
            <div className="flex flex-col items-start">
              <span className="font-medium">{`默认（${defaultPreset.name}）`}</span>
              <span className="max-w-[200px] truncate text-xs text-muted-foreground">
                新对话自动使用；修改默认预设后跟随变化
              </span>
            </div>
          </SelectItem>
        )}

        {/* “无”选项 */}
        <SelectItem value={NONE_OPTION_VALUE}>
          <span className="text-muted-foreground">{t('common.placeholder.none')}</span>
        </SelectItem>

        {/* 预设列表 */}
        {sortedPresets.map((preset) => (
          <SelectItem key={preset.id} value={preset.id}>
            <div className="flex flex-col items-start">
              <span className="font-medium">
                {preset.name}
                {preset.id === defaultPresetId && (
                  <span className="ml-1.5 rounded bg-primary/10 px-1.5 py-0.5 text-[10px] text-primary">默认</span>
                )}
              </span>
              <span className="max-w-[200px] truncate text-xs text-muted-foreground">
                {preset.content.substring(0, 50)}...
              </span>
            </div>
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
})

PromptSelector.displayName = 'PromptSelector'
