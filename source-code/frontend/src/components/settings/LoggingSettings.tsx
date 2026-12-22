/**
 * 日志设置组件
 *
 * 提供日志级别选择、日志规则说明与日志中心入口
 */

import { useState, useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { FileText, Info, ArrowRight } from 'lucide-react'
import { Button, Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui'
import { LogLevel, configureLogger } from '@/utils/logger'
import { LogRulesList, type LogRuleValues } from '@/components/log-center/LogRulesList'

/**
 * 日志级别选项
 */
const LOG_LEVELS = [
  {
    value: 'DEBUG',
    labelKey: 'settings.logging.level.debug',
    descKey: 'settings.logging.level.debugDesc',
  },
  {
    value: 'INFO',
    labelKey: 'settings.logging.level.info',
    descKey: 'settings.logging.level.infoDesc',
  },
  {
    value: 'DEV',
    labelKey: 'settings.logging.level.dev',
    descKey: 'settings.logging.level.devDesc',
  },
  {
    value: 'WARNING',
    labelKey: 'settings.logging.level.warning',
    descKey: 'settings.logging.level.warningDesc',
  },
  {
    value: 'ERROR',
    labelKey: 'settings.logging.level.error',
    descKey: 'settings.logging.level.errorDesc',
  },
]

interface LoggingSettingsProps {
  /** 当前日志级别 */
  currentLevel: string
  /** 日志级别变更回调 */
  onLevelChange: (level: string) => void
  /** 当前日志规则取值（用于展示轮转/保留/备份规则） */
  ruleValues?: Partial<LogRuleValues>
}

export function LoggingSettings({
  currentLevel,
  onLevelChange,
  ruleValues,
}: LoggingSettingsProps) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [selectedLevel, setSelectedLevel] = useState(currentLevel)
  const [selectedLevelInfo, setSelectedLevelInfo] = useState(
    LOG_LEVELS.find((level) => level.value === currentLevel)
  )

  // 当外部传入的 currentLevel 变化时，同步更新本地状态
  useEffect(() => {
    setSelectedLevel(currentLevel)
    setSelectedLevelInfo(LOG_LEVELS.find((level) => level.value === currentLevel))
  }, [currentLevel])

  const handleLevelChange = (newLevel: string) => {
    setSelectedLevel(newLevel)
    setSelectedLevelInfo(LOG_LEVELS.find((level) => level.value === newLevel))
    onLevelChange(newLevel)

    // 同步更新前端日志系统
    const levelMap: Record<string, LogLevel> = {
      'DEBUG': LogLevel.DEBUG,
      'INFO': LogLevel.INFO,
      'DEV': LogLevel.DEV,
      'WARNING': LogLevel.WARN,
      'ERROR': LogLevel.ERROR
    }
    configureLogger({ level: levelMap[newLevel] || LogLevel.INFO })
  }

  return (
    <div className="space-y-4">
      {/* 日志级别选择 */}
      <div className="space-y-2">
        <label className="flex items-center gap-2 text-sm font-medium">
          <FileText className="size-4" />
          {t('settings.logging.levelLabel')}
        </label>
        <Select
          value={selectedLevel}
          onValueChange={(value) => handleLevelChange(value)}
        >
          <SelectTrigger aria-label={t('settings.logging.levelLabel')}>
            <SelectValue placeholder={t('settings.logging.levelPlaceholder')} />
          </SelectTrigger>
          <SelectContent>
            {LOG_LEVELS.map((level) => (
              <SelectItem key={level.value} value={level.value}>
                {t(level.labelKey)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {/* 当前级别说明 */}
      {selectedLevelInfo && (
        <div className="flex gap-3 rounded-lg border border-primary/20 bg-primary/5 p-3">
          <Info className="mt-0.5 size-5 shrink-0 text-primary" />
          <div className="text-sm text-foreground">
            <div className="mb-1 font-medium">{t(selectedLevelInfo.labelKey)}</div>
            <div className="text-muted-foreground">
              {t(selectedLevelInfo.descKey)}
            </div>
          </div>
        </div>
      )}

      {/* 日志规则 */}
      <div className="border-t border-border pt-4">
        <LogRulesList values={ruleValues} />
      </div>

      {/* 进入日志中心 */}
      <div className="border-t border-border pt-4">
        <Button variant="outline" size="sm" onClick={() => navigate('/logs')}>
          {t('settings.logging.openLogCenter')}
          <ArrowRight className="ml-2 size-4" />
        </Button>
      </div>
    </div>
  )
}
