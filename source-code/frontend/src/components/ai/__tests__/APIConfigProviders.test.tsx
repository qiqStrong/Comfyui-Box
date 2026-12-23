import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { APIConfigFormView } from '@/components/ai/APIConfigFormView'
import { useAPIConfigStore } from '@/stores/useAPIConfigStore'

vi.mock('@/stores/useAPIConfigStore', () => ({
  useAPIConfigStore: vi.fn()
}))

describe('APIConfigFormView - AI 服务商列表', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(useAPIConfigStore).mockReturnValue({
      currentConfig: null,
      isLoading: false,
      error: null,
      getConfig: vi.fn(),
      createConfig: vi.fn(),
      updateConfig: vi.fn(),
      testConfig: vi.fn(),
      clearError: vi.fn()
    } as unknown as ReturnType<typeof useAPIConfigStore>)
  })

  it('创建模式默认选中 DeepSeek', () => {
    render(<APIConfigFormView onSave={vi.fn()} onCancel={vi.fn()} />)
    expect(screen.getByRole('combobox', { name: /服务商/ })).toHaveTextContent('DeepSeek')
  })

  it('服务商下拉包含常见与免费模型服务商，且移除 xFlow / iFlow', async () => {
    render(<APIConfigFormView onSave={vi.fn()} onCancel={vi.fn()} />)
    const trigger = screen.getByRole('combobox', { name: /服务商/ })
    fireEvent.pointerDown(trigger)
    fireEvent.click(trigger)

    const options = await screen.findAllByRole('option')
    const names = options.map((option) => option.textContent?.trim() ?? '')

    expect(names).toEqual([
      'DeepSeek',
      '阿里云百炼（通义千问）',
      '硅基流动（SiliconFlow）',
      '智谱 AI',
      '火山引擎（豆包）',
      'Agnes AI（免费模型）',
      'Agnes AI（国际）',
      'OpenRouter（含免费模型）',
      'Ollama（本地模型）',
      'LM Studio（本地模型）',
      '通用 OpenAI API',
    ])
    expect(names.some((name) => /xflow|iflow/i.test(name))).toBe(false)
  })

  it('选择 LM Studio 时隐藏 API Key 并显示本地 Base URL 提示', async () => {
    render(<APIConfigFormView onSave={vi.fn()} onCancel={vi.fn()} />)
    const trigger = screen.getByRole('combobox', { name: /服务商/ })
    fireEvent.pointerDown(trigger)
    fireEvent.click(trigger)

    const lmStudioOption = await screen.findByRole('option', { name: /LM Studio/ })
    fireEvent.click(lmStudioOption)

    await waitFor(() => {
      expect(screen.queryByLabelText(/API Key/)).not.toBeInTheDocument()
    })
    expect(screen.getByPlaceholderText('http://127.0.0.1:1234/v1')).toBeInTheDocument()
    expect(screen.getByText(/LM Studio 本地服务地址/)).toBeInTheDocument()
  })
})
