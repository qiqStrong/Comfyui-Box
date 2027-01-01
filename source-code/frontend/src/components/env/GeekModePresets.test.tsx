/**
 * 单元测试 - GeekModePresets Toast 提示功能
 * 
 * 测试范围：
 * - Custom 预设显示 "用户配置"
 * - 自定义预设显示实际名称
 * - 预设名称缺失时的回退逻辑
 * - onShowToast 未提供时不报错
 * 
 * 注意：组件行为已演进 —— 点击非 Custom 预设会先弹出「切换预设」确认框，
 * 确认后才真正切换并触发 Toast；点击 Custom 预设则直接切换。
 * 另外点击「当前已选中」的预设会被忽略（幂等），因此测试里要把
 * currentPresetId 设成不在预设列表中的值。
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { GeekModePresets } from './GeekModePresets'
import { CUSTOM_PRESET_ID } from '@/utils/geekModeUtils'
import type { GeekPreset } from '@/types/environment'

// Mock bridgeService
vi.mock('@/services/bridge', () => ({
  bridgeService: {
    getGeekPresets: vi.fn().mockResolvedValue([]),
    createGeekPreset: vi.fn().mockResolvedValue(undefined),
    updateGeekPreset: vi.fn().mockResolvedValue(undefined),
    deleteGeekPreset: vi.fn().mockResolvedValue(undefined),
    loadGeekPreset: vi.fn().mockResolvedValue(null),
  }
}))

/** 一个不在预设列表里的 ID，避免「点击当前预设被忽略」干扰断言 */
const OTHER_PRESET_ID = 'preset_not_in_list'

/** 点击预设卡片；非 Custom 预设需要再点一次「确认切换」 */
const clickPresetCard = async (name: string) => {
  const card = screen.getByText(name).closest('.cursor-pointer')
  expect(card).not.toBeNull()
  fireEvent.click(card as Element)

  const confirmButton = screen.queryByRole('button', { name: '确认切换' })
  if (confirmButton) {
    fireEvent.click(confirmButton)
    // 等待异步切换流程结束
    await waitFor(() => {
      expect(screen.queryByRole('button', { name: '确认切换' })).not.toBeInTheDocument()
    })
  }
}

