import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, waitFor } from '@testing-library/react'
import { PluginUpdateProgressDialog } from '../PluginUpdateProgressDialog'
import { pluginAPI } from '@/services/PluginAPIService'

vi.mock('@/services/PluginAPIService', () => ({
  pluginAPI: {
    updatePlugin: vi.fn()
  }
}))

vi.mock('@/services/versionApi', () => ({
  switchPluginVersion: vi.fn()
}))

describe('PluginUpdateProgressDialog 防重复触发', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('父组件重渲染导致 onComplete 引用变化时，不会重复调用 updatePlugin', async () => {
    let resolveUpdate!: (value: unknown) => void
    vi.mocked(pluginAPI.updatePlugin).mockReturnValue(
      new Promise((resolve) => {
        resolveUpdate = resolve
      }) as never
    )

    const firstComplete = vi.fn()
    const secondComplete = vi.fn()
    const onOpenChange = vi.fn()

    const { rerender } = render(
      <PluginUpdateProgressDialog
        open
        onOpenChange={onOpenChange}
        pluginName="ComfyUI-KJNodes"
        mode="update"
        onComplete={firstComplete}
      />
    )

    await waitFor(() => {
      expect(pluginAPI.updatePlugin).toHaveBeenCalledTimes(1)
    })

    // 模拟父组件重渲染：每次都是新的内联回调
    for (let i = 0; i < 5; i++) {
      rerender(
        <PluginUpdateProgressDialog
          open
          onOpenChange={onOpenChange}
          pluginName="ComfyUI-KJNodes"
          mode="update"
          onComplete={secondComplete}
        />
      )
    }

    expect(pluginAPI.updatePlugin).toHaveBeenCalledTimes(1)
    expect(pluginAPI.updatePlugin).toHaveBeenCalledWith('ComfyUI-KJNodes', false)

    resolveUpdate({ success: true, message: 'ok', plugin: { name: 'ComfyUI-KJNodes' } })

    await waitFor(() => {
      expect(secondComplete).toHaveBeenCalledTimes(1)
    })
    expect(firstComplete).not.toHaveBeenCalled()
  })

  it('关闭后重新打开会再次触发一次更新，且只触发一次', async () => {
    vi.mocked(pluginAPI.updatePlugin).mockResolvedValue({ success: true, message: 'ok' } as never)
    const onComplete = vi.fn()
    const onOpenChange = vi.fn()

    const { rerender } = render(
      <PluginUpdateProgressDialog
        open
        onOpenChange={onOpenChange}
        pluginName="ComfyUI-KJNodes"
        mode="update"
        onComplete={onComplete}
      />
    )

    await waitFor(() => {
      expect(pluginAPI.updatePlugin).toHaveBeenCalledTimes(1)
    })

    rerender(
      <PluginUpdateProgressDialog
        open={false}
        onOpenChange={onOpenChange}
        pluginName="ComfyUI-KJNodes"
        mode="update"
        onComplete={onComplete}
      />
    )
    rerender(
      <PluginUpdateProgressDialog
        open
        onOpenChange={onOpenChange}
        pluginName="ComfyUI-KJNodes"
        mode="update"
        onComplete={onComplete}
      />
    )

    await waitFor(() => {
      expect(pluginAPI.updatePlugin).toHaveBeenCalledTimes(2)
    })
  })
})
