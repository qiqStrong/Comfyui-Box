/**
 * usePlugins Hook 属性测试 - 环境缓存隔离
 *
 * 使用 fast-check 进行基于属性的测试
 * 验证不同环境的缓存隔离逻辑
 *
 * 验证需求: 16.1, 16.2, 16.3
 *
 * 注意：usePlugins 在挂载以及 environmentId 变化时会通过 useEffect 自动加载（FR-2），
 * 并在缓存为空或缺少 Git 元数据时自动触发 refreshPlugins。
 * 若测试再显式调用 loadPlugins，会取消 effect 发起的请求，
 * 使 effect 的 then 分支误判为「缓存为空」而额外触发一次 refreshPlugins，造成竞态。
 * 因此这里只依赖自动加载，并等待其彻底结束；getPlugins / refreshPlugins
 * mock 成读取同一份可变的后端列表。
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderHook, act, waitFor } from '@testing-library/react';
import fc from 'fast-check';
import { usePlugins } from '../usePlugins';
import { pluginAPI } from '@/services/PluginAPIService';
import type { PluginInfo } from '@/types/plugin';

// Mock pluginAPI
vi.mock('@/services/PluginAPIService', () => ({
  pluginAPI: {
    getPlugins: vi.fn(),
    refreshPlugins: vi.fn(),
  },
}));

/**
 * fast-check 生成器：插件对象
 */
const pluginArbitrary = fc.record<PluginInfo>({
  name: fc.stringMatching(/^[a-zA-Z0-9_-]{2,50}$/),
  path: fc.string({ minLength: 1, maxLength: 100 }),
  is_git_repo: fc.boolean(),
  git_url: fc.option(fc.webUrl(), { nil: null }),
  branch: fc.option(fc.constantFrom('main', 'master', 'dev'), { nil: null }),
  default_branch: fc.option(fc.constantFrom('main', 'master'), { nil: null }),
  commit_hash: fc.option(
    fc.array(
      fc.constantFrom('0', '1', '2', '3', '4', '5', '6', '7', '8', '9', 'a', 'b', 'c', 'd', 'e', 'f'),
      { minLength: 7, maxLength: 7 }
    ).map(arr => arr.join('')),
    { nil: null }
  ),
  commit_date: fc.option(
    fc.integer({ min: new Date('2020-01-01').getTime(), max: new Date('2025-12-31').getTime() })
      .map(timestamp => new Date(timestamp).toISOString()),
    { nil: null }
  ),
  has_update: fc.boolean(),
  behind_commits: fc.nat({ max: 100 }),
  dependency_updated: fc.boolean(),
  dependency_viewed: fc.boolean(),
});

/**
 * 模拟「后端当前插件列表」。
 *
 * getPlugins 与 refreshPlugins 都读取同一个可变引用，
 * 测试通过修改 backend.plugins 模拟服务端数据变化。
 */
function mockBackend(initial: PluginInfo[]) {
  const backend = { plugins: initial };

  vi.mocked(pluginAPI.getPlugins).mockImplementation(async () => ({
    success: true,
    plugins: backend.plugins,
    from_cache: true,
  }));

  vi.mocked(pluginAPI.refreshPlugins).mockImplementation(async () => ({
    success: true,
    plugins: backend.plugins,
  }));

  return backend;
}

/**
 * 等待 Hook 的自动加载与自动刷新彻底结束。
 *
 * 挂载 effect 的 loadPlugins().then() 可能在 loading 归零之后才触发自动刷新，
 * 因此需要多轮 flush 才能确保没有在途的 refreshPlugins。
 */
async function settleAll(
  results: Array<{ current: { loading: boolean; refreshing: boolean } }>
) {
  for (let i = 0; i < 3; i++) {
    await act(async () => {
      await new Promise(resolve => setTimeout(resolve, 0));
    });
    await waitFor(() => {
      results.forEach(r => {
        expect(r.current.loading).toBe(false);
        expect(r.current.refreshing).toBe(false);
      });
    });
  }
}

