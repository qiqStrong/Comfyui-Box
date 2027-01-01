/**
 * APIConfigFormView 组件测试
 *
 * 测试内容：
 * - 表单渲染
 * - 表单验证
 * - 服务商切换时字段动态更新
 * - 保存和取消操作
 * - 测试连接功能
 *
 * 验证需求：2.2, 3.2, 3.6, 4.1, 13.1, 13.2
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { APIConfigFormView } from '@/components/ai/APIConfigFormView'
import { useAPIConfigStore } from '@/stores/useAPIConfigStore'

// Mock useAPIConfigStore
vi.mock('@/stores/useAPIConfigStore', () => ({
  useAPIConfigStore: vi.fn()
}))

describe('APIConfigFormView', () => {
  // Mock 函数
  const mockGetConfig = vi.fn()
  const mockCreateConfig = vi.fn()
  const mockUpdateConfig = vi.fn()
  const mockTestConnection = vi.fn()
  const mockGetAvailableModels = vi.fn()
  const mockClearError = vi.fn()
  const mockOnSave = vi.fn()
  const mockOnCancel = vi.fn()

  // 默认 Store 状态
  const defaultStoreState = {
    currentConfig: null,
    isLoading: false,
    error: null,
    getConfig: mockGetConfig,
    createConfig: mockCreateConfig,
    updateConfig: mockUpdateConfig,
    testConnection: mockTestConnection,
    getAvailableModels: mockGetAvailableModels,
    clearError: mockClearError
  }

  /** 编辑模式用的已保存配置（provider 必须是组件 PROVIDERS 里的合法 id） */
  const createSavedConfig = (overrides: Record<string, unknown> = {}) => ({
    id: 'config-1',
    alias: '工作账号',
    provider: 'deepseek',
    apiKey: 'sk-******XjX9',
    hasApiKey: true,
    baseUrl: '',
    model: 'deepseek-chat',
    models: ['deepseek-chat'],
    extra: {},
    isDefault: false,
    status: 'untested' as const,
    usageCount: 0,
    useSystemProxy: false,
    createdAt: '2024-01-01T00:00:00Z',
    updatedAt: '2024-01-01T00:00:00Z',
    ...overrides
  })

  beforeEach(() => {
    // 重置所有 mock
    vi.clearAllMocks()

    // 设置默认 Store 状态
    vi.mocked(useAPIConfigStore).mockReturnValue(defaultStoreState as any)
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  /**
   * 测试：表单渲染
   * 验证需求：1.2, 2.1
   */
  describe('表单渲染', () => {
    it('应该渲染创建模式的表单', () => {
      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      // 验证标题
      expect(screen.getByText('添加配置')).toBeInTheDocument()

      // 验证表单字段
      expect(screen.getByLabelText(/配置别名/)).toBeInTheDocument()
      expect(screen.getByLabelText(/服务商/)).toBeInTheDocument()
      expect(screen.getByLabelText(/模型/)).toBeInTheDocument()

      // 验证按钮
      expect(screen.getByRole('button', { name: /保存配置/ })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: /取消/ })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: /测试连接/ })).toBeInTheDocument()
    })

    it('创建模式应该默认选中 DeepSeek', () => {
      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      // 服务商下拉默认展示 DeepSeek，因此无需用户手动选择
      expect(screen.getByRole('combobox', { name: /服务商/ })).toHaveTextContent('DeepSeek')
    })

    it('应该渲染编辑模式的表单', async () => {
      mockGetConfig.mockResolvedValue(createSavedConfig({ alias: '工作账号' }))

      render(
        <APIConfigFormView
          configId="config-1"
          onSave={mockOnSave}
          onCancel={mockOnCancel}
        />
      )

      // 等待配置加载
      await waitFor(() => {
        expect(mockGetConfig).toHaveBeenCalledWith('config-1')
      })

      // 验证标题
      expect(screen.getByText('编辑配置')).toBeInTheDocument()

      // 验证表单字段已填充
      await waitFor(() => {
        const aliasInput = screen.getByLabelText(/配置别名/) as HTMLInputElement
        expect(aliasInput.value).toBe('工作账号')
      })
    })

    it('编辑模式不应该把已保存的密钥回填进输入框', async () => {
      mockGetConfig.mockResolvedValue(createSavedConfig())

      render(
        <APIConfigFormView
          configId="config-1"
          onSave={mockOnSave}
          onCancel={mockOnCancel}
        />
      )

      await waitFor(() => {
        const apiKeyInput = screen.getByLabelText(/API Key/) as HTMLInputElement
        expect(apiKeyInput.value).toBe('')
      })

      // 占位符提示"留空表示不修改"
      expect(screen.getByPlaceholderText(/留空表示不修改/)).toBeInTheDocument()
    })
  })

  /**
   * 测试：表单验证
   * 验证需求：2.2, 2.3, 13.1, 13.2
   */
  describe('表单验证', () => {
    it('应该验证别名不能为空', async () => {
      const user = userEvent.setup()
      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      // 点击保存按钮（不填写任何字段）
      const saveButton = screen.getByRole('button', { name: /保存配置/ })
      await user.click(saveButton)

      // 验证错误提示
      await waitFor(() => {
        expect(screen.getByText('配置别名不能为空')).toBeInTheDocument()
      })

      // 验证未调用创建方法
      expect(mockCreateConfig).not.toHaveBeenCalled()
    })

    it('别名输入框应该限制最多 50 个字符', async () => {
      const user = userEvent.setup()
      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      const aliasInput = screen.getByLabelText(/配置别名/) as HTMLInputElement
      expect(aliasInput).toHaveAttribute('maxLength', '50')

      // 输入超长别名：maxLength 会截断，界面无法构造出超长值
      await user.type(aliasInput, 'a'.repeat(60))
      expect(aliasInput.value).toHaveLength(50)

      // 因为已被截断，不会出现"超过 50 个字符"的校验错误
      const saveButton = screen.getByRole('button', { name: /保存配置/ })
      await user.click(saveButton)
      await waitFor(() => {
        expect(screen.queryByText('配置别名不能超过 50 个字符')).not.toBeInTheDocument()
      })
    })

    it('应该验证 API Key 不能为空（非 Ollama）', async () => {
      const user = userEvent.setup()
      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      // 填写别名（服务商默认 DeepSeek，需要 API Key）
      const aliasInput = screen.getByLabelText(/配置别名/)
      await user.type(aliasInput, '测试配置')

      // 填写模型
      const modelInput = screen.getByPlaceholderText(/或输入自定义模型/)
      await user.type(modelInput, 'deepseek-chat')

      // 点击保存（不填写 API Key）
      const saveButton = screen.getByRole('button', { name: /保存配置/ })
      await user.click(saveButton)

      // 验证错误提示
      await waitFor(() => {
        expect(screen.getByText('API Key 不能为空')).toBeInTheDocument()
      })
    })

    it('应该验证模型必须选择', async () => {
      const user = userEvent.setup()
      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      // 填写别名
      const aliasInput = screen.getByLabelText(/配置别名/)
      await user.type(aliasInput, '测试配置')

      // 填写 API Key
      const apiKeyInput = screen.getByLabelText(/API Key/)
      await user.type(apiKeyInput, 'sk-test-key')

      // 点击保存（不填写模型）
      const saveButton = screen.getByRole('button', { name: /保存配置/ })
      await user.click(saveButton)

      // 验证错误提示
      await waitFor(() => {
        expect(screen.getByText('请选择或输入模型')).toBeInTheDocument()
      })
    })

    it('应该验证 Base URL 格式', async () => {
      const user = userEvent.setup()
      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      // 填写别名
      const aliasInput = screen.getByLabelText(/配置别名/)
      await user.type(aliasInput, '测试配置')

      // 选择「通用 OpenAI API」：只有它和本地模型才显示 Base URL 字段
      const providerSelect = screen.getByRole('combobox', { name: /服务商/ })
      await user.click(providerSelect)
      const customOption = await screen.findByRole('option', { name: '通用 OpenAI API' })
      await user.click(customOption)

      // 填写 API Key
      const apiKeyInput = screen.getByLabelText(/API Key/)
      await user.type(apiKeyInput, 'sk-test-key')

      // 填写模型
      const modelInput = screen.getByPlaceholderText(/或输入自定义模型/)
      await user.type(modelInput, 'gpt-4')

      // 填写无效的 Base URL
      const baseUrlInput = screen.getByLabelText(/Base URL/)
      await user.type(baseUrlInput, 'invalid-url')

      // 点击保存
      const saveButton = screen.getByRole('button', { name: /保存配置/ })
      await user.click(saveButton)

      // 验证错误提示
      await waitFor(() => {
        expect(screen.getByText(/Base URL 格式无效/)).toBeInTheDocument()
      })
    })
  })

  /**
   * 测试：服务商切换时字段动态更新
   * 验证需求：12.1, 12.2, 12.4
   */
  describe('服务商切换', () => {
    it('应该在选择 Ollama 时隐藏 API Key 字段', async () => {
      const user = userEvent.setup()
      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      // 选择 Ollama
      const providerSelect = screen.getByRole('combobox', { name: /服务商/ })
      await user.click(providerSelect)

      const ollamaOption = await screen.findByRole('option', { name: /Ollama/ })
      await user.click(ollamaOption)

      // 验证 API Key 字段不存在
      await waitFor(() => {
        expect(screen.queryByLabelText(/API Key/)).not.toBeInTheDocument()
      })
    })

    it('应该在选择本地模型时显示 Base URL 字段', async () => {
      const user = userEvent.setup()
      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      const providerSelect = screen.getByRole('combobox', { name: /服务商/ })
      await user.click(providerSelect)

      const lmStudioOption = await screen.findByRole('option', { name: /LM Studio/ })
      await user.click(lmStudioOption)

      await waitFor(() => {
        expect(screen.getByLabelText(/Base URL/)).toBeInTheDocument()
      })
      // 本地模型不需要 API Key
      expect(screen.queryByLabelText(/API Key/)).not.toBeInTheDocument()
    })

    it('默认服务商（DeepSeek）不应该显示 Base URL 字段', () => {
      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      expect(screen.queryByLabelText(/Base URL/)).not.toBeInTheDocument()
    })

    it('应该在切换服务商时清空模型选择', async () => {
      const user = userEvent.setup()
      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      // 填写模型
      const modelInput = screen.getByPlaceholderText(/或输入自定义模型/)
      await user.type(modelInput, 'deepseek-chat')

      // 切换到另一个服务商
      const providerSelect = screen.getByRole('combobox', { name: /服务商/ })
      await user.click(providerSelect)
      const dashscopeOption = await screen.findByRole('option', { name: /阿里云百炼/ })
      await user.click(dashscopeOption)

      // 验证模型已清空
      await waitFor(() => {
        const modelInputAfter = screen.getByPlaceholderText(/或输入自定义模型/) as HTMLInputElement
        expect(modelInputAfter.value).toBe('')
      })
    })
  })

  /**
   * 测试：保存和取消操作
   * 验证需求：3.2, 3.6
   */
  describe('保存和取消操作', () => {
    it('应该在表单有效时调用创建配置方法', async () => {
      const user = userEvent.setup()
      mockCreateConfig.mockResolvedValue('new-config-id')

      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      // 填写完整表单（服务商用默认的 DeepSeek）
      const aliasInput = screen.getByLabelText(/配置别名/)
      await user.type(aliasInput, '测试配置')

      const apiKeyInput = screen.getByLabelText(/API Key/)
      await user.type(apiKeyInput, 'sk-test-key')

      const modelInput = screen.getByPlaceholderText(/或输入自定义模型/)
      await user.type(modelInput, 'deepseek-chat')

      // 点击保存
      const saveButton = screen.getByRole('button', { name: /保存配置/ })
      await user.click(saveButton)

      // 验证调用创建方法
      await waitFor(() => {
        expect(mockCreateConfig).toHaveBeenCalledWith({
          alias: '测试配置',
          provider: 'deepseek',
          apiKey: 'sk-test-key',
          baseUrl: undefined,
          model: 'deepseek-chat',
          // 未点击"刷新模型列表"，可用模型列表为空
          models: [],
          extra: undefined,
          useSystemProxy: false
        })
      })

      // 验证调用 onSave 回调
      await waitFor(() => {
        expect(mockOnSave).toHaveBeenCalled()
      })
    })

    it('应该在编辑模式下调用更新配置方法', async () => {
      const user = userEvent.setup()

      mockGetConfig.mockResolvedValue(createSavedConfig())
      mockUpdateConfig.mockResolvedValue(true)

      render(
        <APIConfigFormView
          configId="config-1"
          onSave={mockOnSave}
          onCancel={mockOnCancel}
        />
      )

      // 等待配置加载
      await waitFor(() => {
        expect(mockGetConfig).toHaveBeenCalled()
      })

      // 修改别名
      const aliasInput = screen.getByLabelText(/配置别名/)
      await user.clear(aliasInput)
      await user.type(aliasInput, '个人账号')

      // 点击保存
      const saveButton = screen.getByRole('button', { name: /保存配置/ })
      await user.click(saveButton)

      // 验证调用更新方法（API Key 留空表示沿用已保存的密钥）
      await waitFor(() => {
        expect(mockUpdateConfig).toHaveBeenCalledWith('config-1', expect.objectContaining({
          alias: '个人账号',
          apiKey: ''
        }))
      })

      // 验证调用 onSave 回调
      await waitFor(() => {
        expect(mockOnSave).toHaveBeenCalled()
      })
    })

    it('编辑模式下留空 API Key 也应该通过校验', async () => {
      const user = userEvent.setup()

      mockGetConfig.mockResolvedValue(createSavedConfig())
      mockUpdateConfig.mockResolvedValue(true)

      render(
        <APIConfigFormView
          configId="config-1"
          onSave={mockOnSave}
          onCancel={mockOnCancel}
        />
      )

      await waitFor(() => {
        expect(mockGetConfig).toHaveBeenCalled()
      })

      const saveButton = screen.getByRole('button', { name: /保存配置/ })
      await user.click(saveButton)

      await waitFor(() => {
        expect(mockUpdateConfig).toHaveBeenCalled()
      })
      expect(screen.queryByText('API Key 不能为空')).not.toBeInTheDocument()
    })

    it('应该在点击取消时调用 onCancel 回调', async () => {
      const user = userEvent.setup()
      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      // 点击取消按钮
      const cancelButton = screen.getByRole('button', { name: /取消/ })
      await user.click(cancelButton)

      // 验证调用 onCancel 回调
      expect(mockOnCancel).toHaveBeenCalled()
    })
  })

  /**
   * 测试：测试连接功能
   * 验证需求：4.1, 4.2, 4.3
   */
  describe('测试连接功能', () => {
    it('应该在编辑模式下测试现有配置', async () => {
      const user = userEvent.setup()

      mockGetConfig.mockResolvedValue(createSavedConfig())
      mockTestConnection.mockResolvedValue({
        success: true,
        available: true,
        latency: 150.5,
        message: '连接成功'
      })

      render(
        <APIConfigFormView
          configId="config-1"
          onSave={mockOnSave}
          onCancel={mockOnCancel}
        />
      )

      // 等待配置加载
      await waitFor(() => {
        expect(mockGetConfig).toHaveBeenCalled()
      })

      // 点击测试连接按钮
      const testButton = screen.getByRole('button', { name: /测试连接/ })
      await user.click(testButton)

      // 验证调用测试方法：带 configId，由后端用库里的真实密钥
      await waitFor(() => {
        expect(mockTestConnection).toHaveBeenCalledWith('deepseek', expect.objectContaining({
          id: 'config-1',
          alias: '工作账号',
          model: 'deepseek-chat'
        }))
      })

      // 验证显示测试结果
      await waitFor(() => {
        expect(screen.getByText('连接成功')).toBeInTheDocument()
      })
      // 延迟文案被拆成多个文本节点（译文 + ": " + 数值 + " ms"），用整体文本匹配
      expect(screen.getByText(/响应延迟/)).toHaveTextContent('响应延迟: 150.50 ms')
    })

    it('应该显示测试失败的结果', async () => {
      const user = userEvent.setup()

      mockGetConfig.mockResolvedValue(createSavedConfig())
      mockTestConnection.mockResolvedValue({
        success: false,
        available: false,
        message: '连接失败',
        errorMessage: 'API Key 无效'
      })

      render(
        <APIConfigFormView
          configId="config-1"
          onSave={mockOnSave}
          onCancel={mockOnCancel}
        />
      )

      // 等待配置加载
      await waitFor(() => {
        expect(mockGetConfig).toHaveBeenCalled()
      })

      // 点击测试连接按钮
      const testButton = screen.getByRole('button', { name: /测试连接/ })
      await user.click(testButton)

      // 验证显示测试失败结果
      await waitFor(() => {
        expect(screen.getByText('连接失败')).toBeInTheDocument()
        expect(screen.getByText('API Key 无效')).toBeInTheDocument()
      })
    })

    it('创建模式下也应该直接测试而不保存配置', async () => {
      const user = userEvent.setup()

      mockTestConnection.mockResolvedValue({
        success: true,
        available: true,
        message: '连接成功'
      })

      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      // 填写完整表单
      const aliasInput = screen.getByLabelText(/配置别名/)
      await user.type(aliasInput, '测试配置')

      const apiKeyInput = screen.getByLabelText(/API Key/)
      await user.type(apiKeyInput, 'sk-test-key')

      const modelInput = screen.getByPlaceholderText(/或输入自定义模型/)
      await user.type(modelInput, 'deepseek-chat')

      // 点击测试连接按钮
      const testButton = screen.getByRole('button', { name: /测试连接/ })
      await user.click(testButton)

      // 直接用表单数据测试，不落库
      await waitFor(() => {
        expect(mockTestConnection).toHaveBeenCalledWith('deepseek', expect.objectContaining({
          id: undefined,
          apiKey: 'sk-test-key',
          model: 'deepseek-chat'
        }))
      })
      expect(mockCreateConfig).not.toHaveBeenCalled()
    })

    it('表单校验未通过时不应该发起测试连接', async () => {
      const user = userEvent.setup()
      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      // 什么都不填，直接点测试连接
      const testButton = screen.getByRole('button', { name: /测试连接/ })
      await user.click(testButton)

      await waitFor(() => {
        expect(screen.getByText('配置别名不能为空')).toBeInTheDocument()
      })
      expect(mockTestConnection).not.toHaveBeenCalled()
    })
  })

  /**
   * 测试：刷新模型列表
   */
  describe('刷新模型列表', () => {
    it('未填写 API Key 时应该提示先填写', async () => {
      const user = userEvent.setup()
      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      const refreshButton = screen.getByTitle('从 API 获取最新模型列表')
      await user.click(refreshButton)

      await waitFor(() => {
        expect(screen.getByText('请先填写 API Key')).toBeInTheDocument()
      })
      expect(mockGetAvailableModels).not.toHaveBeenCalled()
    })

    it('填写 API Key 后应该拉取并展示模型列表', async () => {
      const user = userEvent.setup()
      mockGetAvailableModels.mockResolvedValue(['deepseek-chat', 'deepseek-reasoner'])

      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      const apiKeyInput = screen.getByLabelText(/API Key/)
      await user.type(apiKeyInput, 'sk-test-key')

      const refreshButton = screen.getByTitle('从 API 获取最新模型列表')
      await user.click(refreshButton)

      await waitFor(() => {
        expect(mockGetAvailableModels).toHaveBeenCalledWith('deepseek', expect.objectContaining({
          apiKey: 'sk-test-key'
        }))
      })

      // 打开模型下拉，应该能看到拉到的模型
      const modelSelect = screen.getByRole('combobox', { name: /模型/ })
      await user.click(modelSelect)
      expect(await screen.findByRole('option', { name: 'deepseek-reasoner' })).toBeInTheDocument()
    })
  })

  /**
   * 测试：系统代理开关
   */
  describe('系统代理开关', () => {
    it('勾选后保存应该带上 useSystemProxy', async () => {
      const user = userEvent.setup()
      mockCreateConfig.mockResolvedValue('new-config-id')

      render(<APIConfigFormView onSave={mockOnSave} onCancel={mockOnCancel} />)

      await user.type(screen.getByLabelText(/配置别名/), '测试配置')
      await user.type(screen.getByLabelText(/API Key/), 'sk-test-key')
      await user.type(screen.getByPlaceholderText(/或输入自定义模型/), 'deepseek-chat')

      const proxyCheckbox = screen.getByLabelText('使用系统代理')
      await user.click(proxyCheckbox)

      await user.click(screen.getByRole('button', { name: /保存配置/ }))

      await waitFor(() => {
        expect(mockCreateConfig).toHaveBeenCalledWith(expect.objectContaining({
          useSystemProxy: true
        }))
      })
    })
  })
})
