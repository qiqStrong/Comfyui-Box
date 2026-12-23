/**
 * 翻译设置组件
 * 
 * 提供翻译方式选择、百度翻译配置与用量查询功能
 */

import { useState, useEffect, useCallback } from 'react'
import { useTranslation } from 'react-i18next'
import {
  Languages,
  Bot,
  Info,
  Trash2,
  ExternalLink,
  Eye,
  EyeOff,
  RefreshCw,
  PlugZap,
  Gauge,
} from 'lucide-react'
import { Input } from '@/components/ui/Input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui'
import { Button } from '@/components/ui/Button'
import { useAPIConfigStore } from '@/stores/useAPIConfigStore'
import { toast } from '@/utils/toast'

type TranslationProvider = 'google' | 'baidu' | 'llm'

interface BaiduUsage {
  success: boolean
  month?: string
  usedChars?: number
  requests?: number
  plan?: string
  planLabel?: string
  quotaChars?: number
  remainingChars?: number
  configured?: boolean
  authMode?: string
  consoleUrl?: string
  apiKeyUrl?: string
  note?: string
  error?: string
}

interface BaiduSettingsUpdates {
  translationBaiduAppId?: string
  translationBaiduApiKey?: string
  translationBaiduSecretKey?: string
  translationBaiduPlan?: string
}

interface TranslationSettingsProps {
  provider: TranslationProvider
  llmConfigId: string
  baiduAppId?: string
  baiduApiKey?: string
  baiduSecretKey?: string
  baiduPlan?: string
  onProviderChange: (provider: TranslationProvider) => void
  onLlmConfigChange: (configId: string) => void
  onBaiduChange?: (updates: BaiduSettingsUpdates) => void
}

const BAIDU_PLAN_QUOTAS: Record<string, number> = {
  unverified: 50_000,
  personal: 1_000_000,
  enterprise: 2_000_000,
}

const BAIDU_API_KEY_URL = 'https://fanyi-api.baidu.com/manage/apiKey'
const BAIDU_CONSOLE_URL = 'https://fanyi-api.baidu.com/manage/overview'

function openExternal(url: string) {
  window.open(url, '_blank')
}