describe('usePlugins 属性测试 - 环境缓存隔离', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  /**
   * 属性 16: 环境缓存隔离
   *
   * 对于任意两个不同的环境 ID，它们的插件缓存应该是独立的
   *
   * **Validates: Requirements 16.1, 16.2, 16.3**
   */
  describe('属性 16: 环境缓存隔离', () => {
    it('对于任意两个不同的环境，缓存应该独立', async () => {
      await fc.assert(
        fc.asyncProperty(
          // 生成两个不同的环境 ID
          fc.string({ minLength: 1, maxLength: 20 }),
          fc.string({ minLength: 1, maxLength: 20 }),
          // 生成两个不同的插件列表
          fc.array(pluginArbitrary, { minLength: 1, maxLength: 5 }),
          fc.array(pluginArbitrary, { minLength: 1, maxLength: 5 }),
          async (envId1, envId2, plugins1, plugins2) => {
            // 确保环境 ID 不同
            if (envId1 === envId2) {
              return true; // 跳过相同环境的情况
            }

            // 渲染环境 1 的 Hook（挂载时自动加载）
            const backend1 = mockBackend(plugins1);
            const { result: result1, unmount: unmount1 } = renderHook(() => usePlugins(envId1));

            try {
              await settleAll([result1]);

              // 验证环境 1 的插件列表
              expect(result1.current.plugins).toHaveLength(plugins1.length);

              // 切换后端数据 - 环境 2（返回不同的插件列表）
              const backend2 = mockBackend(plugins2);

              // 渲染环境 2 的 Hook
              const { result: result2, unmount: unmount2 } = renderHook(() => usePlugins(envId2));

              try {
                await settleAll([result2]);

                // 验证环境 2 的插件列表
                expect(result2.current.plugins).toHaveLength(plugins2.length);

                // 核心验证：两个环境的插件列表应该不同（如果插件数量不同）
                if (plugins1.length !== plugins2.length) {
                  expect(result1.current.plugins.length).not.toBe(result2.current.plugins.length);
                }

                // 验证：环境 1 的插件列表没有被环境 2 影响
                expect(result1.current.plugins).toHaveLength(plugins1.length);

                // 保持引用，避免 lint 误报未使用
                expect(backend1.plugins).toBe(plugins1);
                expect(backend2.plugins).toBe(plugins2);

                return true;
              } finally {
                unmount2();
              }
            } finally {
              unmount1();
            }
          }
        ),
        {
          numRuns: 50, // 减少迭代次数
          verbose: true,
          timeout: 15000,
        }
      );
    });

    it('切换环境时应该重新加载对应环境的插件列表', async () => {
      await fc.assert(
        fc.asyncProperty(
          fc.string({ minLength: 1, maxLength: 20 }),
          fc.string({ minLength: 1, maxLength: 20 }),
          fc.array(pluginArbitrary, { minLength: 1, maxLength: 5 }),
          fc.array(pluginArbitrary, { minLength: 1, maxLength: 5 }),
          async (envId1, envId2, plugins1, plugins2) => {
            if (envId1 === envId2) {
              return true;
            }

            // 设置 Mock 返回不同环境的数据
            let currentEnv = envId1;
            vi.mocked(pluginAPI.getPlugins).mockImplementation(async () => ({
              success: true,
              plugins: currentEnv === envId1 ? plugins1 : plugins2,
              from_cache: true,
            }));
            vi.mocked(pluginAPI.refreshPlugins).mockImplementation(async () => ({
              success: true,
              plugins: currentEnv === envId1 ? plugins1 : plugins2,
            }));

            // 渲染 Hook（初始环境 1）
            const { result, rerender, unmount } = renderHook(
              ({ envId }) => usePlugins(envId),
              { initialProps: { envId: envId1 } }
            );

            try {
              // 等待环境 1 的自动加载完成
              await settleAll([result]);

              expect(result.current.plugins).toHaveLength(plugins1.length);

              // 切换到环境 2：environmentId 变化会触发 effect 重新自动加载
              currentEnv = envId2;
              rerender({ envId: envId2 });

              await settleAll([result]);

              // 验证：应该加载环境 2 的插件
              expect(result.current.plugins).toHaveLength(plugins2.length);

              return true;
            } finally {
              unmount();
            }
          }
        ),
        {
          numRuns: 50,
          verbose: true,
          timeout: 15000,
        }
      );
    });

    it('修改一个环境的缓存不应该影响另一个环境', async () => {
      await fc.assert(
        fc.asyncProperty(
          fc.string({ minLength: 1, maxLength: 20 }),
          fc.string({ minLength: 1, maxLength: 20 }),
          fc.array(pluginArbitrary, { minLength: 2, maxLength: 5 }),
          async (envId1, envId2, initialPlugins) => {
            if (envId1 === envId2 || initialPlugins.length < 2) {
              return true;
            }

            // 两个环境初始都有相同的插件列表
            const backend = mockBackend(initialPlugins);

            // 渲染两个环境的 Hook（各自自动加载）
            const { result: result1, unmount: unmount1 } = renderHook(() => usePlugins(envId1));
            const { result: result2, unmount: unmount2 } = renderHook(() => usePlugins(envId2));

            try {
              await settleAll([result1, result2]);

              // 验证初始状态相同
              expect(result1.current.plugins).toHaveLength(initialPlugins.length);
              expect(result2.current.plugins).toHaveLength(initialPlugins.length);

              // 模拟环境 1 的插件列表变化（删除一个插件）
              const modifiedPlugins = initialPlugins.slice(0, -1);
              backend.plugins = modifiedPlugins;

              // 只刷新环境 1
              await act(async () => {
                await result1.current.refreshPlugins();
              });

              await waitFor(() => {
                expect(result1.current.refreshing).toBe(false);
              });

              // 验证：环境 1 的插件列表已更新
              expect(result1.current.plugins).toHaveLength(modifiedPlugins.length);

              // 验证：环境 2 的插件列表未受影响
              expect(result2.current.plugins).toHaveLength(initialPlugins.length);

              return true;
            } finally {
              unmount1();
              unmount2();
            }
          }
        ),
        {
          numRuns: 50,
          verbose: true,
          timeout: 15000,
        }
      );
    });
  });
});
