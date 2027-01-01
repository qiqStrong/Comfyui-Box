/* eslint-disable no-restricted-syntax */
/**
 * 插件管理集成测试
 *
 * 测试完整的插件管理流程（真实 usePlugins hook + 真实 PluginList / PluginRow / PluginSearchBar，
 * 只 mock 外部 API 与重量级子卡片）
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, cleanup } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PluginList } from '../PluginList';
import { pluginAPI } from '@/services/PluginAPIService';
import type { PluginInfo } from '@/types/plugin';

// Mock pluginAPI（必须显式给出工厂：PluginList 挂载即调用 getPluginCategories / getAllPluginNotes，
// 任务队列 hook 还会轮询 getPluginTasks；automock 返回 undefined 会直接抛错）
vi.mock('@/services/PluginAPIService', () => ({
  pluginAPI: {
    getPlugins: vi.fn(),
    refreshPlugins: vi.fn(),
    refreshPluginGitInfo: vi.fn(),
    getRefreshProgress: vi.fn(),
    cancelBackgroundUpdate: vi.fn(),
    getPluginCategories: vi.fn(),
    getAllPluginNotes: vi.fn(),
    getPluginTasks: vi.fn(),
    cancelPluginTask: vi.fn(),
    openLogFile: vi.fn(),
    openPluginFolder: vi.fn(),
    savePluginNote: vi.fn(),
    uninstallPlugin: vi.fn(),
    togglePluginEnabled: vi.fn(),
    setPluginRemoteUrl: vi.fn(),
  },
}));

// Mock 子组件
vi.mock('../DependencyCard', () => ({
  DependencyCard: ({ pluginName, onClose }: any) => (
    <div data-testid="dependency-card">
      <span>依赖卡片: {pluginName}</span>
      <button onClick={onClose}>关闭</button>
    </div>
  ),
}));

vi.mock('../UpdateCard', () => ({
  UpdateCard: ({ plugin, onClose, onUpdateComplete }: any) => (
    <div data-testid="update-card">
      <span>更新卡片: {plugin.name}</span>
      {/* 必须显式包一层：直接 onClick={onUpdateComplete} 会把 MouseEvent 当成 updatedPlugin 传进去 */}
      <button
        onClick={() =>
          onUpdateComplete({ ...plugin, has_update: false, behind_commits: 0 })
        }
      >
        完成更新
      </button>
      <button onClick={onClose}>取消</button>
    </div>
  ),
}));

vi.mock('../BatchUpdateModal', () => ({
  BatchUpdateModal: ({ plugins, onClose, onComplete }: any) => (
    <div data-testid="batch-update-modal">
      <span>批量更新: {plugins.length} 个插件</span>
      {/* onComplete 必须带上更新后的插件列表，PluginList 会对入参做 forEach */}
      <button onClick={() => { onComplete(plugins); onClose(); }}>完成</button>
    </div>
  ),
}));

