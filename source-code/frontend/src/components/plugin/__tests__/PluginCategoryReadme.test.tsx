/* eslint-disable no-restricted-syntax */
/**
 * 插件分类徽章、简介与 README 阅读弹框测试
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { PluginRow } from '../PluginRow';
import { PluginReadmeDialog } from '../PluginReadmeDialog';
import { pluginAPI } from '@/services/PluginAPIService';
import type { PluginInfo } from '@/types/plugin';

const mockGetPluginReadme = vi.fn();
const mockOpenPluginFolder = vi.fn();

vi.mock('@/services/PluginAPIService', () => ({
  pluginAPI: {
    openPluginFolder: (...args: unknown[]) => mockOpenPluginFolder(...args),
    uninstallPlugin: vi.fn(),
    getPluginReadme: (...args: unknown[]) => mockGetPluginReadme(...args),
    savePluginNote: vi.fn(),
    togglePluginEnabled: vi.fn(),
    setPluginRemoteUrl: vi.fn(),
  },
}));

vi.mock('@/hooks/useToast', () => ({
  useToast: () => ({ success: vi.fn(), error: vi.fn() }),
}));

vi.mock('../PluginReadmeDialog', () => ({
  PluginReadmeDialog: ({ pluginName, open }: { pluginName: string; open: boolean }) =>
    open ? <div data-testid="readme-dialog">README:{pluginName}</div> : null,
}));

vi.mock('../DependencyBadge', () => ({ DependencyBadge: () => null }));

const basePlugin: PluginInfo = {
  name: 'comfyui-demo.disabled',
  path: 'custom_nodes/comfyui-demo.disabled',
  is_git_repo: true,
  git_url: 'https://github.com/owner/demo',
  branch: 'main',
  default_branch: 'main',
  commit_hash: 'abc1234',
  commit_date: '2026-01-01T00:00:00',
  has_update: false,
  behind_commits: 0,
  dependency_updated: false,
  dependency_viewed: false,
  install_date: '2026-01-01T00:00:00',
  has_readme: true,
  category: 'video',
  category_name: '视频生成与处理',
  tags: ['视频生成'],
  summary: 'MiniMax H3 视频生成节点集',
};

const renderRow = (plugin: PluginInfo) =>
  render(
    <PluginRow
      plugin={plugin}
      onRefresh={vi.fn()}
      onUpdate={vi.fn()}
      onRemove={vi.fn()}
      onRetrySingle={vi.fn()}
    />
  );

describe('PluginRow 分类与 README 入口', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('展示分类徽章与简介', () => {
    renderRow(basePlugin);
    expect(screen.getByText('视频生成与处理')).toBeTruthy();
    expect(screen.getByText('MiniMax H3 视频生成节点集')).toBeTruthy();
  });

  it('有 README 时按钮可点击并打开阅读弹框', () => {
    renderRow(basePlugin);
    const button = screen.getByLabelText('查看 README 文档');
    expect(button).not.toBeDisabled();
    fireEvent.click(button);
    expect(screen.getByTestId('readme-dialog').textContent).toContain('comfyui-demo.disabled');
  });

  it('没有 README 时按钮置灰且不可点击', () => {
    renderRow({ ...basePlugin, has_readme: false });
    const button = screen.getByLabelText('查看 README 文档');
    expect(button).toBeDisabled();
    fireEvent.click(button);
    expect(screen.queryByTestId('readme-dialog')).toBeNull();
  });

  it('未分类插件使用弱化徽章文案', () => {
    renderRow({ ...basePlugin, category: 'uncategorized', category_name: '未分类', summary: '' });
    expect(screen.getByText('未分类')).toBeTruthy();
  });
});
