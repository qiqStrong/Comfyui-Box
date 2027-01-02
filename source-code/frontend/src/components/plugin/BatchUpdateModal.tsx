/**
 * BatchUpdateModal 组件
 * 
 * 批量更新模态窗口
 * - 展示批量更新进度
 * - 管理并发更新流程
 * - 显示更新结果摘要
 * - 支持二次确认
 * 
 * 验证需求: 2.1, 2.3, 7.1, 7.2, 7.3, 7.6, 7.7（批量更新）
 */

import React, { useEffect, useState, useCallback, useMemo, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { Loading } from '@/components/ui/Loading';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from '@/components/ui/dialog';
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
import { 
  CheckCircle2, 
  XCircle, 
  Clock, 
  RefreshCw,
  AlertCircle,
  TrendingUp
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { pluginAPI } from '@/services/PluginAPIService';
import { useSettingsStore } from '@/stores/useSettingsStore';
import { ConfirmUpdateDialog } from './ConfirmUpdateDialog';
import type { 
  PluginInfo, 
  UpdateProgress, 
  UpdateSummary,
  UpdateResult 
} from '@/types/plugin';

/**
 * BatchUpdateModal 组件属性
 */
export interface BatchUpdateModalProps {
  /** 待更新插件列表 */
  plugins: PluginInfo[];
  /** 关闭回调（仅更新完成后可用） */
  onClose: () => void;
  /** 完成回调 - 传入更新后的插件列表进行局部更新 */
  onComplete: (updatedPlugins: PluginInfo[]) => void;
  /** Git 并发数（可选，默认使用配置值） */
  maxWorkers?: number;
}

/**
 * BatchUpdateModal 组件
 */
export const BatchUpdateModal: React.FC<BatchUpdateModalProps> = ({
  plugins,
  onClose,
  onComplete,
  maxWorkers,
}) => {
  const { t } = useTranslation();
  // 从 settings store 读取 Git 并发数配置
  // 验证需求: 13.5（使用配置的并发数）
  const { systemSettings } = useSettingsStore();
  
  // 状态管理
  const [showConfirm, setShowConfirm] = useState<boolean>(true);  // 是否显示确认对话框
  const [isUpdating, setIsUpdating] = useState<boolean>(false);   // 是否正在更新
  const [updateProgress, setUpdateProgress] = useState<Map<string, UpdateProgress>>(new Map());
  const [completed, setCompleted] = useState<boolean>(false);
  const [summary, setSummary] = useState<UpdateSummary>({
    total: plugins.length,
    success: 0,
    failed: 0,
    dependencies_installed: 0,
  });
  const [error, setError] = useState<string | null>(null);
  const [showCloseConfirm, setShowCloseConfirm] = useState<boolean>(false);
  const runningRef = useRef(false);

  /**
   * 初始化更新进度
   */
  // 依赖插件名称签名而非数组引用：父组件重渲染常传内容相同的全新数组，
  // 用引用做依赖会把进行中的批量更新进度重置清零。名称集合真的变了才重置。
  const pluginNamesKey = useMemo(
    () => plugins.map(p => p.name).join('\u0000'),
    [plugins]
  );

  // 用 ref 读取最新 plugins，让初始化 effect 只依赖名称签名，
  // 避免把 plugins 引用重新引入依赖数组。
  const pluginsRef = useRef(plugins);
  useEffect(() => {
    pluginsRef.current = plugins;
  }, [plugins]);

  // 注意：故意不把 t 放进依赖 —— 切换语言时重建进度会把进行中的批量更新清零。
  useEffect(() => {
    const currentPlugins = pluginsRef.current;
    const initialProgress = new Map<string, UpdateProgress>();
    
    currentPlugins.forEach(plugin => {
      initialProgress.set(plugin.name, {
        status: 'waiting',
        progress: 0,
        message: t('plugin.batchUpdate.waiting'),
        newDependenciesCount: 0,
      });
    });
    
    console.log('[BatchUpdateModal] 初始化进度状态', {
      pluginCount: currentPlugins.length,
      pluginNames: Array.from(initialProgress.keys())
    });
    
    setUpdateProgress(initialProgress);
    // 摘要的 total 原本只在挂载时取 plugins.length，插件集合变化时必须同步
    setSummary({
      total: currentPlugins.length,
      success: 0,
      failed: 0,
      dependencies_installed: 0,
    });
  }, [pluginNamesKey]);

  /**
   * 更新单个插件的进度
   */
  const updatePluginProgress = useCallback((
    pluginName: string,
    progress: Partial<UpdateProgress>
  ) => {
    setUpdateProgress(prev => {
      const newProgress = new Map(prev);
      const current = newProgress.get(pluginName);
      
      if (current) {
        newProgress.set(pluginName, {
          ...current,
          ...progress,
        });
      } else {
        // 如果插件不在进度 Map 中，记录警告并创建新条目
        console.warn(`[BatchUpdateModal] 插件 ${pluginName} 不在进度 Map 中，创建新条目`);
        newProgress.set(pluginName, {
          status: 'waiting',
          progress: 0,
          message: t('plugin.batchUpdate.waiting'),
          newDependenciesCount: 0,
          ...progress,
        });
      }
      
      return newProgress;
    });
  }, [t]);

  /**
   * 执行批量更新
   */
  const executeBatchUpdate = useCallback(async () => {
    if (runningRef.current) return;
    runningRef.current = true;
    try {
      // 设置更新状态
      setIsUpdating(true);
      
      // 日志：记录传入的插件列表
      console.log('[BatchUpdateModal] 开始批量更新', {
        pluginCount: plugins.length,
        pluginNames: plugins.map(p => p.name),
        pluginsWithUpdate: plugins.filter(p => p.has_update).map(p => p.name)
      });
      
      // 设置所有插件为更新中状态
      plugins.forEach(plugin => {
        updatePluginProgress(plugin.name, {
          status: 'updating',
          progress: 10,
          message: t('plugin.batchUpdate.updatingPlugin'),
        });
      });

      // 使用传入的 maxWorkers 或配置的 gitConcurrency
      // 验证需求: 13.5（使用配置的并发数调用 API）
      const concurrency = maxWorkers ?? systemSettings.gitConcurrency;
      
      console.log('[BatchUpdateModal] API 调用参数', {
        concurrency,
        source: maxWorkers !== undefined ? 'props' : 'settings'
      });

      // 调用批量更新 API：优先提交到统一任务池并轮询进度，旧 mock 环境回退同步接口
      let response: any;
      const api = pluginAPI as any;
      if (typeof api.submitUpdateAllPlugins === 'function') {
        const submitted = await api.submitUpdateAllPlugins(undefined, concurrency);
        if (!submitted?.success) {
          response = { success: false, error: submitted?.error || submitted?.message };
        } else {
          const items: Array<{ plugin_name: string; task_id?: string | null; error?: string }> = submitted.items || [];
          const finalByPlugin = new Map<string, UpdateResult>();

          if (items.length === 0) {
            response = {
              success: true,
              results: [],
              summary: { total: 0, success: 0, failed: 0, dependencies_installed: 0 },
            };
          } else {
            const deadline = Date.now() + 30 * 60 * 1000;
            while (Date.now() < deadline) {
              const list = await pluginAPI.getPluginTasks();
              const tasks = list.tasks || [];
              let allDone = true;
              for (const item of items) {
                if (finalByPlugin.has(item.plugin_name)) continue;
                if (!item.task_id) {
                  finalByPlugin.set(item.plugin_name, {
                    plugin_name: item.plugin_name,
                    success: false,
                    message: item.error || '提交更新任务失败',
                    dependency_changed: false,
                    new_dependencies: [],
                    dependencies_installed: 0,
                    plugin: null as any,
                  } as any);
                  continue;
                }
                const task = tasks.find(t => t.task_id === item.task_id);
                if (!task) {
                  allDone = false;
                  continue;
                }
                if (task.status === 'pending' || task.status === 'running') {
                  allDone = false;
                  updatePluginProgress(item.plugin_name, {
                    status: 'updating',
                    progress: task.progress || 0,
                    message: t('plugin.batchUpdate.updatingPlugin'),
                  });
                  continue;
                }
                const taskResult = (task.result && typeof task.result === 'object') ? task.result : {};
                const succeeded = task.status === 'success' && taskResult.success !== false;
                finalByPlugin.set(item.plugin_name, {
                  plugin_name: item.plugin_name,
                  success: succeeded,
                  message: succeeded
                    ? (taskResult.message || t('plugin.updateSuccess'))
                    : (taskResult.message || taskResult.error || task.error_message || t('plugin.updateFailed')),
                  dependency_changed: Boolean(taskResult.dependency_changed),
                  new_dependencies: taskResult.new_dependencies || [],
                  dependencies_installed: 0,
                  plugin: taskResult.plugin || null,
                } as any as UpdateResult);
              }
              if (allDone && finalByPlugin.size >= items.length) break;
              await new Promise(resolve => setTimeout(resolve, 500));
            }

            const results: UpdateResult[] = items.map(item => {
              if (finalByPlugin.has(item.plugin_name)) {
                return finalByPlugin.get(item.plugin_name)!;
              }
              return {
                plugin_name: item.plugin_name,
                success: false,
                message: t('plugin.batchUpdate.failed'),
                dependency_changed: false,
                new_dependencies: [],
                dependencies_installed: 0,
                plugin: null as any,
              } as any as UpdateResult;
            });
            const successCount = results.filter(r => r.success).length;
            response = {
              success: true,
              results,
              summary: {
                total: results.length,
                success: successCount,
                failed: results.length - successCount,
                dependencies_installed: 0,
              },
            };
          }
        }
      } else {
        response = await pluginAPI.updateAllPlugins(undefined, concurrency);
      }

      // 日志：记录 API 响应
      console.log('[BatchUpdateModal] API 响应', {
        success: response.success,
        resultsCount: response.results?.length || 0,
        summary: response.summary,
        error: response.error
      });

      if (response.success && response.results) {
        // 日志：记录每个插件的更新结果
        console.log('[BatchUpdateModal] 更新结果详情', 
          response.results.map((r: UpdateResult) => ({
            name: r.plugin_name,
            success: r.success,
            message: r.message
          }))
        );
        
        // 处理每个插件的更新结果
        response.results.forEach((result: UpdateResult) => {
          const newStatus = result.success ? 'success' : 'failed';
          // 结构化记录新增依赖数：摘要统计不能靠解析 message 文本，
          // 任何 i18n 译文改动都会让字符串匹配静默归零。
          const newDependenciesCount = result.dependency_changed
            ? (result.new_dependencies?.length ?? 0)
            : 0;
          
          // 构建消息：优先显示依赖变化信息
          let newMessage = '';
          if (result.success) {
            if (newDependenciesCount > 0) {
              newMessage = t('plugin.updateSuccessWithDeps', { count: newDependenciesCount });
            } else {
              newMessage = t('plugin.updateSuccess');
            }
          } else {
            newMessage = result.message || t('plugin.updateFailed');
          }
          
          console.log(`[BatchUpdateModal] 更新插件状态: ${result.plugin_name}`, {
            status: newStatus,
            message: newMessage,
            dependencyChanged: result.dependency_changed,
            newDependenciesCount
          });
          
          updatePluginProgress(result.plugin_name, {
            status: newStatus,
            progress: 100,
            message: newMessage,
            newDependenciesCount,
          });
        });

        // 更新摘要
        if (response.summary) {
          setSummary(response.summary);
        }

        // 标记为完成
        setCompleted(true);

        // 调用完成回调,传入更新后的插件信息进行局部更新
        // 从API响应中提取更新后的插件信息
        const updatedPlugins: PluginInfo[] = response.results
          .filter((result: UpdateResult) => result.success && result.plugin)
          .map((result: UpdateResult) => result.plugin!);
        
        console.log('[BatchUpdateModal] 批量更新完成,局部更新插件', {
          updatedCount: updatedPlugins.length,
          pluginNames: updatedPlugins.map(p => p.name),
          failedCount: response.summary?.failed || 0
        });
        
        onComplete(updatedPlugins);

        // 如果有失败的插件，设置全局错误提示
        if (response.summary && response.summary.failed > 0) {
          setError(t('plugin.batchUpdate.partialFailed', { count: response.summary.failed }));
        }

        // 记录日志
        console.log('[BatchUpdateModal] 批量更新完成', response.summary);
      } else {
        const errorMsg = response.error || t('plugin.batchUpdate.failed');
        setError(errorMsg);
        
        // 将所有插件标记为失败
        plugins.forEach(plugin => {
          updatePluginProgress(plugin.name, {
            status: 'failed',
            progress: 0,
            message: errorMsg,
          });
        });

        console.error('[BatchUpdateModal] 批量更新失败', errorMsg);
      }
    } catch (err: any) {
      const errorMsg = err?.message || t('plugin.batchUpdate.error');
      setError(errorMsg);
      
      // 将所有插件标记为失败
      plugins.forEach(plugin => {
        updatePluginProgress(plugin.name, {
          status: 'failed',
          progress: 0,
          message: errorMsg,
        });
      });

      console.error('[BatchUpdateModal] 批量更新异常', err);
    } finally {
      // 确保更新状态被重置
      runningRef.current = false;
      setIsUpdating(false);
    }
  }, [plugins, maxWorkers, systemSettings.gitConcurrency, updatePluginProgress, onComplete, t]);

  /**
   * 处理确认更新
   * 验证需求: 2.3
   */
  const handleConfirm = () => {
    setShowConfirm(false);
    executeBatchUpdate();
  };

  /**
   * 处理取消更新
   * 验证需求: 2.4
   */
  const handleCancel = () => {
    onClose();
  };

  /**
   * 控制 body overflow，防止背景滚动
   */
  useEffect(() => {
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = 'unset';
    };
  }, []);

  /**
   * 处理关闭
   * 验证需求: 3.1, 3.2（更新完成前不可关闭）
   */
  const handleClose = () => {
    if (isUpdating) {
      setShowCloseConfirm(true);
      return;
    }
    onClose();
  };

  /**
   * 获取状态图标
   */
  const getStatusIcon = (status: UpdateProgress['status']) => {
    switch (status) {
      case 'waiting':
        return <Clock className="size-4 text-muted-foreground" />;
      case 'updating':
        return <RefreshCw className="size-4 animate-spin text-info" />;
      case 'success':
        return <CheckCircle2 className="size-4 text-success" />;
      case 'failed':
        return <XCircle className="size-4 text-destructive" />;
      default:
        return null;
    }
  };

  /**
   * 获取状态文本
   */
  const getStatusText = (status: UpdateProgress['status']) => {
    switch (status) {
      case 'waiting':
        return t('plugin.batchUpdate.status.waiting');
      case 'updating':
        return t('plugin.batchUpdate.status.updating');
      case 'success':
        return t('plugin.batchUpdate.status.success');
      case 'failed':
        return t('plugin.batchUpdate.status.failed');
      default:
        return '';
    }
  };

  return (
    <>
      {/* 确认对话框 */}
      {showConfirm && (
        <ConfirmUpdateDialog
          plugins={plugins}
          onConfirm={handleConfirm}
          onCancel={handleCancel}
        />
      )}

      {/* 批量更新进度对话框 */}
      {!showConfirm && (
        <Dialog open onOpenChange={(open) => { if (!open) handleClose() }}>
          <DialogContent className="max-w-2xl">
            <DialogHeader>
              <DialogTitle>{t('plugin.batchUpdate.title')}</DialogTitle>
              <DialogDescription>
                {completed ? t('plugin.batchUpdate.completed') : t('plugin.batchUpdate.inProgress')}
              </DialogDescription>
            </DialogHeader>

        {/* 全局错误提示 */}
        {error && (
          <div className="mb-4 rounded-lg border border-destructive bg-destructive/10 p-4">
            <div className="flex items-start gap-3">
              <AlertCircle className="mt-0.5 size-5 text-destructive" />
              <div className="flex-1">
                <h4 className="mb-1 font-semibold text-destructive">{t("plugin.batchUpdate.failed")}</h4>
                <p className="text-sm text-muted-foreground">
                  {error}
                </p>
              </div>
            </div>
          </div>
        )}

        {/* 更新结果摘要 */}
        {completed && (
          <div className="mb-4 rounded-lg border border-border bg-muted/50 p-3">
            <div className="mb-2 flex items-center gap-2">
              <TrendingUp className="size-4 text-primary" />
              <h3 className="text-sm font-semibold text-foreground">
                {t('plugin.batchUpdate.summary')}
              </h3>
            </div>
            
            <div className="grid grid-cols-4 gap-3">
              <div className="text-center">
                <div className="text-xl font-bold text-foreground">
                  {summary.total}
                </div>
                <div className="text-xs text-muted-foreground">
                  {t('plugin.batchUpdate.summaryTotal')}
                </div>
              </div>

              <div className="text-center">
                <div className="text-xl font-bold text-success">
                  {summary.success}
                </div>
                <div className="text-xs text-muted-foreground">
                  {t('plugin.batchUpdate.summarySuccess')}
                </div>
              </div>

              <div className="text-center">
                <div className="text-xl font-bold text-destructive">
                  {summary.failed}
                </div>
                <div className="text-xs text-muted-foreground">
                  {t('plugin.batchUpdate.summaryFailed')}
                </div>
              </div>

              <div className="text-center">
                <div className="text-xl font-bold text-info">
                  {Array.from(updateProgress.values()).filter(
                    p => p.status === 'success' && p.newDependenciesCount > 0
                  ).length}
                </div>
                <div className="text-xs text-muted-foreground">
                  {t('plugin.batchUpdate.summaryDeps')}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* 插件更新列表 */}
        <div className="max-h-96 space-y-2 overflow-y-auto">
          {plugins.map(plugin => {
            const progress = updateProgress.get(plugin.name);
            
            if (!progress) return null;

            return (
              <div
                key={plugin.name}
                className={cn(
                  'rounded-lg border p-2 transition-colors',
                  'border-border bg-card'
                )}
              >
                {/* 插件名称和状态 */}
                <div className="flex items-center justify-between">
                  <div className="flex min-w-0 flex-1 items-center gap-2">
                    {/* 状态图标 */}
                    {getStatusIcon(progress.status)}
                    
                    {/* 插件名称 */}
                    <span className="break-all font-medium text-foreground">
                      {plugin.name}
                    </span>
                    
                    {/* 状态徽章 */}
                    <Badge
                      variant={progress.status === 'success' ? 'default' : 'secondary'}
                      className={cn(
                        'text-xs flex-shrink-0',
                        progress.status === 'success' && 'bg-success/10 text-success',
                        progress.status === 'failed' && 'bg-danger/10 text-danger',
                        progress.status === 'updating' && 'bg-info/10 text-info'
                      )}
                    >
                      {getStatusText(progress.status)}
                    </Badge>
                  </div>
                </div>
                
                {/* 失败时显示错误提示 */}
                {progress.status === 'failed' && (
                  <div className="mt-2 rounded border border-danger bg-danger/10 p-2">
                    <div className="flex items-start gap-2">
                      <AlertCircle className="mt-0.5 size-3 shrink-0 text-danger" />
                      <div className="text-xs text-danger">
                        {progress.message || t('plugin.batchUpdate.unknownError')}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* 底部按钮 */}
        <div className="mt-6 flex justify-end gap-2 border-t border-border pt-4">
          {isUpdating && (
            <div className="mr-auto flex items-center gap-2 text-sm text-muted-foreground">
              <Loading size="sm" />
              <span>{t("plugin.batchUpdate.updating")}</span>
            </div>
          )}
          
          <Button
            onClick={handleClose}
            variant={!isUpdating ? 'default' : 'outline'}
          >
            {isUpdating ? t('plugin.batchUpdate.closeAnyway') : t('common.close')}
          </Button>
        </div>
          </DialogContent>
        </Dialog>
      )}
      <AlertDialog open={showCloseConfirm} onOpenChange={setShowCloseConfirm}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t('plugin.batchUpdate.closeWarningTitle')}</AlertDialogTitle>
            <AlertDialogDescription>
              {t('plugin.batchUpdate.closeWarningDescription')}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{t('common.continueWaiting')}</AlertDialogCancel>
            <AlertDialogAction
              onClick={() => { setShowCloseConfirm(false); onClose() }}
              className="bg-warning text-warning-foreground hover:bg-warning/90"
            >
              {t('common.forceClose')}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
};

/**
 * 默认导出
 */
export default BatchUpdateModal;
