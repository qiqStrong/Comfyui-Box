/**
 * Tela 服务设置分区（tela serve 启动参数）。
 */

import { useTranslation } from 'react-i18next'
import { Copy, Info, KeyRound, ListOrdered, Server } from 'lucide-react'
import { Button, CardContent, Input, Switch } from '@/components/ui'
import { Badge } from '@/components/ui/Badge'
import { NativeSelect } from '@/components/ui/NativeSelect'
import type { TelaConfig, TelaLaunchPreview } from '@/types/tela'
import { FieldRow, PathField, TelaCard, TelaCardHeader } from './TelaUi'

interface ServeTabProps {
  config: TelaConfig
  onChange: (section: 'serve', key: string, value: string | number | boolean) => void
  preview: TelaLaunchPreview | null
  apiKeyInput: string
  onApiKeyInputChange: (value: string) => void
  onClearApiKey: () => void
  onBrowseDir: () => void
  onCopyPreview: () => void
}

export function TelaServeTab({
  config,
  onChange,
  preview,
  apiKeyInput,
  onApiKeyInputChange,
  onClearApiKey,
  onBrowseDir,
  onCopyPreview,
}: ServeTabProps) {
  const { t } = useTranslation()
  const serve = config.serve
  const envEntries = Object.entries(preview?.env || {})
  const preloadOptions: Array<[string, string]> = [
    ['auto', t('telaConfig.engine.auto')],
    ['on', t('telaConfig.serve.optionOn')],
    ['off', t('telaConfig.serve.optionOff')],
  ]
  const logFormatOptions: Array<[string, string]> = [
    ['text', t('telaConfig.serve.optionText')],
    ['json', t('telaConfig.serve.optionJson')],
  ]

  return (
    <div className="space-y-6">
      <div className="flex items-start gap-2 rounded-lg border-l-2 border-l-brand/50 bg-brand/5 px-3 py-2 text-xs text-muted-foreground">
        <Info className="mt-0.5 size-4 shrink-0 text-brand" />
        <span>{t('telaConfig.serve.intro')}</span>
      </div>

      <TelaCard tone="neutral">
        <TelaCardHeader icon={<Server className="size-4" />} title={t('telaConfig.serve.networkTitle')} />
        <CardContent className="space-y-2">
          <FieldRow label={t('telaConfig.serve.port')} hint={t('telaConfig.serve.portHint')}>
            <Input
              type="number"
              min={1}
              max={65535}
              value={serve.port}
              onChange={(event) => onChange('serve', 'port', Number(event.target.value))}
            />
          </FieldRow>
          <FieldRow label={t('telaConfig.serve.listen')} hint={t('telaConfig.serve.listenHint')}>
            <Input
              value={serve.listen}
              onChange={(event) => onChange('serve', 'listen', event.target.value)}
              placeholder="127.0.0.1"
              className="font-mono text-xs"
            />
          </FieldRow>
          <FieldRow label={t('telaConfig.serve.allowLocalPaths')} hint={t('telaConfig.serve.allowLocalPathsHint')}>
            <Switch
              checked={serve.allow_local_paths}
              onCheckedChange={(checked) => onChange('serve', 'allow_local_paths', checked)}
            />
          </FieldRow>
        </CardContent>
      </TelaCard>

      <TelaCard tone="warning">
        <TelaCardHeader
          icon={<KeyRound className="size-4" />}
          iconTone="warning"
          title={t('telaConfig.serve.authTitle')}
          desc={t('telaConfig.serve.authHint')}
        />
        <CardContent className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            {serve.has_api_key ? (
              <Badge variant="secondary">{t('telaConfig.serve.keySet', { masked: serve.api_key_masked || '********' })}</Badge>
            ) : (
              <Badge variant="secondary">{t('telaConfig.serve.keyNotSet')}</Badge>
            )}
            {serve.has_api_key && (
              <Button variant="outline" size="sm" onClick={onClearApiKey}>
                {t('telaConfig.serve.clearKey')}
              </Button>
            )}
            {serve.clear_api_key && (
              <Badge variant="warning">{t('telaConfig.serve.willClearKey')}</Badge>
            )}
          </div>
          <div className="flex gap-2">
            <Input
              type="password"
              autoComplete="new-password"
              value={apiKeyInput}
              onChange={(event) => onApiKeyInputChange(event.target.value)}
              placeholder={t('telaConfig.serve.apiKeyPlaceholder')}
              className="font-mono text-xs"
            />
          </div>
        </CardContent>
      </TelaCard>

      <TelaCard tone="neutral">
        <TelaCardHeader icon={<ListOrdered className="size-4" />} title={t('telaConfig.serve.behaviorTitle')} />
        <CardContent className="space-y-2">
          <FieldRow label={t('telaConfig.serve.startFree')} hint={t('telaConfig.serve.startFreeHint')}>
            <Switch checked={serve.start_free} onCheckedChange={(checked) => onChange('serve', 'start_free', checked)} />
          </FieldRow>
          <FieldRow label={t('telaConfig.serve.idleUnload')} hint={t('telaConfig.serve.idleUnloadHint')}>
            <Input
              type="number"
              min={0}
              value={serve.idle_unload_seconds}
              onChange={(event) => onChange('serve', 'idle_unload_seconds', Number(event.target.value))}
            />
          </FieldRow>
          <FieldRow label={t('telaConfig.serve.preloadCodecs')} hint={t('telaConfig.serve.preloadCodecsHint')}>
            <NativeSelect
              value={serve.preload_codecs}
              onValueChange={(value) => onChange('serve', 'preload_codecs', value)}
            >
              {preloadOptions.map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </NativeSelect>
          </FieldRow>
          <FieldRow label={t('telaConfig.serve.logFormat')} hint={t('telaConfig.serve.logFormatHint')}>
            <NativeSelect value={serve.log_format} onValueChange={(value) => onChange('serve', 'log_format', value)}>
              {logFormatOptions.map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </NativeSelect>
          </FieldRow>
          <FieldRow label={t('telaConfig.serve.workDir')} hint={t('telaConfig.serve.workDirHint')}>
            <PathField value={serve.work_dir} onChange={(value) => onChange('serve', 'work_dir', value)} onBrowse={onBrowseDir} />
          </FieldRow>
        </CardContent>
      </TelaCard>

      <TelaCard tone="neutral">
        <TelaCardHeader icon={<ListOrdered className="size-4" />} title={t('telaConfig.serve.queueTitle')} />
        <CardContent className="space-y-2">
          <FieldRow label={t('telaConfig.serve.maxQueue')} hint={t('telaConfig.serve.maxQueueHint')}>
            <Input
              type="number"
              min={1}
              max={1024}
              value={serve.max_queue}
              onChange={(event) => onChange('serve', 'max_queue', Number(event.target.value))}
            />
          </FieldRow>
          <FieldRow label={t('telaConfig.serve.maxBodyMb')} hint={t('telaConfig.serve.maxBodyMbHint')}>
            <Input
              type="number"
              min={1}
              max={8192}
              value={serve.max_body_mb}
              onChange={(event) => onChange('serve', 'max_body_mb', Number(event.target.value))}
            />
          </FieldRow>
          <FieldRow label={t('telaConfig.serve.jobTtl')} hint={t('telaConfig.serve.jobTtlHint')}>
            <Input
              type="number"
              min={0}
              value={serve.job_ttl_s}
              onChange={(event) => onChange('serve', 'job_ttl_s', Number(event.target.value))}
            />
          </FieldRow>
        </CardContent>
      </TelaCard>

      <TelaCard tone="neutral">
        <TelaCardHeader
          icon={<Copy className="size-4" />}
          title={t('telaConfig.serve.previewTitle')}
          desc={t('telaConfig.serve.previewHint')}
          trailing={
            <Button variant="outline" size="sm" onClick={onCopyPreview} disabled={!preview?.success}>
              <Copy className="size-4" />{t('common.copy')}
            </Button>
          }
        />
        <CardContent className="space-y-3">
          <div>
            <div className="mb-1 text-xs font-medium">{t('telaConfig.serve.previewEnv')}</div>
            <pre className="max-h-48 overflow-auto rounded-md border border-brand/20 bg-muted/60 p-3 font-mono text-xs">
              {envEntries.length > 0
                ? envEntries.map(([key, value]) => `${key}=${value}`).join('\n')
                : t('telaConfig.serve.previewEmpty')}
            </pre>
          </div>
          <div>
            <div className="mb-1 text-xs font-medium">{t('telaConfig.serve.previewCommand')}</div>
            <pre className="max-h-48 overflow-auto whitespace-pre-wrap break-all rounded-md border border-brand/20 bg-muted/60 p-3 font-mono text-xs">
              {preview?.command || '—'}
            </pre>
          </div>
        </CardContent>
      </TelaCard>
    </div>
  )
}