describe('GeekModePresets - Toast 提示功能', () => {
  const mockOnLoadPreset = vi.fn()
  const mockOnShowToast = vi.fn()

  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('应该在切换 Custom 预设时显示 "用户配置"', async () => {
    const { bridgeService } = await import('@/services/bridge')
    
    // Mock 返回包含 custom 预设的列表
    const customPreset: GeekPreset = {
      id: CUSTOM_PRESET_ID,
      name: '用户配置',
      description: '当前编辑器中的启动参数',
      args: '--port 8188'
    }
    
    vi.mocked(bridgeService.getGeekPresets).mockResolvedValue([customPreset])

    render(
      <GeekModePresets
        currentArgs="--port 8188"
        currentPresetId={OTHER_PRESET_ID}
        onLoadPreset={mockOnLoadPreset}
        onShowToast={mockOnShowToast}
      />
    )

    // 等待预设加载
    await waitFor(() => {
      expect(screen.getByText('用户配置')).toBeInTheDocument()
    })

    // 点击 Custom 预设卡片（直接切换，无确认框）
    await clickPresetCard('用户配置')

    // 验证 Toast 被调用，显示 "用户配置"
    expect(mockOnShowToast).toHaveBeenCalledWith(
      '已切换到 "用户配置"',
      'success'
    )
  })

  it('应该在切换自定义预设时显示实际名称', async () => {
    const { bridgeService } = await import('@/services/bridge')
    
    // Mock 返回自定义预设
    const customUserPreset: GeekPreset = {
      id: 'preset_123',
      name: '高性能配置',
      description: '适用于高端显卡',
      args: '--highvram --fp16-vae'
    }
    
    vi.mocked(bridgeService.getGeekPresets).mockResolvedValue([customUserPreset])

    render(
      <GeekModePresets
        currentArgs="--port 8188"
        currentPresetId={OTHER_PRESET_ID}
        onLoadPreset={mockOnLoadPreset}
        onShowToast={mockOnShowToast}
      />
    )

    // 等待预设加载
    await waitFor(() => {
      expect(screen.getByText('高性能配置')).toBeInTheDocument()
    })

    // 点击自定义预设卡片，并在确认框中确认
    await clickPresetCard('高性能配置')

    // 验证 Toast 被调用，显示实际名称
    expect(mockOnShowToast).toHaveBeenCalledWith(
      '已切换到 "高性能配置"',
      'success'
    )
  })

  it('应该在预设名称缺失时回退到使用 ID', async () => {
    const { bridgeService } = await import('@/services/bridge')
    
    // Mock 返回名称为空的预设
    const presetWithoutName: GeekPreset = {
      id: 'preset_456',
      name: '',  // 空名称
      description: '测试预设',
      args: '--test'
    }
    
    vi.mocked(bridgeService.getGeekPresets).mockResolvedValue([presetWithoutName])

    const { container } = render(
      <GeekModePresets
        currentArgs="--port 8188"
        currentPresetId={OTHER_PRESET_ID}
        onLoadPreset={mockOnLoadPreset}
        onShowToast={mockOnShowToast}
      />
    )

    // 等待预设加载：名称为空，卡片标题渲染为空字符串
    await waitFor(() => {
      const cards = container.querySelectorAll('.cursor-pointer')
      expect(cards.length).toBeGreaterThan(1)
    })

    // 卡片顺序：第一个是 Custom，第二个是名称为空的预设
    const allCards = container.querySelectorAll('.cursor-pointer')
    fireEvent.click(allCards[1])

    const confirmButton = await screen.findByRole('button', { name: '确认切换' })
    fireEvent.click(confirmButton)

    // 验证 Toast 被调用，使用 ID 作为回退
    await waitFor(() => {
      expect(mockOnShowToast).toHaveBeenCalledWith(
        '已切换到 "preset_456"',
        'success'
      )
    })
  })

  it('应该在 onShowToast 未提供时不报错', async () => {
    const { bridgeService } = await import('@/services/bridge')
    
    const testPreset: GeekPreset = {
      id: 'preset_789',
      name: '测试预设',
      description: '测试描述',
      args: '--test'
    }
    
    vi.mocked(bridgeService.getGeekPresets).mockResolvedValue([testPreset])

    // 不传递 onShowToast prop
    render(
      <GeekModePresets
        currentArgs="--port 8188"
        currentPresetId={OTHER_PRESET_ID}
        onLoadPreset={mockOnLoadPreset}
      />
    )

    // 等待预设加载
    await waitFor(() => {
      expect(screen.getByText('测试预设')).toBeInTheDocument()
    })

    // 点击预设卡片并确认，不应该报错
    await expect(clickPresetCard('测试预设')).resolves.not.toThrow()

    // 验证 onLoadPreset 仍然被调用
    expect(mockOnLoadPreset).toHaveBeenCalledWith('--test', 'preset_789')
  })

  it('应该在所有预设切换时使用 success 类型', async () => {
    const { bridgeService } = await import('@/services/bridge')
    
    const presets: GeekPreset[] = [
      {
        id: CUSTOM_PRESET_ID,
        name: '用户配置',
        description: '当前配置',
        args: '--port 8188'
      },
      {
        id: 'preset_1',
        name: '预设1',
        description: '描述1',
        args: '--test1'
      },
      {
        id: 'preset_2',
        name: '预设2',
        description: '描述2',
        args: '--test2'
      }
    ]
    
    vi.mocked(bridgeService.getGeekPresets).mockResolvedValue(presets)

    render(
      <GeekModePresets
        currentArgs="--port 8188"
        currentPresetId={OTHER_PRESET_ID}
        onLoadPreset={mockOnLoadPreset}
        onShowToast={mockOnShowToast}
      />
    )

    // 等待预设加载
    await waitFor(() => {
      expect(screen.getByText('用户配置')).toBeInTheDocument()
    })

    // 点击每个预设，验证都使用 success 类型
    for (const preset of presets) {
      await clickPresetCard(preset.name)

      // 验证最后一次调用使用 success 类型
      expect(mockOnShowToast).toHaveBeenLastCalledWith(
        expect.stringContaining('已切换到'),
        'success'
      )
    }
  })
})
