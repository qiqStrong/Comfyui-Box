/**
 * RemoteAddressBar 组件单元测试
 *
 * 组件当前实现要点（测试据此编写）：
 * - 依赖 store 的 remoteInfo 与 branches，二者任一缺失则不渲染
 * - 文案全部走 i18n（测试环境锁定 zh-CN）
 * - 编辑按钮通过 title 暴露可访问名称，不是 aria-label
 * - 历史记录以原生 <datalist> 提供（浏览器原生补全），不是 <select>
 * - 保存时依次调用 updateRemoteUrl / switchBranch，再并行拉取版本、分支与列表
 */

import { describe, test, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { I18nextProvider } from 'react-i18next'
import i18n from '@/i18n'
import RemoteAddressBar from './RemoteAddressBar'
import { useVersionStore } from '@/stores/useVersionStore'

// Mock useVersionStore
vi.mock('@/stores/useVersionStore')

const REMOTE_URL = 'https://github.com/comfyanonymous/ComfyUI.git'
const HISTORY_URL = 'https://github.com/user/fork.git'

describe('RemoteAddressBar', () => {
  const mockUpdateRemoteUrl = vi.fn()
  const mockSwitchBranch = vi.fn()
  const mockFetchCurrentVersion = vi.fn()
  const mockFetchBranches = vi.fn()
  const mockRefreshVersions = vi.fn()

  const makeStore = (overrides: Record<string, unknown> = {}) => ({
    remoteInfo: {
      branch: 'master',
      url: REMOTE_URL,
      history: [REMOTE_URL, HISTORY_URL],
    },
    branches: {
      currentBranch: 'master',
      localBranches: ['master', 'dev'],
      remoteBranches: ['origin/master'],
    },
    updateRemoteUrl: mockUpdateRemoteUrl,
    switchBranch: mockSwitchBranch,
    fetchCurrentVersion: mockFetchCurrentVersion,
    fetchBranches: mockFetchBranches,
    refreshVersions: mockRefreshVersions,
    loading: false,
    versions: { stable: [], dev: [] },
    currentVersion: null,
    error: null,
    pagination: {
      stable: { page: 1, hasMore: true, loading: false },
      dev: { page: 1, hasMore: true, loading: false },
    },
    cache: { timestamp: 0, duration: 300000 },
    fetchVersions: vi.fn(),
    fetchRemoteInfo: vi.fn(),
    switchVersion: vi.fn(),
    loadMore: vi.fn(),
    reset: vi.fn(),
    ...overrides,
  })

  beforeEach(() => {
    vi.clearAllMocks()
    mockUpdateRemoteUrl.mockResolvedValue(undefined)
    mockSwitchBranch.mockResolvedValue(undefined)
    mockFetchCurrentVersion.mockResolvedValue(undefined)
    mockFetchBranches.mockResolvedValue(undefined)
    mockRefreshVersions.mockResolvedValue(undefined)

    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    vi.mocked(useVersionStore).mockReturnValue(makeStore() as any)
  })

  const renderComponent = () => {
    return render(
      <I18nextProvider i18n={i18n}>
        <RemoteAddressBar />
      </I18nextProvider>
    )
  }

  // 进入编辑模式的统一入口（编辑按钮用 title 暴露名称）
  const enterEditMode = () => {
    const editButton = screen.getByTitle('编辑')
    fireEvent.click(editButton)
  }

  // 分支选择器是原生 <select>；带 list 属性的 URL 输入框同样是 combobox 角色，
  // 因此这里按标签取 select 元素，避免角色查询歧义。
  const getBranchSelect = () =>
    document.querySelector('select') as HTMLSelectElement

  const getUrlInput = () =>
    screen.getByPlaceholderText('请输入远端仓库地址') as HTMLInputElement

  // 渲染测试
  test('应该正确渲染显示模式', () => {
    renderComponent()

    expect(screen.getByText('远端')).toBeInTheDocument()
    expect(screen.getByText('分支')).toBeInTheDocument()
    expect(screen.getByText('master')).toBeInTheDocument()
    expect(screen.getByText('远端 URL')).toBeInTheDocument()
    expect(screen.getByText(REMOTE_URL)).toBeInTheDocument()
  })

  test('当没有远端信息时不应该渲染', () => {
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    vi.mocked(useVersionStore).mockReturnValue(makeStore({ remoteInfo: null }) as any)

    const { container } = renderComponent()
    expect(container.firstChild).toBeNull()
  })

  test('当没有分支信息时不应该渲染', () => {
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    vi.mocked(useVersionStore).mockReturnValue(makeStore({ branches: null }) as any)

    const { container } = renderComponent()
    expect(container.firstChild).toBeNull()
  })

  // 交互测试
  test('点击编辑按钮应该进入编辑模式', () => {
    renderComponent()

    enterEditMode()

    expect(screen.getByPlaceholderText('请输入远端仓库地址')).toBeInTheDocument()
    expect(screen.getByText('保存')).toBeInTheDocument()
    expect(screen.getByText('取消')).toBeInTheDocument()
    // 编辑模式下编辑按钮不再出现
    expect(screen.queryByTitle('编辑')).not.toBeInTheDocument()
  })

  test('进入编辑模式应该回填当前远端地址与分支', () => {
    renderComponent()

    enterEditMode()

    expect(getUrlInput().value).toBe(REMOTE_URL)
    const branchSelect = getBranchSelect()
    expect(branchSelect.value).toBe('master')
  })

  test('点击取消按钮应该退出编辑模式', () => {
    renderComponent()

    enterEditMode()

    fireEvent.click(screen.getByText('取消'))

    // 应该回到显示模式
    expect(screen.getByText('分支')).toBeInTheDocument()
    expect(screen.queryByPlaceholderText('请输入远端仓库地址')).not.toBeInTheDocument()
  })

  test('点击保存按钮应该调用 updateRemoteUrl', async () => {
    renderComponent()

    enterEditMode()

    fireEvent.change(getUrlInput(), {
      target: { value: 'https://github.com/test/repo.git' },
    })

    fireEvent.click(screen.getByText('保存'))

    await waitFor(() => {
      expect(mockUpdateRemoteUrl).toHaveBeenCalledWith('https://github.com/test/repo.git')
    })
    // 未改动分支时不应切换分支
    expect(mockSwitchBranch).not.toHaveBeenCalled()
    // 保存后应刷新版本、分支与列表
    expect(mockFetchCurrentVersion).toHaveBeenCalled()
    expect(mockFetchBranches).toHaveBeenCalled()
    expect(mockRefreshVersions).toHaveBeenCalled()
  })

  test('修改分支后保存应该调用 switchBranch', async () => {
    renderComponent()

    enterEditMode()

    fireEvent.change(getBranchSelect(), { target: { value: 'dev' } })
    fireEvent.click(screen.getByText('保存'))

    await waitFor(() => {
      expect(mockSwitchBranch).toHaveBeenCalledWith('dev')
    })
    // 远端地址未变，不应调用 updateRemoteUrl
    expect(mockUpdateRemoteUrl).not.toHaveBeenCalled()
  })

  // 验证测试
  test('空 URL 应该显示错误', () => {
    renderComponent()

    enterEditMode()

    fireEvent.change(getUrlInput(), { target: { value: '' } })

    fireEvent.click(screen.getByText('保存'))

    // 错误文案与 placeholder 同文，但以 role=alert 的文本节点渲染
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('请输入远端仓库地址')
    expect(mockUpdateRemoteUrl).not.toHaveBeenCalled()
  })

  test('无效 URL 应该显示错误', () => {
    renderComponent()

    enterEditMode()

    fireEvent.change(getUrlInput(), { target: { value: 'invalid-url' } })

    fireEvent.click(screen.getByText('保存'))

    expect(screen.getByText('远端地址格式无效')).toBeInTheDocument()
    expect(mockUpdateRemoteUrl).not.toHaveBeenCalled()
  })

  test('有效 URL 应该通过验证', async () => {
    const validUrls = [
      'https://github.com/user/repo.git',
      'https://github.com/user/repo',
      'https://gitlab.com/user/repo',
      'git@github.com:user/repo.git',
    ]

    for (const url of validUrls) {
      mockUpdateRemoteUrl.mockClear()

      const { unmount } = renderComponent()

      enterEditMode()

      fireEvent.change(getUrlInput(), { target: { value: url } })

      fireEvent.click(screen.getByText('保存'))

      await waitFor(() => {
        expect(mockUpdateRemoteUrl).toHaveBeenCalledWith(url)
      })

      unmount()
    }
  })

  // 历史记录测试
  test('应该通过 datalist 提供历史记录', () => {
    renderComponent()

    enterEditMode()

    const input = getUrlInput()
    expect(input.getAttribute('list')).toBe('url-history')

    const datalist = document.getElementById('url-history') as HTMLDataListElement
    expect(datalist).not.toBeNull()
    const values = Array.from(datalist.querySelectorAll('option')).map(
      (option) => (option as HTMLOptionElement).value
    )
    expect(values).toEqual([REMOTE_URL, HISTORY_URL])

    // 标签上应显示历史记录条数
    expect(screen.getByText('(2 条历史记录)')).toBeInTheDocument()
  })

  test('没有历史记录时不应该渲染 datalist', () => {
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    vi.mocked(useVersionStore).mockReturnValue(
      makeStore({
        remoteInfo: { branch: 'master', url: REMOTE_URL, history: [] },
      }) as any
    )

    renderComponent()
    enterEditMode()

    expect(document.getElementById('url-history')).toBeNull()
    expect(screen.queryByText(/条历史记录/)).not.toBeInTheDocument()
  })

  // 键盘事件测试
  test('按 Enter 键应该保存', async () => {
    renderComponent()

    enterEditMode()

    const input = getUrlInput()
    fireEvent.change(input, { target: { value: 'https://github.com/test/repo.git' } })

    fireEvent.keyDown(input, { key: 'Enter' })

    await waitFor(() => {
      expect(mockUpdateRemoteUrl).toHaveBeenCalledWith('https://github.com/test/repo.git')
    })
  })

  test('按 Escape 键应该取消', () => {
    renderComponent()

    enterEditMode()

    const input = getUrlInput()
    fireEvent.change(input, { target: { value: 'https://github.com/test/repo.git' } })

    fireEvent.keyDown(input, { key: 'Escape' })

    // 应该回到显示模式
    expect(screen.getByText('分支')).toBeInTheDocument()
    expect(screen.queryByPlaceholderText('请输入远端仓库地址')).not.toBeInTheDocument()
  })

  // 加载状态测试
  test('保存时应该显示加载状态', async () => {
    mockUpdateRemoteUrl.mockImplementation(
      () => new Promise(resolve => setTimeout(resolve, 100))
    )
    renderComponent()

    enterEditMode()

    fireEvent.change(getUrlInput(), {
      target: { value: 'https://github.com/test/repo.git' },
    })

    fireEvent.click(screen.getByText('保存'))

    // 应该显示保存中状态，且保存期间禁用输入与按钮
    expect(screen.getByText('保存中...')).toBeInTheDocument()
    expect(getUrlInput()).toBeDisabled()
    expect(screen.getByText('取消').closest('button')).toBeDisabled()

    await waitFor(() => {
      expect(mockUpdateRemoteUrl).toHaveBeenCalled()
    })
  })

  test('保存失败时应该显示错误', async () => {
    mockUpdateRemoteUrl.mockRejectedValue(new Error('network'))
    renderComponent()

    enterEditMode()

    fireEvent.change(getUrlInput(), {
      target: { value: 'https://github.com/test/repo.git' },
    })

    fireEvent.click(screen.getByText('保存'))

    await waitFor(() => {
      expect(screen.getByText('远端地址格式无效')).toBeInTheDocument()
    })
    // 失败后仍应退出保存中状态
    expect(screen.queryByText('保存中...')).not.toBeInTheDocument()
  })
})
