import { render, screen, fireEvent } from '@testing-library/react'
import { describe, it, expect, vi } from 'vitest'
import { AuxiliarySection } from '../AuxiliarySection'

describe('AuxiliarySection - 上传大小上限', () => {
  const baseConfig = {
    previewMethod: 'auto',
    previewSize: 512,
    maxUploadSize: 102400,
    safeMode: false,
    enableManager: false,
    disableMetadata: false,
    logLevel: 'INFO',
  } as any

  it('默认显示 102400，修改后回调 maxUploadSize', () => {
    const onConfigChange = vi.fn()
    render(<AuxiliarySection config={baseConfig} onConfigChange={onConfigChange} />)

    const input = screen.getByPlaceholderText('102400')
    expect(input).toHaveValue(102400)

    fireEvent.change(input, { target: { value: '500' } })
    expect(onConfigChange).toHaveBeenCalledWith({ maxUploadSize: 500 })
  })

  it('配置缺失时回退到默认值 102400', () => {
    const onConfigChange = vi.fn()
    const config = { ...baseConfig }
    delete config.maxUploadSize
    render(<AuxiliarySection config={config} onConfigChange={onConfigChange} />)

    expect(screen.getByPlaceholderText('102400')).toHaveValue(102400)
  })
})
