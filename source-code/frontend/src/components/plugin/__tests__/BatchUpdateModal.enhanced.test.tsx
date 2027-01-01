/**
 * BatchUpdateModal 增强测试
 * 
 * 测试确认对话框和关闭控制逻辑
 * 验证需求: 2.1, 2.3, 3.1, 3.2, 3.3, 3.4, 3.5
 * 属性 1: 关闭操作的状态依赖性
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { BatchUpdateModal } from '../BatchUpdateModal';
import type { PluginInfo } from '@/types/plugin';

// Mock pluginAPI
vi.mock('@/services/PluginAPIService', () => ({
  pluginAPI: {
    updateAllPlugins: vi.fn(),
  },
}));

// Mock useSettingsStore
vi.mock('@/stores/useSettingsStore', () => ({
  useSettingsStore: () => ({
    systemSettings: {
      gitConcurrency: 10,
    },
  }),
}));

describe('BatchUpdateModal - 确认对话框和关闭控制', () => {
  const mockPlugins: PluginInfo[] = [
    {
      name: 'test-plugin-1',
      path: '/path/to/plugin-1',
      is_git_repo: true,
      has_update: true,
      enabled: true,
    },
    {
      name: 'test-plugin-2',
      path: '/path/to/plugin-2',
      is_git_repo: true,
      has_update: true,
      enabled: true,
    },
  ] as PluginInfo[];

  const mockOnClose = vi.fn();
  const mockOnComplete = vi.fn();

  const successResponse = {
    success: true,
    results: [],
    summary: {
      total: 2,
      success: 2,
      failed: 0,
      dependencies_installed: 0,
    },
  };

  /** Dialog 通过 Radix portal 渲染到 document.body，遮罩必须从 body 上查 */
  const getProgressOverlay = () =>
    document.querySelector('[class*="bg-black/50"]') as HTMLElement | null;

  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    document.body.style.overflow = 'unset';
  });

  describe('确认对话框测试', () => {
    it('应该在初始状态显示确认对话框', () => {
      render(
        <BatchUpdateModal
          plugins={mockPlugins}
          onClose={mockOnClose}
          onComplete={mockOnComplete}
        />
      );

      // 验证确认对话框显示
      expect(screen.getByText('确认批量更新')).toBeInTheDocument();
      expect(screen.getByText(/您即将更新/)).toBeInTheDocument();
      
      // 验证确认和取消按钮
      expect(screen.getByText('确认更新')).toBeInTheDocument();
      expect(screen.getByText('取消')).toBeInTheDocument();
    });

    it('应该在点击取消时关闭对话框', () => {
      render(
        <BatchUpdateModal
          plugins={mockPlugins}
          onClose={mockOnClose}
          onComplete={mockOnComplete}
        />
      );

      const cancelButton = screen.getByText('取消');
      fireEvent.click(cancelButton);

      expect(mockOnClose).toHaveBeenCalledTimes(1);
    });

    it('应该在点击确认后隐藏确认对话框并显示进度对话框', async () => {
      const { pluginAPI } = await import('@/services/PluginAPIService');
      
      // Mock API 返回成功
      (pluginAPI.updateAllPlugins as any).mockResolvedValue(successResponse);

      render(
        <BatchUpdateModal
          plugins={mockPlugins}
          onClose={mockOnClose}
          onComplete={mockOnComplete}
        />
      );

      // 点击确认按钮
      const confirmButton = screen.getByText('确认更新');
      fireEvent.click(confirmButton);

      // 等待确认对话框消失
      await waitFor(() => {
        expect(screen.queryByText('确认批量更新')).not.toBeInTheDocument();
      });

      // 验证进度对话框显示
      await waitFor(() => {
        expect(screen.getByText('批量更新插件')).toBeInTheDocument();
      });
    });
  });

  describe('关闭控制逻辑测试 - 属性 1', () => {
    it('更新进行中点击关闭应该弹出二次确认而不是直接关闭', async () => {
      const { pluginAPI } = await import('@/services/PluginAPIService');
      
      // Mock API 永不返回，模拟更新进行中
      (pluginAPI.updateAllPlugins as any).mockImplementation(() => new Promise(() => {}));

      render(
        <BatchUpdateModal
          plugins={mockPlugins}
          onClose={mockOnClose}
          onComplete={mockOnComplete}
        />
      );

      fireEvent.click(screen.getByText('确认更新'));

      await waitFor(() => {
        expect(screen.getByText('批量更新插件')).toBeInTheDocument();
      });

      // 更新中按钮文案为「仍然关闭」，且未禁用（改为二次确认）
      const closeButton = screen.getByText('仍然关闭');
      expect(closeButton).not.toBeDisabled();

      // 显示「正在更新插件...」提示
      expect(screen.getByText('正在更新插件...')).toBeInTheDocument();

      fireEvent.click(closeButton);

      // 弹出二次确认对话框，onClose 不应被调用
      await waitFor(() => {
        expect(screen.getByText('更新进行中')).toBeInTheDocument();
      });
      expect(mockOnClose).not.toHaveBeenCalled();

      // 选择「继续等待」后仍不关闭
      fireEvent.click(screen.getByText('继续等待'));
      await waitFor(() => {
        expect(screen.queryByText('更新进行中')).not.toBeInTheDocument();
      });
      expect(mockOnClose).not.toHaveBeenCalled();
    });

    it('更新进行中二次确认后点击强制关闭应该调用 onClose', async () => {
      const { pluginAPI } = await import('@/services/PluginAPIService');
      (pluginAPI.updateAllPlugins as any).mockImplementation(() => new Promise(() => {}));

      render(
        <BatchUpdateModal
          plugins={mockPlugins}
          onClose={mockOnClose}
          onComplete={mockOnComplete}
        />
      );

      fireEvent.click(screen.getByText('确认更新'));
      await waitFor(() => {
        expect(screen.getByText('仍然关闭')).toBeInTheDocument();
      });

      fireEvent.click(screen.getByText('仍然关闭'));
      await waitFor(() => {
        expect(screen.getByText('强制关闭')).toBeInTheDocument();
      });

      fireEvent.click(screen.getByText('强制关闭'));
      expect(mockOnClose).toHaveBeenCalledTimes(1);
    });

    it('应该在更新完成后启用关闭按钮', async () => {
      const { pluginAPI } = await import('@/services/PluginAPIService');
      (pluginAPI.updateAllPlugins as any).mockResolvedValue(successResponse);

      render(
        <BatchUpdateModal
          plugins={mockPlugins}
          onClose={mockOnClose}
          onComplete={mockOnComplete}
        />
      );

      fireEvent.click(screen.getByText('确认更新'));

      // 等待更新完成
      await waitFor(() => {
        expect(screen.getByText('关闭')).toBeInTheDocument();
      }, { timeout: 2000 });

      // 验证关闭按钮启用
      const closeButton = screen.getByText('关闭');
      expect(closeButton).not.toBeDisabled();
    });

    it('应该在更新进行中时不响应背景点击', async () => {
      const { pluginAPI } = await import('@/services/PluginAPIService');
      (pluginAPI.updateAllPlugins as any).mockImplementation(() => new Promise(() => {}));

      render(
        <BatchUpdateModal
          plugins={mockPlugins}
          onClose={mockOnClose}
          onComplete={mockOnComplete}
        />
      );

      fireEvent.click(screen.getByText('确认更新'));

      await waitFor(() => {
        expect(screen.getByText('批量更新插件')).toBeInTheDocument();
      });

      // 点击背景遮罩：走 handleClose，更新中只会弹二次确认
      const backdrop = getProgressOverlay();
      expect(backdrop).not.toBeNull();
      fireEvent.pointerDown(backdrop!);

      // 验证 onClose 未被调用
      expect(mockOnClose).not.toHaveBeenCalled();
    });

    it('应该在更新进行中时不响应 ESC 键', async () => {
      const { pluginAPI } = await import('@/services/PluginAPIService');
      (pluginAPI.updateAllPlugins as any).mockImplementation(() => new Promise(() => {}));

      render(
        <BatchUpdateModal
          plugins={mockPlugins}
          onClose={mockOnClose}
          onComplete={mockOnComplete}
        />
      );

      fireEvent.click(screen.getByText('确认更新'));

      await waitFor(() => {
        expect(screen.getByText('批量更新插件')).toBeInTheDocument();
      });

      // 按下 ESC 键（Radix 监听 document）
      fireEvent.keyDown(document, { key: 'Escape' });

      // 验证 onClose 未被调用
      expect(mockOnClose).not.toHaveBeenCalled();
    });

    it('应该在更新完成后响应背景点击', async () => {
      const { pluginAPI } = await import('@/services/PluginAPIService');
      (pluginAPI.updateAllPlugins as any).mockResolvedValue(successResponse);

      render(
        <BatchUpdateModal
          plugins={mockPlugins}
          onClose={mockOnClose}
          onComplete={mockOnComplete}
        />
      );

      fireEvent.click(screen.getByText('确认更新'));

      await waitFor(() => {
        expect(screen.getByText('关闭')).toBeInTheDocument();
      }, { timeout: 2000 });

      const backdrop = getProgressOverlay();
      expect(backdrop).not.toBeNull();
      fireEvent.pointerDown(backdrop!);

      // 验证 onClose 被调用
      await waitFor(() => {
        expect(mockOnClose).toHaveBeenCalledTimes(1);
      });
    });

    it('应该在更新完成后响应 ESC 键', async () => {
      const { pluginAPI } = await import('@/services/PluginAPIService');
      (pluginAPI.updateAllPlugins as any).mockResolvedValue(successResponse);

      render(
        <BatchUpdateModal
          plugins={mockPlugins}
          onClose={mockOnClose}
          onComplete={mockOnComplete}
        />
      );

      fireEvent.click(screen.getByText('确认更新'));

      await waitFor(() => {
        expect(screen.getByText('关闭')).toBeInTheDocument();
      }, { timeout: 2000 });

      fireEvent.keyDown(document, { key: 'Escape' });

      // 验证 onClose 被调用
      await waitFor(() => {
        expect(mockOnClose).toHaveBeenCalledTimes(1);
      });
    });

    it('应该在更新失败后允许关闭', async () => {
      const { pluginAPI } = await import('@/services/PluginAPIService');
      
      // Mock API 返回失败
      (pluginAPI.updateAllPlugins as any).mockResolvedValue({
        success: false,
        error: '批量更新失败',
      });

      render(
        <BatchUpdateModal
          plugins={mockPlugins}
          onClose={mockOnClose}
          onComplete={mockOnComplete}
        />
      );

      fireEvent.click(screen.getByText('确认更新'));

      // 等待错误显示
      await waitFor(() => {
        expect(screen.getAllByText('批量更新失败').length).toBeGreaterThan(0);
      }, { timeout: 2000 });

      // 验证关闭按钮启用
      const closeButton = screen.getByText('关闭');
      expect(closeButton).not.toBeDisabled();

      // 点击关闭按钮
      fireEvent.click(closeButton);

      // 验证 onClose 被调用
      expect(mockOnClose).toHaveBeenCalledTimes(1);
    });
  });

  describe('错误处理测试', () => {
    it('应该显示全局错误提示', async () => {
      const { pluginAPI } = await import('@/services/PluginAPIService');
      
      // Mock API 返回失败
      (pluginAPI.updateAllPlugins as any).mockResolvedValue({
        success: false,
        error: '网络连接失败',
      });

      render(
        <BatchUpdateModal
          plugins={mockPlugins}
          onClose={mockOnClose}
          onComplete={mockOnComplete}
        />
      );

      fireEvent.click(screen.getByText('确认更新'));

      // 等待错误显示
      await waitFor(() => {
        expect(screen.getAllByText('批量更新失败').length).toBeGreaterThan(0);
        expect(screen.getAllByText('网络连接失败').length).toBeGreaterThan(0);
      }, { timeout: 2000 });
    });
  });
});
