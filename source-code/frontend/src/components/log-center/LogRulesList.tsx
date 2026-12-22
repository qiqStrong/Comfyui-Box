/**
 * 日志规则清单：把后端原先隐式生效的日志规则显式展示给用户
 */

import { useTranslation } from 'react-i18next'
import { ListChecks } from 'lucide-react'
import { formatLogSize } from '@/utils/logFormat'

export interface LogRuleValues {
  maxFileSize: number
  keepDays: number
  maxFiles: number
  autoCleanup: boolean
  cleanupIntervalHours: number
  autoBackup: boolean
  backupKeepCount: number
}

const DEFAULT_LOG_RULE_VALUES: LogRuleValues = {
  maxFileSize: 100 * 1024 * 1024,
  keepDays: 30,
  maxFiles: 10,
  autoCleanup: true,
  cleanupIntervalHours: 24,
  autoBackup: false,
  backupKeepCount: 10,
}

interface LogRulesListProps {
  values?: Partial<LogRuleValues>
  showHeader?: boolean
}

export function LogRulesList({ values, showHeader = true }: LogRulesListProps) {
  const { t } = useTranslation()
  const merged: LogRuleValues = { ...DEFAULT_LOG_RULE_VALUES, ...values }

  const rules = [
    t('settings.logging.ruleNewFileOnStart'),
    t('settings.logging.ruleRotateBySize', { size: formatLogSize(merged.maxFileSize) }),
    t('settings.logging.ruleKeepDays', { days: merged.keepDays }),
    t('settings.logging.ruleMaxFiles', { count: merged.maxFiles }),
    t('settings.logging.ruleAutoCleanup', {
      status: merged.autoCleanup ? t('settings.logging.enabled') : t('settings.logging.disabled'),
      hours: merged.cleanupIntervalHours,
    }),
    t('settings.logging.ruleBackup', {
      status: merged.autoBackup ? t('settings.logging.enabled') : t('settings.logging.disabled'),
      count: merged.backupKeepCount,
    }),
    t('settings.logging.ruleComfyuiDir'),
  ]

  return (
    <div className="space-y-3">
      {showHeader && (
        <div className="flex items-center gap-2 text-sm font-medium">
          <ListChecks className="size-4" />
          {t('settings.logging.rulesTitle')}
        </div>
      )}
      <ul className="space-y-2 rounded-lg border border-border bg-muted/30 p-3 text-sm text-muted-foreground">
        {rules.map((rule) => (
          <li key={rule} className="flex gap-2">
            <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-primary" />
            <span className="break-all">{rule}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
