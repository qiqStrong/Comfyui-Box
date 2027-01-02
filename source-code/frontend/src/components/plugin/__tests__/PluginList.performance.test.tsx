/**
 * PluginList 性能测试
 *
 * 覆盖：大列表渲染开销、缓存优先加载、搜索过滤后的重渲染开销、边界数量。
 *
 * 说明（与实现现状对齐）：
 * - `PluginList.tsx` 用 react-window 的 `List` + `useDynamicRowHeight` 做虚拟滚动，
 *   列表区只渲染可视区（外加 overscan）的行，DOM 行数由容器高度决定，与插件总数无关。
 * - jsdom 里 `ResizeObserver` 是 `src/test/setup.ts` 里的空实现，容器量不到高度，
 *   react-window 会退回到 `defaultHeight`（800px）与 `defaultRowHeight`（77px），
 *   因此这里的可视行数是一个**确定值**，可以精确断言。
 * - 缓存优先加载（`loadPlugins(true)`）由 `usePlugins` hook 内部完成，
 *   `PluginList` 只负责把 `environmentId` 透传给 hook，因此这里断言透传 + 首屏同步渲染。
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { PluginList } from '../PluginList';
import * as usePluginsModule from '@/hooks/usePlugins';
import type { UsePluginsReturn } from '@/hooks/usePlugins';
import type { PluginInfo } from '@/types/plugin';

// Mock usePlugins Hook
vi.mock('@/hooks/usePlugins');

// PluginList 内部还会调用 pluginAPI（分类 / 备注 / 任务队列），
// 不 mock 会走开发分支的 Mock 服务并带人为延时。
vi.mock('@/services/PluginAPIService', () => ({
  pluginAPI: {
    getPlugins: vi.fn().mockResolvedValue({ success: true, plugins: [], from_cache: true }),
    refreshPlugins: vi.fn().mockResolvedValue({ success: true, plugins: [] }),
    refreshPluginGitInfo: vi.fn().mockResolvedValue({ success: true }),
    getRefreshProgress: vi.fn().mockResolvedValue({ success: true, is_updating: false }),
    cancelBackgroundUpdate: vi.fn().mockResolvedValue({ success: true }),
    getPluginCategories: vi.fn().mockResolvedValue({ success: true, categories: [] }),
    getAllPluginNotes: vi.fn().mockResolvedValue({ success: true, notes: {} }),
    getPluginTasks: vi.fn().mockResolvedValue({
      success: true,
      tasks: [],
      running: 0,
      queued: 0,
      max_workers: 0,
    }),
    cancelPluginTask: vi.fn().mockResolvedValue({ success: true }),
    openLogFile: vi.fn().mockResolvedValue({ success: true }),
    openPluginFolder: vi.fn().mockResolvedValue({ success: true }),
    savePluginNote: vi.fn().mockResolvedValue({ success: true }),
    uninstallPlugin: vi.fn().mockResolvedValue({ success: true }),
    togglePluginEnabled: vi.fn().mockResolvedValue({ success: true }),
    setPluginRemoteUrl: vi.fn().mockResolvedValue({ success: true }),
  },
}));

// Mock 子组件（只保留行数 / 名称，避免 PluginRow 内部逻辑干扰性能断言）
vi.mock('../PluginRow', () => ({
  PluginRow: ({ plugin }: { plugin: PluginInfo }) => (
    <div data-testid={`plugin-row-${plugin.name}`}>{plugin.name}</div>
  ),
}));

vi.mock('../PluginSearchBar', () => ({
  PluginSearchBar: () => <div data-testid="search-bar">Search Bar</div>,
}));

vi.mock('../BatchUpdateModal', () => ({
  BatchUpdateModal: () => <div data-testid="batch-update-modal">Batch Update Modal</div>,
}));

vi.mock('../../PluginMarketplace/InstallQueuePanel', () => ({
  InstallQueuePanel: () => <div data-testid="install-queue-panel" />,
}));

/**
 * jsdom 下 react-window 量不到容器，退回 PluginList 里的兜底值：
 * 容器 800px、行高 77px、overscanCount 2。
 * 可视行 = ceil(800 / 77) = 11 行（索引 0..10），加上 2 行 overscan = 13 行。
 */
const VISIBLE_ROW_COUNT = 13;

/**
 * 生成测试插件数据
 */
function generatePlugins(count: number): PluginInfo[] {
  return Array.from({ length: count }, (_, i) => ({
    name: `plugin-${i}`,
    path: `/path/to/plugin-${i}`,
    is_git_repo: true,
    git_url: `https://github.com/user/plugin-${i}`,
    branch: 'main',
    default_branch: 'main',
    commit_hash: 'abc1234',
    commit_date: '2024-01-01T00:00:00Z',
    has_update: false,
    behind_commits: 0,
    dependency_updated: false,
    dependency_viewed: true,
  }));
}

