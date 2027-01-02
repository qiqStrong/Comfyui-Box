/* eslint-disable no-restricted-syntax */
/**
 * BatchUpdateModal 组件属性测试
 * 
 * 使用 fast-check 进行基于属性的测试
 * 验证批量更新模态窗口在各种输入下的正确性
 * 
 * 验证需求: 7.6
 * 
 * 说明：
 * 1. 组件首屏渲染的是 ConfirmUpdateDialog（确认批量更新），必须点击「确认更新」
 *    才会进入进度对话框并发起 updateAllPlugins 调用。
 * 2. fast-check 的 numRuns 次迭代发生在同一个 vitest 测试内，describe 级
 *    beforeEach/afterEach 只触发一次，因此每次迭代必须自行 unmount + cleanup，
 *    否则 Radix portal 会堆叠在 document.body 上导致查询命中错误节点。
 */

import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent, cleanup, waitFor } from '@testing-library/react';
import fc from 'fast-check';
import { BatchUpdateModal } from '../BatchUpdateModal';
import type { PluginInfo } from '@/types/plugin';

// Mock pluginAPI（仅保留同步回退接口 updateAllPlugins）
vi.mock('@/services/PluginAPIService', () => ({
  pluginAPI: {
    updateAllPlugins: vi.fn(),
  },
}));

// Mock useSettingsStore，避免真实 store 的副作用
vi.mock('@/stores/useSettingsStore', () => ({
  useSettingsStore: () => ({
    systemSettings: {
      gitConcurrency: 10,
    },
  }),
}));

// 导入 mock 后的 API
import { pluginAPI } from '@/services/PluginAPIService';

/**
 * fast-check 生成器：插件对象（用于批量更新）
 */
const pluginForUpdateArbitrary = fc.record<PluginInfo>({
  name: fc.stringMatching(/^[a-zA-Z][a-zA-Z0-9_-]{1,49}$/).map(n => `plugin-${n}`),
  path: fc.string({ minLength: 1, maxLength: 100 }),
  is_git_repo: fc.constant(true),
  git_url: fc.webUrl(),
  branch: fc.constantFrom('main', 'master', 'dev'),
  default_branch: fc.constantFrom('main', 'master'),
  commit_hash: fc.array(
    fc.constantFrom('0', '1', '2', '3', '4', '5', '6', '7', '8', '9', 'a', 'b', 'c', 'd', 'e', 'f'),
    { minLength: 7, maxLength: 7 }
  ).map(arr => arr.join('')),
  commit_date: fc.integer({ 
    min: new Date('2020-01-01').getTime(), 
    max: new Date('2025-12-31').getTime() 
  }).map(timestamp => new Date(timestamp).toISOString()),
  has_update: fc.constant(true), // 批量更新的插件都有更新
  behind_commits: fc.integer({ min: 1, max: 100 }),
  dependency_updated: fc.boolean(),
  dependency_viewed: fc.boolean(),
  install_date: fc.constant(null),
});

/**
 * fast-check 生成器：has_update 可真可假的插件对象
 */
const anyPluginArbitrary = fc.record<PluginInfo>({
  name: fc.stringMatching(/^[a-zA-Z][a-zA-Z0-9_-]{1,49}$/).map(n => `plugin-${n}`),
  path: fc.string({ minLength: 1, maxLength: 100 }),
  is_git_repo: fc.constant(true),
  git_url: fc.webUrl(),
  branch: fc.constantFrom('main', 'master', 'dev'),
  default_branch: fc.constantFrom('main', 'master'),
  commit_hash: fc.array(
    fc.constantFrom('0', '1', '2', '3', '4', '5', '6', '7', '8', '9', 'a', 'b', 'c', 'd', 'e', 'f'),
    { minLength: 7, maxLength: 7 }
  ).map(arr => arr.join('')),
  commit_date: fc.integer({ 
    min: new Date('2020-01-01').getTime(), 
    max: new Date('2025-12-31').getTime() 
  }).map(timestamp => new Date(timestamp).toISOString()),
  has_update: fc.boolean(),
  behind_commits: fc.integer({ min: 0, max: 100 }),
  dependency_updated: fc.boolean(),
  dependency_viewed: fc.boolean(),
  install_date: fc.constant(null),
});

/** 按 name 去重，避免 queryByText 命中多个节点 */
const dedupeByName = <T extends { name: string }>(list: T[]): T[] => {
  const seen = new Set<string>();
  return list.filter(item => {
    if (seen.has(item.name)) return false;
    seen.add(item.name);
    return true;
  });
};

/** 进度对话框的遮罩通过 Radix portal 挂到 document.body */
const getProgressOverlay = () =>
  document.querySelector('[class*="bg-black/50"]') as HTMLElement | null;

