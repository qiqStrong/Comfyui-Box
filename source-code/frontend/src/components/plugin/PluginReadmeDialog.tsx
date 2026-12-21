/**
 * PluginReadmeDialog 插件 README 阅读弹框
 *
 * 点开时才向后端请求 README 内容，按界面语言选择对应文件（无对应语言时回退到默认 README）。
 * 内容复用 AI 模块的 MarkdownRenderer 渲染，长文档由后端截断并在文末说明。
 */

import React, { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { BookOpen, FolderOpen, Loader2, AlertCircle } from 'lucide-react';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Button } from '@/components/ui/Button';
import { MarkdownRenderer } from '@/components/ai/MarkdownRenderer';
import { pluginAPI } from '@/services/PluginAPIService';

export interface PluginReadmeDialogProps {
  /** 插件名称（含 .disabled 后缀的原始目录名） */
  pluginName: string;
  /** 是否打开 */
  open: boolean;
  /** 打开状态变化 */
  onOpenChange: (open: boolean) => void;
}

interface ReadmeState {
  loading: boolean;
  error: string;
  fileName: string;
  content: string;
}

export const PluginReadmeDialog: React.FC<PluginReadmeDialogProps> = ({
  pluginName,
  open,
  onOpenChange,
}) => {
  const { t, i18n } = useTranslation();
  const [state, setState] = useState<ReadmeState>({
    loading: false,
    error: '',
    fileName: '',
    content: '',
  });

  useEffect(() => {
    if (!open || !pluginName) return;
    let cancelled = false;
    const language = (i18n.language || 'zh').toLowerCase().startsWith('en') ? 'en' : 'zh';

    setState({ loading: true, error: '', fileName: '', content: '' });

    pluginAPI
      .getPluginReadme(pluginName, language)
      .then((result) => {
        if (cancelled) return;
        if (result.success) {
          setState({
            loading: false,
            error: '',
            fileName: result.file_name || 'README.md',
            content: result.content || '',
          });
        } else {
          setState({
            loading: false,
            error: result.error || t('plugin.readme.loadFailed'),
            fileName: '',
            content: '',
          });
        }
      })
      .catch((error) => {
        if (cancelled) return;
        setState({
          loading: false,
          error: error?.message || t('plugin.readme.loadFailed'),
          fileName: '',
          content: '',
        });
      });

    return () => {
      cancelled = true;
    };
  }, [open, pluginName, i18n.language, t]);

  const handleOpenFolder = () => {
    pluginAPI.openPluginFolder(pluginName).catch(() => undefined);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[85vh] w-[min(920px,92vw)] max-w-none flex-col gap-3 sm:max-w-none">
        <DialogHeader className="pr-8">
          <DialogTitle className="flex items-center gap-2 text-base">
            <BookOpen className="size-4 shrink-0 text-primary" />
            <span className="truncate">{pluginName}</span>
            {state.fileName && (
              <span className="shrink-0 rounded border border-border bg-muted px-1.5 py-0.5 text-xs font-normal text-content-muted">
                {state.fileName}
              </span>
            )}
          </DialogTitle>
          <DialogDescription className="text-xs">
            {t('plugin.readme.subtitle')}
          </DialogDescription>
        </DialogHeader>

        <div className="min-h-[280px] flex-1 overflow-y-auto rounded-md border border-border bg-surface px-4 py-3">
          {state.loading ? (
            <div className="flex h-[260px] items-center justify-center gap-2 text-sm text-content-secondary">
              <Loader2 className="size-4 animate-spin" />
              <span>{t('plugin.readme.loading')}</span>
            </div>
          ) : state.error ? (
            <div className="flex h-[260px] flex-col items-center justify-center gap-2 text-center text-sm text-content-secondary">
              <AlertCircle className="size-6 text-content-muted" />
              <p>{state.error}</p>
            </div>
          ) : (
            <div className="plugin-readme-markdown">
              <MarkdownRenderer content={state.content} />
            </div>
          )}
        </div>

        <div className="flex items-center justify-between gap-2">
          <Button variant="outline" size="sm" onClick={handleOpenFolder} className="gap-1.5">
            <FolderOpen className="size-3.5" />
            {t('plugin.readme.openFolder')}
          </Button>
          <Button variant="ghost" size="sm" onClick={() => onOpenChange(false)}>
            {t('common.close')}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default PluginReadmeDialog;