const mockLoadPlugins = vi.fn();
const mockRefreshPlugins = vi.fn();
const mockSearchPlugins = vi.fn();
const mockRefreshPluginGitInfo = vi.fn();
const mockUpdatePlugin = vi.fn();
const mockRemovePlugin = vi.fn();

/**
 * 构造完整的 usePlugins 返回值（类型必须完整，否则 tsc 报错）
 */
function makeHookReturn(overrides: Partial<UsePluginsReturn> = {}): UsePluginsReturn {
  return {
    plugins: [],
    filteredPlugins: [],
    loading: false,
    refreshing: false,
    error: null,
    refreshProgress: { current: 0, total: 0, stage: '', stageName: '' },
    loadPlugins: mockLoadPlugins,
    refreshPlugins: mockRefreshPlugins,
    refreshPluginGitInfo: mockRefreshPluginGitInfo,
    searchPlugins: mockSearchPlugins,
    searchKeyword: '',
    refetch: vi.fn(),
    cancelBackgroundUpdate: vi.fn(),
    updatePlugin: mockUpdatePlugin,
    removePlugin: mockRemovePlugin,
    ...overrides,
  };
}

function renderedRowCount(): number {
  return screen.queryAllByTestId(/^plugin-row-/).length;
}

function renderedRowNames(): string[] {
  return screen
    .queryAllByTestId(/^plugin-row-/)
    .map((node) => node.getAttribute('data-testid')!.replace('plugin-row-', ''));
}

