/**
 * 日志中心页面
 * 系统日志（Box 运行日志）/ ComfyUI 终端日志 / 日志管理（清理与备份）
 */

import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router-dom'
import { FileText, ScrollText, Settings2, Terminal } from 'lucide-react'
import { Button } from '@/components/ui'
import { cn } from '@/lib/utils'
import { LogFileViewer } from '@/components/log-center/LogFileViewer'
import { LogManagement } from '@/components/log-center/LogManagement'

type LogTab = 'system' | 'comfyui' | 'manage'

const LOG_TABS: LogTab[] = ['system', 'comfyui', 'manage']

function resolveLogTab(value: string | null): LogTab {
  return LOG_TABS.includes(value as LogTab) ? (value as LogTab) : 'system'
}

export default function LogCenterPage() {
  const { t } = useTranslation()
  const [searchParams, setSearchParams] = useSearchParams()
  const activeTab = resolveLogTab(searchParams.get('tab'))
  // 日志管理的保存按钮挂载到顶部标题行右侧，与环境设置/系统配置保持一致
  const [saveSlot, setSaveSlot] = useState<HTMLDivElement | null>(null)

  // 切换页签时同步到 URL，支持外部以 /logs?tab=comfyui 直达指定页签
  const setActiveTab = (tab: LogTab) => {
    setSearchParams(tab === 'system' ? {} : { tab }, { replace: true })
  }

  const tabs: { id: LogTab; label: string; icon: React.ReactNode }[] = [
    { id: 'system', label: t('logCenter.tabs.system'), icon: <FileText className="size-4" /> },
    { id: 'comfyui', label: t('logCenter.tabs.comfyui'), icon: <Terminal className="size-4" /> },
    { id: 'manage', label: t('logCenter.tabs.manage'), icon: <Settings2 className="size-4" /> },
  ]

  return (
    <div className="container mx-auto space-y-6 p-6">
      <div className="sticky top-0 z-10 -mx-6 -mt-6 bg-background px-6 pb-4 pt-6">
        <div className="mb-4 flex items-center gap-3">
          <ScrollText className="size-6 text-primary" />
          <div>
            <h1 className="text-2xl font-bold">{t('logCenter.title')}</h1>
            <p className="text-xs text-muted-foreground">{t('logCenter.subtitle')}</p>
          </div>
          {activeTab === 'manage' && <div className="ml-auto" ref={setSaveSlot} />}
        </div>

        <div className="flex gap-2 overflow-x-auto border-b border-border">
          {tabs.map((tab) => (
            <Button
              key={tab.id}
              variant="ghost"
              onClick={() => setActiveTab(tab.id)}
              className={cn(
                'whitespace-nowrap rounded-none border-b-2',
                activeTab === tab.id
                  ? 'border-primary text-primary'
                  : 'border-transparent text-muted-foreground hover:text-foreground'
              )}
            >
              {tab.icon}
              {tab.label}
            </Button>
          ))}
        </div>
      </div>

      {activeTab === 'system' && <LogFileViewer kind="system" />}
      {activeTab === 'comfyui' && <LogFileViewer kind="comfyui" />}
      {activeTab === 'manage' && <LogManagement saveSlot={saveSlot} />}
    </div>
  )
}
