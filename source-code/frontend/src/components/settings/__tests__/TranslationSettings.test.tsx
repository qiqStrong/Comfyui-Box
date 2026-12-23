/**
 * 翻译设置组件测试
 *
 * 覆盖百度翻译配置项展示、用量查询展示、测试连接与凭据变更回调
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { TranslationSettings } from '../TranslationSettings'

vi.mock('@/stores/useAPIConfigStore', () => ({
  useAPIConfigStore: vi.fn(() => ({
    configs: [],
    loadConfigs: vi.fn(),
  })),
}))

const getBaiduUsage = vi.fn()
const translateText = vi.fn()
const clearTranslationCache = vi.fn()

function renderBaidu(overrides: Partial<React.ComponentProps<typeof TranslationSettings>> = {}) {
  const props: React.ComponentProps<typeof TranslationSettings> = {
    provider: 'baidu',
    llmConfigId: '',
    baiduAppId: '20240001',
    baiduApiKey: 'abc******wxyz',
    baiduSecretKey: '',
    baiduPlan: 'unverified',
    onProviderChange: vi.fn(),
    onLlmConfigChange: vi.fn(),
    onBaiduChange: vi.fn(),
    ...overrides,
  }
  return { ...render(<TranslationSettings {...props} />), props }
}

describe('TranslationSettings 百度翻译', () => {
  beforeEach(() => {
    getBaiduUsage.mockReset()
    translateText.mockReset()
    clearTranslationCache.mockReset()

    getBaiduUsage.mockResolvedValue({
      success: true,
      month: '2026-12',
      usedChars: 1234,
      requests: 8,
      plan: 'unverified',
      quotaChars: 50000,
      remainingChars: 48766,
      configured: true,
      consoleUrl: 'https://fanyi-api.baidu.com/manage/overview',
      note: '本地统计说明',
    })
    translateText.mockResolvedValue({ success: true, translated_text: '你好，世界！' })
    clearTranslationCache.mockResolvedValue({ success: true, message: '已清除 1 条缓存' })

    ;(window as any).pywebview = {
      api: {
        get_baidu_usage: getBaiduUsage,
        translate_text: translateText,
        clear_translation_cache: clearTranslationCache,
      },
    }
  })

  it('选择百度翻译时应渲染凭据输入与用量查询', async () => {
    const { props } = renderBaidu()

    expect(screen.getByText('百度翻译配置')).toBeInTheDocument()
    expect(screen.getByDisplayValue('20240001')).toBeInTheDocument()
    expect(screen.getByText('用量查询')).toBeInTheDocument()

    await waitFor(() => {
      expect(getBaiduUsage).toHaveBeenCalledTimes(1)
    })
    expect(await screen.findByText('1,234')).toBeInTheDocument()
    expect(screen.getByText('48,766')).toBeInTheDocument()
    expect(screen.getByText('本地统计说明')).toBeInTheDocument()

    // 切换翻译方式应通知父组件
    fireEvent.click(screen.getByText('Google 翻译'))
    expect(props.onProviderChange).toHaveBeenCalledWith('google')
  })

  it('修改 APPID 与密钥应触发回调', async () => {
    const { props } = renderBaidu()
    await waitFor(() => {
      expect(getBaiduUsage).toHaveBeenCalled()
    })

    fireEvent.change(screen.getByDisplayValue('20240001'), { target: { value: '20249999' } })
    expect(props.onBaiduChange).toHaveBeenCalledWith({ translationBaiduAppId: '20249999' })

    const secretInputs = screen.getAllByPlaceholderText('请输入密钥，使用通用文本翻译')
    fireEvent.change(secretInputs[0], { target: { value: 'my-secret' } })
    expect(props.onBaiduChange).toHaveBeenCalledWith({ translationBaiduSecretKey: 'my-secret' })
  })

  it('点击测试连接应调用百度翻译并提示结果', async () => {
    renderBaidu()

    fireEvent.click(screen.getByText('测试连接'))

    await waitFor(() => {
      expect(translateText).toHaveBeenCalledWith('Hello, world!', 'baidu', '', 'zh-CN')
    })
  })

  it('未选择百度翻译时不加载用量且不展示配置区', () => {
    renderBaidu({ provider: 'google' })

    expect(getBaiduUsage).not.toHaveBeenCalled()
    expect(screen.queryByText('百度翻译配置')).not.toBeInTheDocument()
  })
})
