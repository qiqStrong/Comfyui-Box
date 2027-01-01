/**
 * Tela 输出与缓存目录分区。
 */

import { useTranslation } from 'react-i18next'
import { FolderOutput, HardDrive } from 'lucide-react'
import { CardContent, Input, Switch } from '@/components/ui'
import type { TelaConfig } from '@/types/tela'
import { FieldRow, PathField, TelaCard, TelaCardHeader } from './TelaUi'

interface OutputTabProps {
  config: TelaConfig
  onChange: (section: 'output', key: string, value: string | boolean) => void
  onBrowseDir: (key: 'output_dir' | 'cache_dir' | 'spill_dir') => void
}

export function TelaOutputTab({ config, onChange, onBrowseDir }: OutputTabProps) {
  const { t } = useTranslation()
  const output = config.output

  return (
    <div className="space-y-6">
      <TelaCard tone="neutral">
        <TelaCardHeader icon={<FolderOutput className="size-4" />} title={t('telaConfig.output.title')} />
        <CardContent className="space-y-2">
          <FieldRow label={t('telaConfig.output.dir')} hint={t('telaConfig.output.dirHint')}>
            <PathField
              value={output.output_dir}
              onChange={(value) => onChange('output', 'output_dir', value)}
              onBrowse={() => onBrowseDir('output_dir')}
              placeholder="~/tela-output"
            />
          </FieldRow>
          <FieldRow label={t('telaConfig.output.nameTemplate')} hint={t('telaConfig.output.nameTemplateHint')}>
            <Input
              value={output.output_name_template}
              onChange={(event) => onChange('output', 'output_name_template', event.target.value)}
              placeholder="%date:yyyy-MM-dd%_%counter%_%prompt%_s%seed%"
              className="font-mono text-xs"
            />
          </FieldRow>
          <FieldRow label={t('telaConfig.output.overwrite')} hint={t('telaConfig.output.overwriteHint')}>
            <Switch checked={output.overwrite} onCheckedChange={(checked) => onChange('output', 'overwrite', checked)} />
          </FieldRow>
        </CardContent>
      </TelaCard>

      <TelaCard tone="neutral">
        <TelaCardHeader
          icon={<HardDrive className="size-4" />}
          title={t('telaConfig.output.cacheTitle')}
          desc={t('telaConfig.output.cacheHint')}
        />
        <CardContent className="space-y-2">
          <FieldRow label={t('telaConfig.output.cacheDir')} hint={t('telaConfig.output.cacheDirHint')}>
            <PathField
              value={output.cache_dir}
              onChange={(value) => onChange('output', 'cache_dir', value)}
              onBrowse={() => onBrowseDir('cache_dir')}
              placeholder="~/.cache/tela"
            />
          </FieldRow>
          <FieldRow label={t('telaConfig.output.spillDir')} hint={t('telaConfig.output.spillDirHint')}>
            <PathField
              value={output.spill_dir}
              onChange={(value) => onChange('output', 'spill_dir', value)}
              onBrowse={() => onBrowseDir('spill_dir')}
              placeholder="$TELA_CACHE/spill"
            />
          </FieldRow>
        </CardContent>
      </TelaCard>
    </div>
  )
}
