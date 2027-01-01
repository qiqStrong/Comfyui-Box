/**
 * PluginSearchBar 组件单元测试
 *
 * 测试搜索输入、防抖回调与工具栏按钮。
 *
 * 注意：组件已重构——刷新按钮为纯图标（靠 title 定位），
 * 一键更新文案带数量且 updateCount 为 0 时禁用，
 * 「结果数量」与「空结果提示」已移出本组件。
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { PluginSearchBar } from '../PluginSearchBar';

describe('PluginSearchBar 组件', () => {
  // Mock 回调函数
  const mockOnSearch = vi.fn();
  const mockOnRefresh = vi.fn();
  const mockOnUpdateAll = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    // 使用真实定时器以便测试防抖
    vi.useRealTimers();
  });

  describe('基本渲染', () => {
    it('应该渲染搜索输入框', () => {
      render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
        />
      );

      const input = screen.getByPlaceholderText('搜索插件...');
      expect(input).toBeInTheDocument();
    });

    it('应该渲染刷新按钮', () => {
      render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
        />
      );

      // 刷新按钮是纯图标按钮，靠 title 定位
      const refreshButton = screen.getByTitle('刷新');
      expect(refreshButton).toBeInTheDocument();
    });

    it('应该渲染一键更新按钮并显示待更新数量', () => {
      render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
          updateCount={3}
        />
      );

      expect(screen.getByText('一键更新 3 个')).toBeInTheDocument();
    });
  });

  describe('搜索输入和回调', () => {
    it('应该在输入时更新输入框的值', () => {
      render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
        />
      );

      const input = screen.getByPlaceholderText('搜索插件...') as HTMLInputElement;
      fireEvent.change(input, { target: { value: 'manager' } });

      expect(input.value).toBe('manager');
    });

    it('应该在输入后触发搜索回调（防抖 300ms）', async () => {
      render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
        />
      );

      // 等待初始渲染时的空字符串搜索
      await waitFor(() => expect(mockOnSearch).toHaveBeenCalledWith(''), {
        timeout: 500,
      });

      // 清除之前的调用记录
      mockOnSearch.mockClear();

      const input = screen.getByPlaceholderText('搜索插件...');
      fireEvent.change(input, { target: { value: 'manager' } });

      // 立即检查，不应该调用
      expect(mockOnSearch).not.toHaveBeenCalled();

      // 等待防抖时间（300ms）
      await waitFor(
        () => {
          expect(mockOnSearch).toHaveBeenCalledWith('manager');
        },
        { timeout: 500 }
      );
    });

    it('应该在快速输入时只触发一次搜索回调', async () => {
      render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
        />
      );

      // 等待初始渲染时的空字符串搜索
      await waitFor(() => expect(mockOnSearch).toHaveBeenCalledWith(''), {
        timeout: 500,
      });

      // 清除之前的调用记录
      mockOnSearch.mockClear();

      const input = screen.getByPlaceholderText('搜索插件...');

      // 快速输入多次
      fireEvent.change(input, { target: { value: 'm' } });
      fireEvent.change(input, { target: { value: 'ma' } });
      fireEvent.change(input, { target: { value: 'man' } });
      fireEvent.change(input, { target: { value: 'manager' } });

      // 等待防抖时间
      await waitFor(
        () => {
          expect(mockOnSearch).toHaveBeenCalledTimes(1);
          expect(mockOnSearch).toHaveBeenCalledWith('manager');
        },
        { timeout: 500 }
      );
    });

    it('应该在清空输入时触发空字符串搜索', async () => {
      render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
        />
      );

      const input = screen.getByPlaceholderText('搜索插件...');

      // 先输入
      fireEvent.change(input, { target: { value: 'manager' } });
      await waitFor(() => expect(mockOnSearch).toHaveBeenCalledWith('manager'), {
        timeout: 500,
      });

      // 清空输入
      mockOnSearch.mockClear();
      fireEvent.change(input, { target: { value: '' } });

      await waitFor(() => expect(mockOnSearch).toHaveBeenCalledWith(''), {
        timeout: 500,
      });
    });

    it('应该支持中文输入', async () => {
      render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
        />
      );

      const input = screen.getByPlaceholderText('搜索插件...');
      fireEvent.change(input, { target: { value: '管理器' } });

      await waitFor(() => expect(mockOnSearch).toHaveBeenCalledWith('管理器'), {
        timeout: 500,
      });
    });
  });

  describe('按钮交互', () => {
    it('应该在点击刷新按钮时调用回调', () => {
      render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
        />
      );

      fireEvent.click(screen.getByTitle('刷新'));

      expect(mockOnRefresh).toHaveBeenCalledTimes(1);
    });

    it('应该在点击一键更新按钮时调用回调', () => {
      render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
          updateCount={2}
        />
      );

      fireEvent.click(screen.getByText('一键更新 2 个'));

      expect(mockOnUpdateAll).toHaveBeenCalledTimes(1);
    });

    it('应该在没有可更新插件时禁用一键更新按钮', () => {
      render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
          updateCount={0}
        />
      );

      expect(screen.getByText('一键更新 0 个').closest('button')).toBeDisabled();
    });

    it('应该在加载状态时禁用刷新按钮', () => {
      render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
          loading={true}
        />
      );

      expect(screen.getByTitle('刷新')).toBeDisabled();
    });

    it('应该在加载状态时禁用一键更新按钮', () => {
      render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
          loading={true}
          updateCount={2}
        />
      );

      expect(screen.getByText('一键更新 2 个').closest('button')).toBeDisabled();
    });

    it('应该在加载状态时显示刷新图标动画', () => {
      const { container } = render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
          loading={true}
        />
      );

      // 查找带有 animate-spin 类的元素
      const spinningIcon = container.querySelector('.animate-spin');
      expect(spinningIcon).toBeInTheDocument();
    });

    it('应该在非加载状态时不显示刷新图标动画', () => {
      const { container } = render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
          loading={false}
        />
      );

      // 不应该有 animate-spin 类
      const spinningIcon = container.querySelector('.animate-spin');
      expect(spinningIcon).not.toBeInTheDocument();
    });
  });

  describe('边界情况', () => {
    it('应该处理非常长的搜索关键词', async () => {
      render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
        />
      );

      const longKeyword = 'a'.repeat(1000);
      const input = screen.getByPlaceholderText('搜索插件...');
      fireEvent.change(input, { target: { value: longKeyword } });

      await waitFor(() => expect(mockOnSearch).toHaveBeenCalledWith(longKeyword), {
        timeout: 500,
      });
    });

    it('应该处理特殊字符', async () => {
      render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
        />
      );

      const specialChars = '!@#$%^&*()_+-=[]{}|;:,.<>?';
      const input = screen.getByPlaceholderText('搜索插件...');
      fireEvent.change(input, { target: { value: specialChars } });

      await waitFor(() => expect(mockOnSearch).toHaveBeenCalledWith(specialChars), {
        timeout: 500,
      });
    });
  });

  describe('组件卸载', () => {
    it('应该在组件卸载时清理防抖定时器', async () => {
      const { unmount } = render(
        <PluginSearchBar
          onSearch={mockOnSearch}
          onRefresh={mockOnRefresh}
          onUpdateAll={mockOnUpdateAll}
        />
      );

      // 等待初始渲染时的空字符串搜索
      await waitFor(() => expect(mockOnSearch).toHaveBeenCalledWith(''), {
        timeout: 500,
      });

      // 清除之前的调用记录
      mockOnSearch.mockClear();

      const input = screen.getByPlaceholderText('搜索插件...');
      fireEvent.change(input, { target: { value: 'manager' } });

      // 立即卸载组件
      unmount();

      // 等待防抖时间
      await new Promise((resolve) => setTimeout(resolve, 400));

      // 不应该调用搜索回调
      expect(mockOnSearch).not.toHaveBeenCalled();
    });
  });
});