describe('插件管理集成测试', () => {
  const mockPlugins: PluginInfo[] = [
    {
      name: 'plugin-1',
      path: '/path/to/plugin-1',
      is_git_repo: true,
      git_url: 'https://github.com/test/plugin-1.git',
      branch: 'main',
      default_branch: 'main',
      commit_hash: 'abc1234',
      commit_date: '2024-01-10T10:00:00Z',
      has_update: false,
      behind_commits: 0,
      dependency_updated: false,
      dependency_viewed: true,
    },
    {
      name: 'plugin-2',
      path: '/path/to/plugin-2',
      is_git_repo: true,
      git_url: 'https://github.com/test/plugin-2.git',
      branch: 'main',
      default_branch: 'main',
      commit_hash: 'def5678',
      commit_date: '2024-01-12T15:00:00Z',
      has_update: true,
      behind_commits: 2,
      dependency_updated: true,
      dependency_viewed: false,
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();

    // 默认 Mock
    vi.mocked(pluginAPI.getPlugins).mockResolvedValue({
      success: true,
      plugins: mockPlugins,
      from_cache: true,
    } as any);
    vi.mocked(pluginAPI.refreshPlugins).mockResolvedValue({
      success: true,
      plugins: mockPlugins,
      background_updating: false,
    } as any);
    vi.mocked(pluginAPI.refreshPluginGitInfo).mockResolvedValue({ success: true } as any);
    vi.mocked(pluginAPI.getRefreshProgress).mockResolvedValue({
      success: true,
      is_updating: false,
    } as any);
    vi.mocked(pluginAPI.cancelBackgroundUpdate).mockResolvedValue({ success: true } as any);
    vi.mocked(pluginAPI.getPluginCategories).mockResolvedValue({
      success: true,
      categories: [],
    } as any);
    vi.mocked(pluginAPI.getAllPluginNotes).mockResolvedValue({
      success: true,
      notes: {},
    } as any);
    vi.mocked(pluginAPI.getPluginTasks).mockResolvedValue({
      success: true,
      tasks: [],
      running: 0,
      queued: 0,
      max_workers: 0,
    } as any);
    vi.mocked(pluginAPI.cancelPluginTask).mockResolvedValue({ success: true } as any);
    vi.mocked(pluginAPI.openLogFile).mockResolvedValue({ success: true } as any);
    vi.mocked(pluginAPI.openPluginFolder).mockResolvedValue({ success: true } as any);
    vi.mocked(pluginAPI.savePluginNote).mockResolvedValue({ success: true } as any);
    vi.mocked(pluginAPI.uninstallPlugin).mockResolvedValue({ success: true } as any);
    vi.mocked(pluginAPI.togglePluginEnabled).mockResolvedValue({ success: true } as any);
    vi.mocked(pluginAPI.setPluginRemoteUrl).mockResolvedValue({ success: true } as any);
  });

  afterEach(() => {
    cleanup();
  });

  /**
   * 集成测试 1: 搜索 → 查看依赖 → 关闭依赖卡片流程
   */
  it('应该完成搜索、查看依赖、关闭依赖卡片的完整流程', async () => {
    const user = userEvent.setup();

    render(<PluginList environmentId="test-env" />);

    // 等待插件列表加载
    await waitFor(() => {
      expect(screen.getByText('plugin-1')).toBeInTheDocument();
      expect(screen.getByText('plugin-2')).toBeInTheDocument();
    });

    // 步骤 1: 搜索插件（PluginSearchBar 有 300ms 防抖）
    const searchInput = screen.getByPlaceholderText('搜索插件...');
    await user.type(searchInput, 'plugin-2');

    // 等待搜索结果
    await waitFor(() => {
      expect(screen.getByText('plugin-2')).toBeInTheDocument();
      expect(screen.queryByText('plugin-1')).not.toBeInTheDocument();
    });

    // 步骤 2: 点击查看依赖（按钮文案来自 plugin.row.dependencies = "依赖"）
    // 打开前应存在依赖更新徽章（DependencyBadge 渲染 animate-ping 的 AlertCircle 图标）
    expect(document.querySelector('.animate-ping')).not.toBeNull();

    const dependencyButton = screen.getByText('依赖');
    await user.click(dependencyButton);

    // 验证依赖卡片显示
    await waitFor(() => {
      expect(screen.getByTestId('dependency-card')).toBeInTheDocument();
      expect(screen.getByText('依赖卡片: plugin-2')).toBeInTheDocument();
    });

    // 步骤 3: 关闭依赖卡片
    const closeButton = screen.getByText('关闭');
    await user.click(closeButton);

    // 验证卡片关闭
    await waitFor(() => {
      expect(screen.queryByTestId('dependency-card')).not.toBeInTheDocument();
    });

    // 关闭依赖卡片后应把 dependency_updated / dependency_viewed 复位（徽章消失）
    await waitFor(() => {
      expect(document.querySelector('.animate-ping')).toBeNull();
    });
  });

  /**
   * 集成测试 2: 更新 → 关闭更新卡片流程
   */
  it('应该完成更新、关闭更新卡片的完整流程', async () => {
    const user = userEvent.setup();

    render(<PluginList environmentId="test-env" />);

    // 等待插件列表加载
    await waitFor(() => {
      expect(screen.getByText('plugin-2')).toBeInTheDocument();
    });

    // 步骤 1: 点击更新按钮（plugin.row.update = "更新"）
    const updateButton = screen.getByText('更新');
    await user.click(updateButton);

    // 验证更新卡片显示
    await waitFor(() => {
      expect(screen.getByTestId('update-card')).toBeInTheDocument();
      expect(screen.getByText('更新卡片: plugin-2')).toBeInTheDocument();
    });

    // 步骤 2: 完成更新
    const completeButton = screen.getByText('完成更新');
    await user.click(completeButton);

    // 验证更新卡片关闭
    await waitFor(() => {
      expect(screen.queryByTestId('update-card')).not.toBeInTheDocument();
    });

    // 局部更新生效：plugin-2 的"更新"按钮应变为"切换"（plugin-1 本来就是"切换"）
    await waitFor(() => {
      expect(screen.queryByText('更新')).not.toBeInTheDocument();
      expect(screen.getAllByText('切换')).toHaveLength(2);
    });
  });

  /**
   * 集成测试 3: 批量更新流程
   */
  it('应该完成批量更新的完整流程', async () => {
    const user = userEvent.setup();

    // Mock 有更新的插件
    const pluginsWithUpdate = mockPlugins.map(p => ({ ...p, has_update: true }));
    vi.mocked(pluginAPI.getPlugins).mockResolvedValue({
      success: true,
      plugins: pluginsWithUpdate,
      from_cache: true,
    } as any);

    render(<PluginList environmentId="test-env" />);

    // 等待插件列表加载
    await waitFor(() => {
      expect(screen.getByText('plugin-1')).toBeInTheDocument();
    });

    // 步骤 1: 点击一键更新按钮（文案为 "一键更新 {count} 个"）
    const batchUpdateButton = screen.getByText(/一键更新/);
    await user.click(batchUpdateButton);

    // 验证批量更新模态窗口显示
    await waitFor(() => {
      expect(screen.getByTestId('batch-update-modal')).toBeInTheDocument();
      expect(screen.getByText(/批量更新: 2 个插件/)).toBeInTheDocument();
    });

    // 步骤 2: 完成批量更新
    const completeButton = screen.getByText('完成');
    await user.click(completeButton);

    // 验证模态窗口关闭
    await waitFor(() => {
      expect(screen.queryByTestId('batch-update-modal')).not.toBeInTheDocument();
    });
  });

  /**
   * 集成测试 4: 筛选可更新插件后，列表只保留有更新的插件
   */
  it('应该支持仅显示可更新的插件', async () => {
    const user = userEvent.setup();

    render(<PluginList environmentId="test-env" />);

    await waitFor(() => {
      expect(screen.getByText('plugin-1')).toBeInTheDocument();
      expect(screen.getByText('plugin-2')).toBeInTheDocument();
    });

    // 点击"可更新"筛选按钮（plugin.filter.updates = "可更新"）
    await user.click(screen.getByText('可更新'));

    await waitFor(() => {
      expect(screen.queryByText('plugin-1')).not.toBeInTheDocument();
      expect(screen.getByText('plugin-2')).toBeInTheDocument();
    });
  });
});