export function TranslationSettings({
  provider,
  llmConfigId,
  baiduAppId = '',
  baiduApiKey = '',
  baiduSecretKey = '',
  baiduPlan = 'unverified',
  onProviderChange,
  onLlmConfigChange,
  onBaiduChange,
}: TranslationSettingsProps) {
  const { t } = useTranslation()
  const { configs, loadConfigs } = useAPIConfigStore()
  const [isClearingCache, setIsClearingCache] = useState(false)
  const [baiduUsage, setBaiduUsage] = useState<BaiduUsage | null>(null)
  const [isLoadingUsage, setIsLoadingUsage] = useState(false)
  const [isTestingBaidu, setIsTestingBaidu] = useState(false)
  const [showApiKey, setShowApiKey] = useState(false)
  const [showSecretKey, setShowSecretKey] = useState(false)

  useEffect(() => {
    loadConfigs()
  }, [loadConfigs])

  const loadBaiduUsage = useCallback(async () => {
    if (!window.pywebview?.api?.get_baidu_usage) return
    setIsLoadingUsage(true)
    try {
      const result = await window.pywebview.api.get_baidu_usage()
      if (result.success) {
        setBaiduUsage(result)
      } else {
        setBaiduUsage({ success: false, error: result.error })
      }
    } catch (error) {
      console.error('获取百度翻译用量失败:', error)
      setBaiduUsage({ success: false, error: String(error) })
    } finally {
      setIsLoadingUsage(false)
    }
  }, [])

  useEffect(() => {
    if (provider === 'baidu') {
      loadBaiduUsage()
    }
  }, [provider, loadBaiduUsage])

  const handleClearCache = async () => {
    if (!window.pywebview?.api) {
      toast.error(t('common.apiUnavailable'))
      return
    }

    setIsClearingCache(true)
    try {
      const result = await window.pywebview.api.clear_translation_cache()
      if (result.success) {
        toast.success(result.message || t('settings.translation.cacheCleared'))
      } else {
        toast.error(result.message || t('settings.translation.cacheClearFailed'))
      }
    } catch (error) {
      console.error('清除翻译缓存失败:', error)
      toast.error(t('settings.translation.cacheClearFailed'))
    } finally {
      setIsClearingCache(false)
    }
  }

  const handleTestBaidu = async () => {
    if (!window.pywebview?.api) {
      toast.error(t('common.apiUnavailable'))
      return
    }
    setIsTestingBaidu(true)
    try {
      const result = await window.pywebview.api.translate_text('Hello, world!', 'baidu', '', 'zh-CN')
      if (result.success) {
        toast.success(`${t('settings.translation.baiduTestSuccess')}: ${result.translated_text}`)
        loadBaiduUsage()
      } else {
        toast.error(result.error_message || t('settings.translation.baiduTestFailed'))
      }
    } catch (error) {
      console.error('百度翻译测试失败:', error)
      toast.error(t('settings.translation.baiduTestFailed'))
    } finally {
      setIsTestingBaidu(false)
    }
  }

  const availableConfigs = configs.filter(c => c.status === 'available' || c.status === 'untested')

  const usedChars = baiduUsage?.usedChars ?? 0
  const quotaChars = BAIDU_PLAN_QUOTAS[baiduPlan] ?? baiduUsage?.quotaChars ?? BAIDU_PLAN_QUOTAS.unverified
  const remainingChars = Math.max(quotaChars - usedChars, 0)
  const usedPercent = quotaChars > 0 ? Math.min((usedChars / quotaChars) * 100, 100) : 0

  return (
    <div className="space-y-6">
      <div className="space-y-4">
        <label className="flex items-center gap-2 text-sm font-medium">
          <Languages className="size-4" />
          {t('settings.translation.provider')}
        </label>
        
        <div className="space-y-3">
          <div 
            className={`flex cursor-pointer items-start gap-3 rounded-lg border p-4 transition-colors ${
              provider === 'google' 
                ? 'border-primary bg-primary/5' 
                : 'border-border hover:border-primary/50'
            }`}
            onClick={() => onProviderChange('google')}
          >
            <div className="flex h-5 items-center">
              <div 
                className={`size-4 rounded-full border-2 ${
                  provider === 'google' 
                    ? 'border-primary bg-primary' 
                    : 'border-muted-foreground'
                }`}
              >
                {provider === 'google' && (
                  <div className="flex size-full items-center justify-center">
                    <div className="size-1.5 rounded-full bg-primary-foreground" />
                  </div>
                )}
              </div>
            </div>
            <div className="flex-1">
              <div className="font-medium">{t('settings.translation.googleTranslate')}</div>
              <div className="text-sm text-muted-foreground">
                {t('settings.translation.googleTranslateDesc')}
              </div>
            </div>
          </div>

          <div 
            className={`flex cursor-pointer items-start gap-3 rounded-lg border p-4 transition-colors ${
              provider === 'baidu' 
                ? 'border-primary bg-primary/5' 
                : 'border-border hover:border-primary/50'
            }`}
            onClick={() => onProviderChange('baidu')}
          >
            <div className="flex h-5 items-center">
              <div 
                className={`size-4 rounded-full border-2 ${
                  provider === 'baidu' 
                    ? 'border-primary bg-primary' 
                    : 'border-muted-foreground'
                }`}
              >
                {provider === 'baidu' && (
                  <div className="flex size-full items-center justify-center">
                    <div className="size-1.5 rounded-full bg-primary-foreground" />
                  </div>
                )}
              </div>
            </div>
            <div className="flex-1">
              <div className="font-medium">{t('settings.translation.baiduTranslate')}</div>
              <div className="text-sm text-muted-foreground">
                {t('settings.translation.baiduTranslateDesc')}
              </div>
            </div>
          </div>

          <div 
            className={`flex cursor-pointer items-start gap-3 rounded-lg border p-4 transition-colors ${
              provider === 'llm' 
                ? 'border-primary bg-primary/5' 
                : 'border-border hover:border-primary/50'
            }`}
            onClick={() => onProviderChange('llm')}
          >
            <div className="flex h-5 items-center">
              <div 
                className={`size-4 rounded-full border-2 ${
                  provider === 'llm' 
                    ? 'border-primary bg-primary' 
                    : 'border-muted-foreground'
                }`}
              >
                {provider === 'llm' && (
                  <div className="flex size-full items-center justify-center">
                    <div className="size-1.5 rounded-full bg-primary-foreground" />
                  </div>
                )}
              </div>
            </div>
            <div className="flex-1">
              <div className="flex items-center gap-2">
                <Bot className="size-4" />
                <span className="font-medium">{t('settings.translation.llmTranslate')}</span>
              </div>
              <div className="text-sm text-muted-foreground">
                {t('settings.translation.llmTranslateDesc')}
              </div>
            </div>
          </div>
        </div>
      </div>

      {provider === 'baidu' && (
        <div className="space-y-4 rounded-lg border border-border p-4">
          <div className="flex items-center justify-between gap-2">
            <div className="text-sm font-medium">{t('settings.translation.baiduConfig')}</div>
            <Button
              type="button"
              variant="link"
              className="h-auto items-center gap-1 p-0 text-xs"
              onClick={() => openExternal(BAIDU_API_KEY_URL)}
            >
              <ExternalLink className="size-3" />
              {t('settings.translation.baiduConsoleApiKey')}
            </Button>
          </div>

          <div className="space-y-2">
            <label className="text-sm font-medium">{t('settings.translation.baiduAppId')}</label>
            <Input
              value={baiduAppId}
              onChange={(e) => onBaiduChange?.({ translationBaiduAppId: e.target.value.trim() })}
              placeholder={t('settings.translation.baiduAppIdPlaceholder')}
              autoComplete="off"
            />
          </div>

          <div className="space-y-2">
            <label className="text-sm font-medium">{t('settings.translation.baiduApiKey')}</label>
            <div className="relative">
              <Input
                type={showApiKey ? 'text' : 'password'}
                value={baiduApiKey}
                onChange={(e) => onBaiduChange?.({ translationBaiduApiKey: e.target.value.trim() })}
                onFocus={(e) => {
                  if (e.target.value.includes('*')) e.target.select()
                }}
                placeholder={t('settings.translation.baiduApiKeyPlaceholder')}
                className="pr-10"
                autoComplete="off"
              />
              <Button
                type="button"
                onClick={() => setShowApiKey(!showApiKey)}
                variant="ghost"
                size="icon"
                className="absolute right-2 top-1/2 -translate-y-1/2"
              >
                {showApiKey ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
              </Button>
            </div>
          </div>

          <div className="space-y-2">
            <label className="text-sm font-medium">{t('settings.translation.baiduSecretKey')}</label>
            <div className="relative">
              <Input
                type={showSecretKey ? 'text' : 'password'}
                value={baiduSecretKey}
                onChange={(e) => onBaiduChange?.({ translationBaiduSecretKey: e.target.value.trim() })}
                onFocus={(e) => {
                  if (e.target.value.includes('*')) e.target.select()
                }}
                placeholder={t('settings.translation.baiduSecretKeyPlaceholder')}
                className="pr-10"
                autoComplete="off"
              />
              <Button
                type="button"
                onClick={() => setShowSecretKey(!showSecretKey)}
                variant="ghost"
                size="icon"
                className="absolute right-2 top-1/2 -translate-y-1/2"
              >
                {showSecretKey ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
              </Button>
            </div>
          </div>

          <div className="space-y-2">
            <label className="text-sm font-medium">{t('settings.translation.baiduPlan')}</label>
            <Select
              value={baiduPlan}
              onValueChange={(value) => onBaiduChange?.({ translationBaiduPlan: value })}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="unverified">{t('settings.translation.baiduPlanUnverified')}</SelectItem>
                <SelectItem value="personal">{t('settings.translation.baiduPlanPersonal')}</SelectItem>
                <SelectItem value="enterprise">{t('settings.translation.baiduPlanEnterprise')}</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <p className="text-xs text-muted-foreground">
            {t('settings.translation.baiduCredentialHint')}
          </p>

          <div className="flex flex-wrap items-center gap-3">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleTestBaidu}
              disabled={isTestingBaidu}
            >
              <PlugZap className="mr-2 size-4" />
              {isTestingBaidu ? t('settings.translation.baiduTesting') : t('settings.translation.baiduTestConnection')}
            </Button>
            <span className="text-xs text-muted-foreground">
              {t('settings.translation.baiduTestHint')}
            </span>
          </div>

          <div className="space-y-3 rounded-lg border border-border bg-muted/30 p-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-medium">
                <Gauge className="size-4" />
                {t('settings.translation.baiduUsageTitle')}
              </div>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={loadBaiduUsage}
                disabled={isLoadingUsage}
              >
                <RefreshCw className={`mr-1.5 size-3.5 ${isLoadingUsage ? 'animate-spin' : ''}`} />
                {t('settings.translation.baiduUsageRefresh')}
              </Button>
            </div>

            <div className="grid grid-cols-2 gap-3 text-sm">
              <div>
                <div className="text-xs text-muted-foreground">{t('settings.translation.baiduUsageUsed')}</div>
                <div className="font-medium tabular-nums">{usedChars.toLocaleString()}</div>
              </div>
              <div>
                <div className="text-xs text-muted-foreground">{t('settings.translation.baiduUsageRequests')}</div>
                <div className="font-medium tabular-nums">{(baiduUsage?.requests ?? 0).toLocaleString()}</div>
              </div>
              <div>
                <div className="text-xs text-muted-foreground">{t('settings.translation.baiduUsageQuota')}</div>
                <div className="font-medium tabular-nums">{quotaChars.toLocaleString()}</div>
              </div>
              <div>
                <div className="text-xs text-muted-foreground">{t('settings.translation.baiduUsageRemaining')}</div>
                <div className="font-medium tabular-nums">{remainingChars.toLocaleString()}</div>
              </div>
            </div>

            <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
              <div
                className={`h-full rounded-full transition-all ${usedPercent >= 80 ? 'bg-destructive' : 'bg-primary'}`}
                style={{ width: `${usedPercent}%` }}
              />
            </div>

            {baiduUsage?.month && (
              <div className="text-xs text-muted-foreground">
                {t('settings.translation.baiduUsageMonth')}: {baiduUsage.month}
              </div>
            )}

            <p className="text-xs text-muted-foreground">
              {baiduUsage?.note || t('settings.translation.baiduUsageLocalNote')}
            </p>

            <Button
              type="button"
              variant="link"
              className="h-auto items-center gap-1 p-0 text-xs"
              onClick={() => openExternal(baiduUsage?.consoleUrl || BAIDU_CONSOLE_URL)}
            >
              <ExternalLink className="size-3" />
              {t('settings.translation.baiduConsoleUsage')}
            </Button>
          </div>
        </div>
      )}

      {provider === 'llm' && (
        <div className="space-y-2">
          <label className="flex items-center gap-2 text-sm font-medium">
            <Bot className="size-4" />
            {t('settings.translation.selectModel')}
          </label>
          
          {availableConfigs.length === 0 ? (
            <div className="rounded-lg border border-warning/30 bg-warning/10 p-4">
              <div className="text-sm text-warning">
                {t('settings.translation.noModelConfig')}
              </div>
            </div>
          ) : (
            <Select
              value={llmConfigId}
              onValueChange={onLlmConfigChange}
            >
              <SelectTrigger>
                <SelectValue placeholder={t('settings.translation.selectModelPlaceholder')} />
              </SelectTrigger>
              <SelectContent>
                {availableConfigs.map((config) => (
                  <SelectItem key={config.id} value={config.id}>
                    <div className="flex items-center gap-2">
                      <span>{config.alias}</span>
                      <span className="text-xs text-muted-foreground">
                        ({config.provider} / {config.model})
                      </span>
                      {config.isDefault && (
                        <span className="rounded bg-primary/10 px-1.5 py-0.5 text-xs text-primary">
                          {t('common.default')}
                        </span>
                      )}
                    </div>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
          
          <p className="text-xs text-muted-foreground">
            {t('settings.translation.modelConfigHint')}
          </p>
        </div>
      )}

      <div className="flex gap-3 rounded-lg border border-primary/20 bg-primary/5 p-3">
        <Info className="mt-0.5 size-5 shrink-0 text-primary" />
        <div className="text-sm text-foreground">
          <div className="mb-1 font-medium">{t('settings.translation.usageHint')}</div>
          <div className="text-muted-foreground">
            {t('settings.translation.usageHintDesc')}
          </div>
        </div>
      </div>

      <div className="border-t border-border pt-4">
        <div className="flex items-center justify-between">
          <div className="space-y-0.5">
            <div className="text-sm font-medium">{t('settings.translation.cacheManagement')}</div>
            <div className="text-xs text-muted-foreground">
              {t('settings.translation.cacheManagementDesc')}
            </div>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={handleClearCache}
            disabled={isClearingCache}
          >
            <Trash2 className="mr-2 size-4" />
            {isClearingCache ? t('common.clearing') : t('common.clearCache')}
          </Button>
        </div>
      </div>
    </div>
  )
}
