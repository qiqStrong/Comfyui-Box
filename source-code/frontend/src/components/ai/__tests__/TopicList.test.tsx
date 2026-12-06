/**
 * AI 话题列表检索测试
 *
 * 覆盖：模糊筛选话题名、命中字符高亮、无结果空态、清空恢复，
 * 以及"没有话题"和"没有匹配"两种空态不能混。
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { TopicList } from '../TopicList'

const storeState = {
  topics: [] as Array<{ id: string; name: string; message_count?: number }>,
  currentTopicId: null as string | null,
  isLoading: false,
  createTopic: vi.fn(),
  deleteTopic: vi.fn(),
  renameTopic: vi.fn(),
  setCurrentTopicId: vi.fn(),
  loadTopics: vi.fn().mockResolvedValue(undefined)
}

vi.mock('@/stores/useTopicStore', () => {
  const hook = () => storeState
  hook.getState = () => storeState
  return { useTopicStore: hook }
})

vi.mock('@/stores/useAIStore', () => {
  const hook = () => ({
    setCurrentTopicId: vi.fn(),
    loadMessages: vi.fn().mockResolvedValue(undefined)
  })
  hook.getState = () => ({ currentTopicId: null, isLoading: false, isGenerating: false })
  return { useAIStore: hook }
})

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) =>
      options?.query ? `${key}:${String(options.query)}` : key,
    i18n: { language: 'zh-CN' }
  })
}))

const TOPICS = [
  { id: 't1', name: 'ComfyUI 工作流报错排查', message_count: 12 },
  { id: 't2', name: 'LTX 视频生成参数', message_count: 3 },
  { id: 't3', name: '模型下载加速', message_count: 0 }
]

function getSearchInput() {
  return screen.getByPlaceholderText('ai.searchTopics')
}

describe('TopicList 话题模糊检索', () => {
  beforeEach(() => {
    storeState.topics = TOPICS
    storeState.currentTopicId = 't1'
    storeState.isLoading = false
    vi.clearAllMocks()
  })

  it('默认展示全部话题', () => {
    render(<TopicList />)
    expect(screen.getByText('ComfyUI 工作流报错排查')).toBeTruthy()
    expect(screen.getByText('LTX 视频生成参数')).toBeTruthy()
    expect(screen.getByText('模型下载加速')).toBeTruthy()
  })

  it('按模糊匹配筛选话题', () => {
    const { container } = render(<TopicList />)
    fireEvent.change(getSearchInput(), { target: { value: 'ltx' } })

    expect(container.querySelector('[data-topic-id="t1"]')).toBeNull()
    expect(container.querySelector('[data-topic-id="t2"]')).toBeTruthy()
    expect(container.querySelector('[data-topic-id="t3"]')).toBeNull()
  })

  it('跳字符也能命中并高亮', () => {
    const { container } = render(<TopicList />)
    fireEvent.change(getSearchInput(), { target: { value: 'lt参' } })

    const node = container.querySelector('[data-topic-id="t2"]')
    const marks = Array.from(node?.querySelectorAll('mark') ?? [])
    expect(marks.map((mark) => mark.textContent).join('')).toBe('LT参')
  })

  it('无结果时给空态，而不是「暂无话题」', () => {
    render(<TopicList />)
    fireEvent.change(getSearchInput(), { target: { value: 'zzz' } })

    expect(screen.getByText('ai.noTopicMatch:zzz')).toBeTruthy()
    expect(screen.queryByText('ai.noTopics')).toBeNull()
  })

  it('清空检索后恢复全部话题', () => {
    render(<TopicList />)
    fireEvent.change(getSearchInput(), { target: { value: 'zzz' } })
    expect(screen.queryByText('ComfyUI 工作流报错排查')).toBeNull()

    fireEvent.click(screen.getByLabelText('ai.clearTopicSearch'))

    expect(screen.getByText('ComfyUI 工作流报错排查')).toBeTruthy()
    expect(screen.queryByText('ai.noTopicMatch:zzz')).toBeNull()
  })

  it('真的没有话题时仍显示「暂无话题」', () => {
    storeState.topics = []
    render(<TopicList />)

    expect(screen.getByText('ai.noTopics')).toBeTruthy()
    expect(screen.queryByText(/ai.noTopicMatch/)).toBeNull()
  })

  it('列表挂在可滚动容器里', () => {
    const { container } = render(<TopicList />)
    const scroll = container.querySelector('.overflow-auto')
    expect(scroll).toBeTruthy()
    expect(scroll?.className).toContain('min-h-0')
  })
})
