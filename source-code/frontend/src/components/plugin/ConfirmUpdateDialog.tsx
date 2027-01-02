/**
 * ConfirmUpdateDialog 组件
 * 
 * 批量更新确认对话框
 * - 显示待更新插件数量
 * - 提供确认和取消按钮
 * - 使用标准 AlertDialog 组件
 */

import React, { useRef } from 'react';
import { useTranslation } from 'react-i18next';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog';
import { AlertTriangle, Package } from 'lucide-react';
import type { PluginInfo } from '@/types/plugin';

export interface ConfirmUpdateDialogProps {
  plugins: PluginInfo[];
  onConfirm: () => void;
  onCancel: () => void;
}

export const ConfirmUpdateDialog: React.FC<ConfirmUpdateDialogProps> = ({
  plugins,
  onConfirm,
  onCancel,
}) => {
  const { t } = useTranslation();

  // 点「确认更新」后 AlertDialog 自身会关闭并触发 onOpenChange(false)，
  // 若此时再调 onCancel，调用方会把刚启动的批量更新直接关掉。
  // 用 ref 标记「关闭是由确认引起的」，避免把确认误判为取消。
  const confirmedRef = useRef(false);

  const displayPlugins = plugins.slice(0, 5);
  const hasMore = plugins.length > 5;

  const handleConfirm = () => {
    confirmedRef.current = true;
    onConfirm();
  };

  const handleOpenChange = (open: boolean) => {
    if (open) return;
    if (confirmedRef.current) return;
    onCancel();
  };

  return (
    <AlertDialog open onOpenChange={handleOpenChange}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <div className="mb-2 flex items-start gap-4">
            <div className="flex size-12 shrink-0 items-center justify-center rounded-full bg-warning/10">
              <AlertTriangle className="size-6 text-warning" />
            </div>
            <div className="flex-1">
              <AlertDialogTitle>{t('plugin.confirmUpdate.title')}</AlertDialogTitle>
              <AlertDialogDescription className="mt-1">
                {t('plugin.confirmUpdate.description', { count: plugins.length })}
              </AlertDialogDescription>
            </div>
          </div>
        </AlertDialogHeader>

        <div className="mb-4 rounded-lg border border-border bg-muted/50 p-4">
          <div className="mb-3 flex items-center gap-2">
            <Package className="size-4 text-muted-foreground" />
            <span className="text-sm font-medium text-foreground">
              {t('plugin.confirmUpdate.pluginsToUpdate')}
            </span>
          </div>
          <ul className="space-y-1">
            {displayPlugins.map((plugin) => (
              <li
                key={plugin.name}
                className="flex items-center gap-2 text-sm text-muted-foreground"
              >
                <span className="size-1 rounded-full bg-muted-foreground" />
                {plugin.name}
              </li>
            ))}
            {hasMore && (
              <li className="flex items-center gap-2 text-sm text-muted-foreground">
                <span className="size-1 rounded-full bg-muted-foreground" />
                {t('plugin.confirmUpdate.andMore', { count: plugins.length - 5 })}
              </li>
            )}
          </ul>
        </div>

        <div className="mb-4 rounded-lg border border-warning/30 bg-warning/10 p-3">
          <p className="text-sm text-warning">
            <strong>{t("common.note")}:</strong>{t('plugin.confirmUpdate.warning')}
          </p>
        </div>

        <AlertDialogFooter>
          {/* 取消的 onCancel 统一由 handleOpenChange 触发，避免 onClick 与
              onOpenChange 各调一次导致调用方重复关闭。 */}
          <AlertDialogCancel>
            {t('common.cancel')}
          </AlertDialogCancel>
          <AlertDialogAction onClick={handleConfirm}>
            {t('plugin.confirmUpdate.confirm')}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
};

export default ConfirmUpdateDialog;