describe('PluginList - 性能测试', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    cleanup();
  });

  describe('大列表渲染', () => {
    it('少量插件（50 个）只渲染可视区行', () => {
      const plugins = generatePlugins(50);

      vi.mocked(usePluginsModule.usePlugins).mockReturnValue(
        makeHookReturn({ plugins, filteredPlugins: plugins })
      );

      render(<PluginList environmentId="test-env" />);

      expect(renderedRowCount()).toBe(VISIBLE_ROW_COUNT);
      expect(screen.getByTestId('plugin-row-plugin-0')).toBeInTheDocument();
      // 末尾行在视口之外，不应进入 DOM
      expect(screen.queryByTestId('plugin-row-plugin-49')).not.toBeInTheDocument();
    });

    it('大量插件（100 个）只渲染可视区行，且列表区可滚动', () => {
      const plugins = generatePlugins(100);

      vi.mocked(usePluginsModule.usePlugins).mockReturnValue(
        makeHookReturn({ plugins, filteredPlugins: plugins })
      );

      const { container } = render(<PluginList environmentId="test-env" />);

      expect(renderedRowCount()).toBe(VISIBLE_ROW_COUNT);
      // 虚拟列表根节点必须是可滚动容器，否则大列表会撑破布局
      const listRoot = container.querySelector('[role="list"]');
      expect(listRoot).not.toBeNull();
      expect(listRoot!.getAttribute('style')).toContain('overflow-y: auto');
    });

    it('恰好 51 个插件（阈值边界）同样只渲染可视区行', () => {
      const plugins = generatePlugins(51);

      vi.mocked(usePluginsModule.usePlugins).mockReturnValue(
        makeHookReturn({ plugins, filteredPlugins: plugins })
      );

      render(<PluginList environmentId="test-env" />);

      expect(renderedRowCount()).toBe(VISIBLE_ROW_COUNT);
      expect(screen.getByTestId('plugin-row-plugin-0')).toBeInTheDocument();
      expect(screen.queryByTestId('plugin-row-plugin-50')).not.toBeInTheDocument();
    });

    it('搜索过滤后只渲染过滤结果（100 → 30）', () => {
      const allPlugins = generatePlugins(100);
      const filteredPlugins = generatePlugins(30).map((plugin) => ({
        ...plugin,
        name: `filtered-${plugin.name}`,
      }));

      vi.mocked(usePluginsModule.usePlugins).mockReturnValue(
        makeHookReturn({
          plugins: allPlugins,
          filteredPlugins: allPlugins,
          searchKeyword: '',
        })
      );

      const { rerender } = render(<PluginList environmentId="test-env" />);
      expect(renderedRowCount()).toBe(VISIBLE_ROW_COUNT);
      expect(renderedRowNames()[0]).toBe('plugin-0');

      vi.mocked(usePluginsModule.usePlugins).mockReturnValue(
        makeHookReturn({
          plugins: allPlugins,
          filteredPlugins,
          searchKeyword: 'test',
        })
      );

      rerender(<PluginList environmentId="test-env" />);

      // 过滤结果 30 条仍多于可视行数，所以 DOM 行数不变，但内容必须全部来自过滤结果
      expect(renderedRowCount()).toBe(VISIBLE_ROW_COUNT);
      expect(renderedRowNames().every((name) => name.startsWith('filtered-'))).toBe(true);
      expect(screen.queryByTestId('plugin-row-plugin-0')).not.toBeInTheDocument();
    });

    it('过滤结果少于可视行数时，渲染行数等于过滤结果数', () => {
      const allPlugins = generatePlugins(100);
      const filteredPlugins = generatePlugins(4);

      vi.mocked(usePluginsModule.usePlugins).mockReturnValue(
        makeHookReturn({
          plugins: allPlugins,
          filteredPlugins,
          searchKeyword: 'test',
        })
      );

      render(<PluginList environmentId="test-env" />);

      expect(renderedRowCount()).toBe(4);
      expect(screen.getByTestId('plugin-row-plugin-3')).toBeInTheDocument();
    });
  });

  describe('缓存优先加载', () => {
    it('应该把 environmentId 透传给 usePlugins（缓存优先加载由 hook 负责）', () => {
      const plugins = generatePlugins(10);

      vi.mocked(usePluginsModule.usePlugins).mockReturnValue(
        makeHookReturn({ plugins, filteredPlugins: plugins })
      );

      render(<PluginList environmentId="test-env" />);

      expect(usePluginsModule.usePlugins).toHaveBeenCalledWith('test-env');
      // PluginList 自身不应在挂载时主动触发非缓存加载
      expect(mockLoadPlugins).not.toHaveBeenCalled();
    });

    it('缓存数据应该同步渲染，无需等待网络（< 500ms）', () => {
      const plugins = generatePlugins(100);

      vi.mocked(usePluginsModule.usePlugins).mockReturnValue(
        makeHookReturn({ plugins, filteredPlugins: plugins })
      );

      const startTime = performance.now();
      render(<PluginList environmentId="test-env" />);
      const renderTime = performance.now() - startTime;

      // 首屏直接来自缓存，同步即可见
      expect(renderedRowCount()).toBe(VISIBLE_ROW_COUNT);
      expect(renderTime).toBeLessThan(500);
    });
  });

  describe('性能指标', () => {
    it('大量插件（200 个）渲染耗时应该在预算内', () => {
      const plugins = generatePlugins(200);

      vi.mocked(usePluginsModule.usePlugins).mockReturnValue(
        makeHookReturn({ plugins, filteredPlugins: plugins })
      );

      const startTime = performance.now();
      render(<PluginList environmentId="test-env" />);
      const renderTime = performance.now() - startTime;

      expect(renderTime).toBeLessThan(2000);
      expect(renderedRowCount()).toBe(VISIBLE_ROW_COUNT);
    });

    it('大量插件（500 个）渲染后搜索栏仍然可用，且 DOM 行数不随总数增长', () => {
      const plugins = generatePlugins(500);

      vi.mocked(usePluginsModule.usePlugins).mockReturnValue(
        makeHookReturn({ plugins, filteredPlugins: plugins })
      );

      render(<PluginList environmentId="test-env" />);

      expect(screen.getByTestId('search-bar')).toBeInTheDocument();
      expect(renderedRowCount()).toBe(VISIBLE_ROW_COUNT);
      expect(renderedRowCount()).toBeLessThan(500 / 10);

      // 注意：实际的防抖测试在 PluginSearchBar.test.tsx 中
    });

    it('加载态应该渲染 Loading 组件而不是列表', () => {
      vi.mocked(usePluginsModule.usePlugins).mockReturnValue(
        makeHookReturn({ loading: true })
      );

      render(<PluginList environmentId="test-env" />);

      expect(renderedRowCount()).toBe(0);
      expect(screen.queryByTestId('search-bar')).not.toBeInTheDocument();
    });
  });

  describe('边界情况', () => {
    it('空插件列表应该显示"暂无插件"', () => {
      vi.mocked(usePluginsModule.usePlugins).mockReturnValue(makeHookReturn());

      render(<PluginList environmentId="test-env" />);

      expect(screen.getByText('暂无插件')).toBeInTheDocument();
    });

    it('有插件但筛选后为空时应该显示"当前筛选条件下没有匹配的插件"', () => {
      const plugins = generatePlugins(10);

      vi.mocked(usePluginsModule.usePlugins).mockReturnValue(
        makeHookReturn({ plugins, filteredPlugins: [], searchKeyword: 'zzz' })
      );

      render(<PluginList environmentId="test-env" />);

      expect(screen.getByText('当前筛选条件下没有匹配的插件')).toBeInTheDocument();
    });

    it('错误态应该显示错误信息与重试按钮，且不渲染列表', () => {
      vi.mocked(usePluginsModule.usePlugins).mockReturnValue(
        makeHookReturn({ error: '加载插件列表失败' })
      );

      render(<PluginList environmentId="test-env" />);

      expect(screen.getByText('加载插件列表失败')).toBeInTheDocument();
      expect(renderedRowCount()).toBe(0);
    });
  });
});
