/* eslint-disable no-restricted-syntax */
/**
 * PluginReadmeDialog 测试
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { PluginReadmeDialog } from '../PluginReadmeDialog';

const mockGetPluginReadme = vi.fn();
const mockOpenPluginFolder = vi.fn();

vi.mock('@/services/PluginAPIService', () => ({
  pluginAPI: {
    getPluginReadme: (...args: unknown[]) => mockGetPluginReadme(...args),
    openPluginFolder: (...args: unknown[]) => mockOpenPluginFolder(...args),
  },
}));

describe('PluginReadmeDialog', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('打开后加载 README 并展示文件名与正文', async () => {
    mockGetPluginReadme.mockResolvedValue({
      success: true,
      name: 'demo',
      file_name: 'README.zh-CN.md',
      content: '# 标题\n\n这是说明正文',
      truncated: false,
    });
    render(<PluginReadmeDialog pluginName="demo" open onOpenChange={vi.fn()} />);
    await waitFor(() => {
      expect(screen.getByText('这是说明正文')).toBeTruthy();
    });
    expect(screen.getByText('README.zh-CN.md')).toBeTruthy();
    expect(mockGetPluginReadme).toHaveBeenCalledWith('demo', 'zh');
  });

  it('加载失败时展示错误信息', async () => {
    mockGetPluginReadme.mockResolvedValue({ success: false, error: '该插件没有提供 README 文档' });
    render(<PluginReadmeDialog pluginName="demo" open onOpenChange={vi.fn()} />);
    await waitFor(() => {
      expect(screen.getByText('该插件没有提供 README 文档')).toBeTruthy();
    });
  });

  it('点击打开文件夹调用桥接接口', async () => {
    mockGetPluginReadme.mockResolvedValue({ success: true, file_name: 'README.md', content: 'hi' });
    mockOpenPluginFolder.mockResolvedValue({ success: true });
    render(<PluginReadmeDialog pluginName="demo" open onOpenChange={vi.fn()} />);
    fireEvent.click(await screen.findByText('打开文件夹'));
    expect(mockOpenPluginFolder).toHaveBeenCalledWith('demo');
  });
});
