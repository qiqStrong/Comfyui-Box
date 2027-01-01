/**
 * MessageList 组件单元测试
 *
 * 测试内容：
 * - 消息列表渲染
 * - 空状态显示
 * - 加载中隐藏空状态
 * - "查看最新消息"悬浮按钮（用户上滚 + 正在生成时出现）
 * - 滚动位置驱动自动滚动开关
 *
 * 说明：导出对话功能已从 MessageList 迁移到 TopicList（见 TopicList.tsx），
 * 相关覆盖由 TopicList 测试负责，这里不再重复。
 *
 * 验证需求：1.1
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { MessageList } from '../MessageList'
import { useAIStore } from '@/stores/useAIStore'

// Mock stores
vi.mock('@/stores/useAIStore')

// Mock ScrollArea：需要把 onScroll / ref 透传给真实 DOM，才能测滚动行为
vi.mock('@/components/ui/scroll-area', () => ({
  ScrollArea: ({ children, onScroll, ref, className }: any) => (
    <div ref={ref} onScroll={onScroll} className={className} data-testid="scroll-area">
      {children}
    </div>
  )
}))

// Mock MessageItem
vi.mock('../MessageItem', () => ({
  MessageItem: ({ message }: any) => <div data-testid="message-item">{message.content}</div>
}))

describe('MessageList', () => {
  const mockSetAutoScrollEnabled = vi.fn()

  /** 构造带完整字段的 store mock，避免组件取到 undefined 字段 */
  const mockStore = (overrides: Record<string, unknown> = {}) => {
    ;(useAIStore as any).mockReturnValue({
      messages: [],
      isLoading: false,
      isGenerating: false,
      autoScrollEnabled: true,
      setAutoScrollEnabled: mockSetAutoScrollEnabled,
      ...overrides
    })
  }

  beforeEach(() => {
    vi.clearAllMocks()
    // Mock scrollIntoView
    Element.prototype.scrollIntoView = vi.fn()
  })

  it('应该显示空状态', () => {
    mockStore()

    render(<MessageList />)

    expect(screen.getByText('开始新的对话')).toBeInTheDocument()
    expect(screen.getByText(/在下方输入框中输入您的问题/)).toBeInTheDocument()
  })

  it('应该显示消息列表', () => {
    const mockMessages = [
      {
        id: 'msg_1',
        role: 'user',
        content: '你好',
        timestamp: '2024-01-01T00:00:00Z'
      },
      {
        id: 'msg_2',
        role: 'assistant',
        content: '你好！有什么可以帮助你的吗？',
        timestamp: '2024-01-01T00:00:01Z',
        model: 'gpt-3.5-turbo'
      }
    ]

    mockStore({ messages: mockMessages })

    render(<MessageList />)

    const messageItems = screen.getAllByTestId('message-item')
    expect(messageItems).toHaveLength(2)
    expect(screen.getByText('你好')).toBeInTheDocument()
    expect(screen.getByText('你好！有什么可以帮助你的吗？')).toBeInTheDocument()
    // 有消息时不显示空状态
    expect(screen.queryByText('开始新的对话')).not.toBeInTheDocument()
  })

  it('加载中时不应该显示空状态', () => {
    mockStore({ isLoading: true })

    render(<MessageList />)

    expect(screen.queryByText('开始新的对话')).not.toBeInTheDocument()
  })

  it('生成中且自动滚动已禁用时应该显示"查看最新消息"按钮', () => {
    mockStore({ isGenerating: true, autoScrollEnabled: false })

    render(<MessageList />)

    expect(screen.getByText('查看最新消息')).toBeInTheDocument()
  })

  it('自动滚动开启时不应该显示"查看最新消息"按钮', () => {
    mockStore({ isGenerating: true, autoScrollEnabled: true })

    render(<MessageList />)

    expect(screen.queryByText('查看最新消息')).not.toBeInTheDocument()
  })

  it('未生成时即使禁用了自动滚动也不显示悬浮按钮', () => {
    mockStore({ isGenerating: false, autoScrollEnabled: false })

    render(<MessageList />)

    expect(screen.queryByText('查看最新消息')).not.toBeInTheDocument()
  })

  it('点击"查看最新消息"按钮应该重新开启自动滚动', () => {
    mockStore({
      isGenerating: true,
      autoScrollEnabled: false,
      messages: [{ id: 'msg_1', role: 'user', content: '测试', timestamp: '2024-01-01T00:00:00Z' }]
    })

    render(<MessageList />)

    fireEvent.click(screen.getByText('查看最新消息'))

    expect(mockSetAutoScrollEnabled).toHaveBeenCalledWith(true)
  })

  it('用户向上滚动时应该禁用自动滚动', () => {
    mockStore({ autoScrollEnabled: true })

    render(<MessageList />)

    const scrollArea = screen.getByTestId('scroll-area')
    // jsdom 默认尺寸全为 0，这里显式伪造一个"距离底部很远"的滚动位置
    Object.defineProperty(scrollArea, 'scrollHeight', { value: 1000, configurable: true })
    Object.defineProperty(scrollArea, 'clientHeight', { value: 300, configurable: true })
    Object.defineProperty(scrollArea, 'scrollTop', { value: 0, configurable: true })

    fireEvent.scroll(scrollArea)

    expect(mockSetAutoScrollEnabled).toHaveBeenCalledWith(false)
  })

  it('滚动回底部时应该重新开启自动滚动', () => {
    mockStore({ autoScrollEnabled: false })

    render(<MessageList />)

    const scrollArea = screen.getByTestId('scroll-area')
    // scrollHeight - scrollTop - clientHeight = 0 < 50 → 视为在底部
    Object.defineProperty(scrollArea, 'scrollHeight', { value: 1000, configurable: true })
    Object.defineProperty(scrollArea, 'clientHeight', { value: 300, configurable: true })
    Object.defineProperty(scrollArea, 'scrollTop', { value: 700, configurable: true })

    fireEvent.scroll(scrollArea)

    expect(mockSetAutoScrollEnabled).toHaveBeenCalledWith(true)
  })
})