/** 摘要区域（总数 / 成功 / 失败 / 依赖变化） */
const getSummarySection = () => document.querySelector('.grid.grid-cols-4');

const buildResults = (plugins: PluginInfo[], successOf: (index: number) => boolean) =>
  plugins.map((plugin, index) => ({
    plugin_name: plugin.name,
    success: successOf(index),
    message: successOf(index) ? '更新成功' : '更新失败',
    dependency_changed: false,
    new_dependencies: [],
    dependencies_installed: 0,
  }));

describe('BatchUpdateModal 属性测试', () => {
  /**
   * 属性 9: 批量更新模态窗口阻塞
   * 
   * 对于任意批量更新过程，在所有插件更新完成之前（completed = false），
   * 关闭操作必须先经过二次确认，不能直接关闭模态窗口
   * 
   * **Validates: Requirements 7.6**
   */
  describe('属性 9: 批量更新模态窗口阻塞', () => {
    it('在更新未完成时，关闭操作必须经过二次确认', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成 1-10 个待更新的插件
          fc.array(pluginForUpdateArbitrary, { minLength: 1, maxLength: 10 }),
          async (rawPlugins) => {
            const plugins = dedupeByName(rawPlugins);
            if (plugins.length === 0) return true;

            // Mock API 永不 resolve，模拟更新进行中
            vi.mocked(pluginAPI.updateAllPlugins).mockImplementation(
              () => new Promise(() => {})
            );

            const onClose = vi.fn();
            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={onClose}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('批量更新插件')).not.toBeNull();
              });

              // 更新中：按钮文案为「仍然关闭」且未被禁用（改为二次确认）
              const closeButtons = screen.queryAllByText('仍然关闭');
              expect(closeButtons.length).toBeGreaterThan(0);
              closeButtons.forEach(button => {
                expect(button).not.toHaveAttribute('disabled');
              });

              // 不应出现完成态的「关闭」按钮
              expect(screen.queryByText('关闭')).toBeNull();

              // 应该显示「正在更新插件...」提示
              expect(screen.queryByText('正在更新插件...')).not.toBeNull();

              // 点击关闭 → 弹二次确认，onClose 不被调用
              fireEvent.click(closeButtons[0]);
              await waitFor(() => {
                expect(screen.queryByText('更新进行中')).not.toBeNull();
              });
              expect(onClose).not.toHaveBeenCalled();

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('在更新完成后，关闭按钮应该被启用', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成 1-10 个待更新的插件
          fc.array(pluginForUpdateArbitrary, { minLength: 1, maxLength: 10 }),
          // 生成更新结果（成功或失败）
          fc.boolean(),
          async (rawPlugins, allSuccess) => {
            const plugins = dedupeByName(rawPlugins);
            if (plugins.length === 0) return true;

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: buildResults(plugins, () => allSuccess),
              summary: {
                total: plugins.length,
                success: allSuccess ? plugins.length : 0,
                failed: allSuccess ? 0 : plugins.length,
                dependencies_installed: 0,
              },
            });

            const onClose = vi.fn();
            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={onClose}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              // 等待更新完成
              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 完成后：显示「关闭」按钮且未禁用
              const closeButtons = screen.queryAllByText('关闭');
              expect(closeButtons.length).toBeGreaterThan(0);
              closeButtons.forEach(button => {
                expect(button).not.toHaveAttribute('disabled');
              });

              // 不应该再显示「仍然关闭」
              expect(screen.queryByText('仍然关闭')).toBeNull();

              // 不应该显示「正在更新插件...」提示
              expect(screen.queryByText('正在更新插件...')).toBeNull();

              // 点击关闭应直接回调 onClose（无需二次确认）
              fireEvent.click(closeButtons[0]);
              expect(onClose).toHaveBeenCalledTimes(1);

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('关闭行为应该与 completed 标志严格一致', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成 1-5 个待更新的插件
          fc.array(pluginForUpdateArbitrary, { minLength: 1, maxLength: 5 }),
          // 生成是否完成的标志
          fc.boolean(),
          async (rawPlugins, shouldComplete) => {
            const plugins = dedupeByName(rawPlugins);
            if (plugins.length === 0) return true;

            if (shouldComplete) {
              vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
                success: true,
                results: buildResults(plugins, () => true),
                summary: {
                  total: plugins.length,
                  success: plugins.length,
                  failed: 0,
                  dependencies_installed: 0,
                },
              });
            } else {
              // 永不 resolve，模拟更新进行中
              vi.mocked(pluginAPI.updateAllPlugins).mockImplementation(
                () => new Promise(() => {})
              );
            }

            const onClose = vi.fn();
            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={onClose}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              if (shouldComplete) {
                await waitFor(() => {
                  expect(screen.queryByText('更新已完成')).not.toBeNull();
                });

                const closeButtons = screen.queryAllByText('关闭');
                expect(closeButtons.length).toBeGreaterThan(0);
                closeButtons.forEach(button => {
                  expect(button).not.toHaveAttribute('disabled');
                });
              } else {
                await waitFor(() => {
                  expect(screen.queryByText('批量更新插件')).not.toBeNull();
                });

                // 未完成：只有「仍然关闭」，且点击后必须二次确认
                expect(screen.queryByText('关闭')).toBeNull();
                const updatingButtons = screen.queryAllByText('仍然关闭');
                expect(updatingButtons.length).toBeGreaterThan(0);
                updatingButtons.forEach(button => {
                  expect(button).not.toHaveAttribute('disabled');
                });

                fireEvent.click(updatingButtons[0]);
                await waitFor(() => {
                  expect(screen.queryByText('更新进行中')).not.toBeNull();
                });
                expect(onClose).not.toHaveBeenCalled();
              }

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('边界情况：单个插件更新', async () => {
      await fc.assert(
        fc.asyncProperty(
          pluginForUpdateArbitrary,
          async (plugin) => {
            vi.mocked(pluginAPI.updateAllPlugins).mockImplementation(
              () => new Promise(() => {})
            );

            const { unmount } = render(
              <BatchUpdateModal
                plugins={[plugin]}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('批量更新插件')).not.toBeNull();
              });

              // 即使只有一个插件，关闭也必须二次确认
              const updatingButtons = screen.queryAllByText('仍然关闭');
              expect(updatingButtons.length).toBeGreaterThan(0);
              expect(screen.queryByText('关闭')).toBeNull();

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('边界情况：大量插件更新', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成 10-20 个插件
          fc.array(pluginForUpdateArbitrary, { minLength: 10, maxLength: 20 }),
          async (rawPlugins) => {
            const plugins = dedupeByName(rawPlugins);
            if (plugins.length === 0) return true;

            vi.mocked(pluginAPI.updateAllPlugins).mockImplementation(
              () => new Promise(() => {})
            );

            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('批量更新插件')).not.toBeNull();
              });

              // 即使有大量插件，关闭也必须二次确认
              const updatingButtons = screen.queryAllByText('仍然关闭');
              expect(updatingButtons.length).toBeGreaterThan(0);
              expect(screen.queryByText('关闭')).toBeNull();

              // 进度对话框应该显示所有插件
              plugins.forEach(plugin => {
                expect(screen.queryByText(plugin.name)).not.toBeNull();
              });

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('边界情况：更新失败后关闭按钮应该被启用', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成 1-5 个插件
          fc.array(pluginForUpdateArbitrary, { minLength: 1, maxLength: 5 }),
          async (rawPlugins) => {
            const plugins = dedupeByName(rawPlugins);
            if (plugins.length === 0) return true;

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: plugins.map(plugin => ({
                plugin_name: plugin.name,
                success: false,
                message: '更新失败：网络错误',
                dependency_changed: false,
                new_dependencies: [],
                dependencies_installed: 0,
                error: '网络连接失败',
              })),
              summary: {
                total: plugins.length,
                success: 0,
                failed: plugins.length,
                dependencies_installed: 0,
              },
            });

            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 即使更新失败，关闭按钮也应该被启用
              const closeButtons = screen.queryAllByText('关闭');
              expect(closeButtons.length).toBeGreaterThan(0);
              closeButtons.forEach(button => {
                expect(button).not.toHaveAttribute('disabled');
              });

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('边界情况：部分成功部分失败后关闭按钮应该被启用', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成至少 2 个插件
          fc.array(pluginForUpdateArbitrary, { minLength: 2, maxLength: 10 }),
          async (rawPlugins) => {
            const plugins = dedupeByName(rawPlugins);
            if (plugins.length < 2) return true;

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              // 偶数索引成功，奇数索引失败
              results: buildResults(plugins, index => index % 2 === 0),
              summary: {
                total: plugins.length,
                success: Math.ceil(plugins.length / 2),
                failed: Math.floor(plugins.length / 2),
                dependencies_installed: 0,
              },
            });

            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 部分成功后，关闭按钮也应该被启用
              const closeButtons = screen.queryAllByText('关闭');
              expect(closeButtons.length).toBeGreaterThan(0);
              closeButtons.forEach(button => {
                expect(button).not.toHaveAttribute('disabled');
              });

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('ESC 键在更新未完成时不应该关闭模态窗口', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成 1-5 个插件
          fc.array(pluginForUpdateArbitrary, { minLength: 1, maxLength: 5 }),
          async (rawPlugins) => {
            const plugins = dedupeByName(rawPlugins);
            if (plugins.length === 0) return true;

            vi.mocked(pluginAPI.updateAllPlugins).mockImplementation(
              () => new Promise(() => {})
            );

            const onClose = vi.fn();

            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={onClose}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('批量更新插件')).not.toBeNull();
              });

              // Radix Dialog 监听 document 上的 keydown
              fireEvent.keyDown(document, { key: 'Escape' });

              // 验证：onClose 不应该被调用
              expect(onClose).not.toHaveBeenCalled();

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('背景点击在更新未完成时不应该关闭模态窗口', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成 1-5 个插件
          fc.array(pluginForUpdateArbitrary, { minLength: 1, maxLength: 5 }),
          async (rawPlugins) => {
            const plugins = dedupeByName(rawPlugins);
            if (plugins.length === 0) return true;

            vi.mocked(pluginAPI.updateAllPlugins).mockImplementation(
              () => new Promise(() => {})
            );

            const onClose = vi.fn();

            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={onClose}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('批量更新插件')).not.toBeNull();
              });

              // 遮罩在 document.body（Radix portal），不能从 container 上查
              const backdrop = getProgressOverlay();
              expect(backdrop).not.toBeNull();
              fireEvent.pointerDown(backdrop!);

              // 验证：onClose 不应该被调用
              expect(onClose).not.toHaveBeenCalled();

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('ESC 键在更新完成后应该关闭模态窗口', async () => {
      await fc.assert(
        fc.asyncProperty(
          fc.array(pluginForUpdateArbitrary, { minLength: 1, maxLength: 5 }),
          async (rawPlugins) => {
            const plugins = dedupeByName(rawPlugins);
            if (plugins.length === 0) return true;

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: buildResults(plugins, () => true),
              summary: {
                total: plugins.length,
                success: plugins.length,
                failed: 0,
                dependencies_installed: 0,
              },
            });

            const onClose = vi.fn();

            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={onClose}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              fireEvent.keyDown(document, { key: 'Escape' });

              await waitFor(() => {
                expect(onClose).toHaveBeenCalledTimes(1);
              });

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });
  });

  /**
   * 属性 10: 批量更新结果摘要
   * 
   * 对于任意批量更新结果，摘要中的成功数量 + 失败数量应该等于总数量
   * 
   * **Validates: Requirements 7.7**
   */
  describe('属性 10: 批量更新结果摘要', () => {
    it('成功数 + 失败数应该等于总数', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成 1-20 个待更新的插件
          fc.array(pluginForUpdateArbitrary, { minLength: 1, maxLength: 20 }),
          // 生成每个插件的成功/失败状态
          fc.array(fc.boolean(), { minLength: 1, maxLength: 20 }),
          async (rawPlugins, successFlags) => {
            const plugins = dedupeByName(rawPlugins);
            if (plugins.length === 0) return true;

            // 补齐 flags 长度
            const flags = successFlags.slice(0, plugins.length);
            while (flags.length < plugins.length) {
              flags.push(false);
            }

            const expectedSuccess = flags.filter(f => f).length;
            const expectedFailed = flags.filter(f => !f).length;
            const expectedTotal = plugins.length;

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: buildResults(plugins, index => flags[index]),
              summary: {
                total: expectedTotal,
                success: expectedSuccess,
                failed: expectedFailed,
                dependencies_installed: 0,
              },
            });

            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 验证核心属性：成功数 + 失败数 = 总数
              expect(expectedSuccess + expectedFailed).toBe(expectedTotal);

              // 验证：摘要区域渲染的数值与 API summary 一致
              const summarySection = getSummarySection();
              expect(summarySection).not.toBeNull();
              const cells = summarySection!.querySelectorAll('.text-center');
              expect(cells.length).toBe(4);
              expect(cells[0].querySelector('.text-xl')?.textContent).toBe(String(expectedTotal));
              expect(cells[1].querySelector('.text-xl')?.textContent).toBe(String(expectedSuccess));
              expect(cells[2].querySelector('.text-xl')?.textContent).toBe(String(expectedFailed));

              // 标签
              expect(screen.queryByText('更新摘要')).not.toBeNull();
              expect(screen.queryByText('总数')).not.toBeNull();
              expect(screen.queryByText('依赖变化')).not.toBeNull();

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('摘要数据应该与实际更新结果一致', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成 2-15 个待更新的插件
          fc.array(pluginForUpdateArbitrary, { minLength: 2, maxLength: 15 }),
          // 生成每个插件的成功/失败状态
          fc.array(fc.boolean(), { minLength: 2, maxLength: 15 }),
          async (rawPlugins, resultFlags) => {
            const plugins = dedupeByName(rawPlugins);
            if (plugins.length < 2) return true;

            const flags = resultFlags.slice(0, plugins.length);
            while (flags.length < plugins.length) {
              flags.push(false);
            }

            const expectedTotal = plugins.length;
            const expectedSuccess = flags.filter(f => f).length;
            const expectedFailed = flags.filter(f => !f).length;

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: buildResults(plugins, index => flags[index]),
              summary: {
                total: expectedTotal,
                success: expectedSuccess,
                failed: expectedFailed,
                dependencies_installed: 0,
              },
            });

            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 验证核心属性：成功数 + 失败数 = 总数
              expect(expectedSuccess + expectedFailed).toBe(expectedTotal);

              const summarySection = getSummarySection();
              const cells = summarySection!.querySelectorAll('.text-center');
              expect(cells[0].querySelector('.text-xl')?.textContent).toBe(String(expectedTotal));
              expect(cells[1].querySelector('.text-xl')?.textContent).toBe(String(expectedSuccess));
              expect(cells[2].querySelector('.text-xl')?.textContent).toBe(String(expectedFailed));

              // 每个插件的状态徽章应与结果一致
              const successBadges = screen.queryAllByText('成功');
              // 摘要标签「成功」占 1 个，其余为插件徽章
              expect(successBadges.length).toBeGreaterThanOrEqual(expectedSuccess);

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('边界情况：全部成功（失败数为 0）', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成 1-10 个待更新的插件
          fc.array(pluginForUpdateArbitrary, { minLength: 1, maxLength: 10 }),
          async (rawPlugins) => {
            const plugins = dedupeByName(rawPlugins);
            if (plugins.length === 0) return true;

            const expectedTotal = plugins.length;
            const expectedSuccess = plugins.length;
            const expectedFailed = 0;

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: buildResults(plugins, () => true),
              summary: {
                total: expectedTotal,
                success: expectedSuccess,
                failed: expectedFailed,
                dependencies_installed: 0,
              },
            });

            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 验证核心属性：成功数 + 失败数 = 总数
              expect(expectedSuccess + expectedFailed).toBe(expectedTotal);

              const summarySection = getSummarySection();
              const cells = summarySection!.querySelectorAll('.text-center');
              expect(cells[1].querySelector('.text-xl')?.textContent).toBe(String(expectedSuccess));
              expect(cells[2].querySelector('.text-xl')?.textContent).toBe('0');
              expect(cells[2].textContent).toContain('失败');

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('边界情况：全部失败（成功数为 0）', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成 1-10 个待更新的插件
          fc.array(pluginForUpdateArbitrary, { minLength: 1, maxLength: 10 }),
          async (rawPlugins) => {
            const plugins = dedupeByName(rawPlugins);
            if (plugins.length === 0) return true;

            const expectedTotal = plugins.length;
            const expectedSuccess = 0;
            const expectedFailed = plugins.length;

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: plugins.map(plugin => ({
                plugin_name: plugin.name,
                success: false,
                message: '更新失败：网络错误',
                dependency_changed: false,
                new_dependencies: [],
                dependencies_installed: 0,
                error: '网络连接失败',
              })),
              summary: {
                total: expectedTotal,
                success: expectedSuccess,
                failed: expectedFailed,
                dependencies_installed: 0,
              },
            });

            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 验证核心属性：成功数 + 失败数 = 总数
              expect(expectedSuccess + expectedFailed).toBe(expectedTotal);

              const summarySection = getSummarySection();
              const cells = summarySection!.querySelectorAll('.text-center');
              expect(cells[1].querySelector('.text-xl')?.textContent).toBe('0');
              expect(cells[1].textContent).toContain('成功');
              expect(cells[2].querySelector('.text-xl')?.textContent).toBe(String(expectedFailed));

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('边界情况：单个插件更新', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成单个插件
          pluginForUpdateArbitrary,
          // 生成成功或失败
          fc.boolean(),
          async (plugin, success) => {
            const expectedTotal = 1;
            const expectedSuccess = success ? 1 : 0;
            const expectedFailed = success ? 0 : 1;

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: [{
                plugin_name: plugin.name,
                success,
                message: success ? '更新成功' : '更新失败',
                dependency_changed: false,
                new_dependencies: [],
                dependencies_installed: 0,
              }],
              summary: {
                total: expectedTotal,
                success: expectedSuccess,
                failed: expectedFailed,
                dependencies_installed: 0,
              },
            });

            const { unmount } = render(
              <BatchUpdateModal
                plugins={[plugin]}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 验证核心属性：成功数 + 失败数 = 总数
              expect(expectedSuccess + expectedFailed).toBe(expectedTotal);
              expect(expectedTotal).toBe(1);

              const summarySection = getSummarySection();
              const cells = summarySection!.querySelectorAll('.text-center');
              expect(cells[0].querySelector('.text-xl')?.textContent).toBe('1');

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('摘要计算的数学不变性', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成总数
          fc.integer({ min: 1, max: 50 }),
          // 生成成功数（不超过总数）
          fc.integer({ min: 0, max: 50 }),
          async (total, success) => {
            // 确保成功数不超过总数
            const actualSuccess = Math.min(success, total);
            const actualFailed = total - actualSuccess;

            // 生成对应数量的插件
            const plugins: PluginInfo[] = Array.from({ length: total }, (_, i) => ({
              name: `plugin-${i}`,
              path: `/path/to/plugin-${i}`,
              is_git_repo: true,
              git_url: `https://github.com/user/plugin-${i}`,
              branch: 'main',
              default_branch: 'main',
              commit_hash: 'abc1234',
              commit_date: new Date().toISOString(),
              has_update: true,
              behind_commits: 1,
              dependency_updated: false,
              dependency_viewed: false,
              install_date: null,
            }));

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: buildResults(plugins, index => index < actualSuccess),
              summary: {
                total,
                success: actualSuccess,
                failed: actualFailed,
                dependencies_installed: 0,
              },
            });

            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 验证核心数学不变性：成功数 + 失败数 = 总数
              expect(actualSuccess + actualFailed).toBe(total);

              // 验证：成功数和失败数都应该是非负数
              expect(actualSuccess).toBeGreaterThanOrEqual(0);
              expect(actualFailed).toBeGreaterThanOrEqual(0);

              // 验证：成功数不应该超过总数
              expect(actualSuccess).toBeLessThanOrEqual(total);
              expect(actualFailed).toBeLessThanOrEqual(total);

              const summarySection = getSummarySection();
              const cells = summarySection!.querySelectorAll('.text-center');
              expect(cells[0].querySelector('.text-xl')?.textContent).toBe(String(total));
              expect(cells[1].querySelector('.text-xl')?.textContent).toBe(String(actualSuccess));
              expect(cells[2].querySelector('.text-xl')?.textContent).toBe(String(actualFailed));

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('依赖变化计数应该等于检测到新增依赖的插件数', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成 1-10 个待更新的插件
          fc.array(pluginForUpdateArbitrary, { minLength: 1, maxLength: 10 }),
          // 生成每个插件的新增依赖数量
          fc.array(fc.nat({ max: 3 }), { minLength: 1, maxLength: 10 }),
          async (rawPlugins, depsArray) => {
            const plugins = dedupeByName(rawPlugins);
            if (plugins.length === 0) return true;

            const deps = depsArray.slice(0, plugins.length);
            while (deps.length < plugins.length) {
              deps.push(0);
            }

            const expectedDepsPlugins = deps.filter(d => d > 0).length;

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: plugins.map((plugin, index) => ({
                plugin_name: plugin.name,
                success: true,
                message: '更新成功',
                dependency_changed: deps[index] > 0,
                new_dependencies: Array.from({ length: deps[index] }, (_, i) => `dep-${i}`) as any,
                dependencies_installed: 0,
              })),
              summary: {
                total: plugins.length,
                success: plugins.length,
                failed: 0,
                dependencies_installed: 0,
              },
            });

            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 摘要第四格统计「成功且 newDependenciesCount > 0」的插件数
              const summarySection = getSummarySection();
              const cells = summarySection!.querySelectorAll('.text-center');
              expect(cells[3].querySelector('.text-xl')?.textContent).toBe(String(expectedDepsPlugins));
              expect(cells[3].textContent).toContain('依赖变化');

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('摘要数据的完整性：所有字段都应该存在', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成 1-10 个待更新的插件
          fc.array(pluginForUpdateArbitrary, { minLength: 1, maxLength: 10 }),
          // 生成成功数
          fc.nat({ max: 10 }),
          async (rawPlugins, successSeed) => {
            const plugins = dedupeByName(rawPlugins);
            if (plugins.length === 0) return true;

            const total = plugins.length;
            const success = Math.min(successSeed, total);
            const failed = total - success;

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: buildResults(plugins, index => index < success),
              summary: {
                total,
                success,
                failed,
                dependencies_installed: 0,
              },
            });

            const { unmount } = render(
              <BatchUpdateModal
                plugins={plugins}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 验证：所有摘要字段都应该显示
              const summarySection = getSummarySection();
              expect(summarySection?.textContent).toContain('总数');
              expect(summarySection?.textContent).toContain('成功');
              expect(summarySection?.textContent).toContain('失败');
              expect(summarySection?.textContent).toContain('依赖变化');

              // 验证核心属性
              expect(success + failed).toBe(total);

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });
  });

  /**
   * 属性 19: 批量更新待更新列表
   * 
   * 对于任意插件列表，批量更新模态窗口应该只显示传入的（has_update = true）插件
   * 
   * **Validates: Requirements 7.2**
   */
  describe('属性 19: 批量更新待更新列表', () => {
    it('应该只显示 has_update = true 的插件', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成混合的插件列表（有更新和无更新）
          fc.array(anyPluginArbitrary, { minLength: 2, maxLength: 10 }),
          async (rawPlugins) => {
            const allPlugins = dedupeByName(rawPlugins);
            const pluginsWithUpdate = allPlugins.filter(p => p.has_update);
            const pluginsWithoutUpdate = allPlugins.filter(p => !p.has_update);

            // 如果没有有更新的插件，跳过此测试用例
            if (pluginsWithUpdate.length === 0) {
              return true;
            }

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: buildResults(pluginsWithUpdate, () => true),
              summary: {
                total: pluginsWithUpdate.length,
                success: pluginsWithUpdate.length,
                failed: 0,
                dependencies_installed: 0,
              },
            });

            // 渲染组件 - 只传入有更新的插件
            const { unmount } = render(
              <BatchUpdateModal
                plugins={pluginsWithUpdate}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 验证核心属性：只有 has_update = true 的插件应该被显示
              pluginsWithUpdate.forEach(plugin => {
                expect(screen.queryByText(plugin.name)).not.toBeNull();
              });

              // 验证：has_update = false 的插件不应该被显示
              pluginsWithoutUpdate.forEach(plugin => {
                expect(screen.queryByText(plugin.name)).toBeNull();
              });

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('边界情况：所有插件都有更新', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成所有插件都有更新的列表
          fc.array(pluginForUpdateArbitrary, { minLength: 1, maxLength: 5 }),
          async (rawPlugins) => {
            const pluginsWithUpdate = dedupeByName(
              rawPlugins.map(p => ({ ...p, has_update: true }))
            );
            if (pluginsWithUpdate.length === 0) return true;

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: buildResults(pluginsWithUpdate, () => true),
              summary: {
                total: pluginsWithUpdate.length,
                success: pluginsWithUpdate.length,
                failed: 0,
                dependencies_installed: 0,
              },
            });

            const { unmount } = render(
              <BatchUpdateModal
                plugins={pluginsWithUpdate}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 验证：所有插件都应该被显示
              pluginsWithUpdate.forEach(plugin => {
                expect(screen.queryByText(plugin.name)).not.toBeNull();
              });

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('边界情况：单个有更新的插件', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成单个有更新的插件
          pluginForUpdateArbitrary,
          async (plugin) => {
            const pluginWithUpdate = { ...plugin, has_update: true };

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: [{
                plugin_name: pluginWithUpdate.name,
                success: true,
                message: '更新成功',
                dependency_changed: false,
                new_dependencies: [],
                dependencies_installed: 0,
              }],
              summary: {
                total: 1,
                success: 1,
                failed: 0,
                dependencies_installed: 0,
              },
            });

            const { unmount } = render(
              <BatchUpdateModal
                plugins={[pluginWithUpdate]}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 验证：插件应该被显示
              expect(screen.queryByText(pluginWithUpdate.name)).not.toBeNull();

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('过滤逻辑的正确性：has_update 标志严格控制显示', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成至少包含一个有更新和一个无更新的插件列表
          fc.tuple(
            fc.array(pluginForUpdateArbitrary, { minLength: 1, maxLength: 3 }), // 有更新的插件
            fc.array(
              fc.record<PluginInfo>({
                name: fc.stringMatching(/^[a-zA-Z][a-zA-Z0-9_-]{1,49}$/).map(n => `plugin-${n}`),
                path: fc.string({ minLength: 1, maxLength: 100 }),
                is_git_repo: fc.constant(true),
                git_url: fc.webUrl(),
                branch: fc.constantFrom('main', 'master', 'dev'),
                default_branch: fc.constantFrom('main', 'master'),
                commit_hash: fc.array(
                  fc.constantFrom('0', '1', '2', '3', '4', '5', '6', '7', '8', '9', 'a', 'b', 'c', 'd', 'e', 'f'),
                  { minLength: 7, maxLength: 7 }
                ).map(arr => arr.join('')),
                commit_date: fc.integer({ 
                  min: new Date('2020-01-01').getTime(), 
                  max: new Date('2025-12-31').getTime() 
                }).map(timestamp => new Date(timestamp).toISOString()),
                has_update: fc.constant(false), // 明确设置为 false
                behind_commits: fc.constant(0),
                dependency_updated: fc.boolean(),
                dependency_viewed: fc.boolean(),
                install_date: fc.constant(null),
              }),
              { minLength: 1, maxLength: 3 } // 无更新的插件
            )
          ),
          async ([rawWithUpdate, rawWithoutUpdate]) => {
            const pluginsWithUpdate = dedupeByName(rawWithUpdate);
            // 确保无更新插件的名字不与有更新插件冲突
            const takenNames = new Set(pluginsWithUpdate.map(p => p.name));
            const uniquePluginsWithoutUpdate = dedupeByName(rawWithoutUpdate).filter(
              p => !takenNames.has(p.name)
            );

            if (pluginsWithUpdate.length === 0 || uniquePluginsWithoutUpdate.length === 0) {
              return true;
            }

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: buildResults(pluginsWithUpdate, () => true),
              summary: {
                total: pluginsWithUpdate.length,
                success: pluginsWithUpdate.length,
                failed: 0,
                dependencies_installed: 0,
              },
            });

            // 渲染组件 - 只传入有更新的插件
            const { unmount } = render(
              <BatchUpdateModal
                plugins={pluginsWithUpdate}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 验证：有更新的插件应该被显示
              pluginsWithUpdate.forEach(plugin => {
                expect(screen.queryByText(plugin.name)).not.toBeNull();
              });

              // 验证：无更新的插件不应该被显示
              uniquePluginsWithoutUpdate.forEach(plugin => {
                expect(screen.queryByText(plugin.name)).toBeNull();
              });

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('大量插件的过滤正确性', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成大量插件（10-20个）
          fc.array(anyPluginArbitrary, { minLength: 10, maxLength: 20 }),
          async (rawPlugins) => {
            const allPlugins = dedupeByName(rawPlugins);
            const pluginsWithUpdate = allPlugins.filter(p => p.has_update);
            const pluginsWithoutUpdate = allPlugins.filter(p => !p.has_update);

            if (pluginsWithUpdate.length === 0) {
              return true;
            }

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: buildResults(pluginsWithUpdate, () => true),
              summary: {
                total: pluginsWithUpdate.length,
                success: pluginsWithUpdate.length,
                failed: 0,
                dependencies_installed: 0,
              },
            });

            const { unmount } = render(
              <BatchUpdateModal
                plugins={pluginsWithUpdate}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 验证：有更新的插件应该被显示
              pluginsWithUpdate.forEach(plugin => {
                expect(screen.queryByText(plugin.name)).not.toBeNull();
              });

              // 验证：无更新的插件不应该被显示
              pluginsWithoutUpdate.forEach(plugin => {
                expect(screen.queryByText(plugin.name)).toBeNull();
              });

              // 验证：过滤比例正确
              const expectedRatio = pluginsWithUpdate.length / allPlugins.length;
              expect(expectedRatio).toBeGreaterThan(0);
              expect(expectedRatio).toBeLessThanOrEqual(1);

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });

    it('has_update 标志的布尔值严格性', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成插件列表，明确设置 has_update 为 true 或 false
          fc.array(anyPluginArbitrary, { minLength: 1, maxLength: 10 }),
          async (rawPlugins) => {
            const allPlugins = dedupeByName(rawPlugins);
            const pluginsWithUpdate = allPlugins.filter(p => p.has_update === true);
            const pluginsWithoutUpdate = allPlugins.filter(p => p.has_update === false);

            if (pluginsWithUpdate.length === 0) {
              return true;
            }

            vi.mocked(pluginAPI.updateAllPlugins).mockResolvedValue({
              success: true,
              results: buildResults(pluginsWithUpdate, () => true),
              summary: {
                total: pluginsWithUpdate.length,
                success: pluginsWithUpdate.length,
                failed: 0,
                dependencies_installed: 0,
              },
            });

            const { unmount } = render(
              <BatchUpdateModal
                plugins={pluginsWithUpdate}
                onClose={vi.fn()}
                onComplete={vi.fn()}
              />
            );

            try {
              fireEvent.click(screen.getByText('确认更新'));

              await waitFor(() => {
                expect(screen.queryByText('更新已完成')).not.toBeNull();
              });

              // 验证核心属性：传入的所有插件都应该有 has_update = true
              pluginsWithUpdate.forEach(plugin => {
                expect(plugin.has_update).toBe(true);
                expect(screen.queryByText(plugin.name)).not.toBeNull();
              });

              // 验证：没有 has_update = false 的插件被传入
              pluginsWithoutUpdate.forEach(plugin => {
                expect(screen.queryByText(plugin.name)).toBeNull();
              });

              return true;
            } finally {
              unmount();
              cleanup();
            }
          }
        ),
        { numRuns: 100 }
      );
    });
  });
});
