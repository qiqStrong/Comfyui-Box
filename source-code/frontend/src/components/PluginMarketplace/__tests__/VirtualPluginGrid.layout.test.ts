/**
 * VirtualPluginGrid 卡片尺寸回归测试
 *
 * CARD_CONFIG.HEIGHT 是写死的行高，卡片内容一旦超出就会被裁掉。
 * 这里用「带 source badge 的插件」做上界校验：卡片内容实测高度必须小于等于行高。
 */

import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const gridSource = readFileSync(
  resolve(__dirname, '../VirtualPluginGrid.tsx'),
  'utf-8'
)

const cardSource = readFileSync(
  resolve(__dirname, '../PluginCard.tsx'),
  'utf-8'
)

/** 从源码里读出 CARD_CONFIG.HEIGHT 的实际值 */
function readCardHeight(): number {
  const match = gridSource.match(/HEIGHT:\s*(\d+)/)
  if (!match) throw new Error('未能从 VirtualPluginGrid.tsx 解析出 CARD_CONFIG.HEIGHT')
  return Number(match[1])
}

/**
 * 卡片内容的估算高度（px）。故意偏保守：宁可高估，避免漏判裁切。
 * 计算依据见下方各注释，来源是 PluginCard.tsx 的实际类名。
 */
function estimateCardContentHeight(): number {
  let total = 0

  // 外层 p-4：上下各 16px
  total += 32

  // 标题行 h3 text-sm（14px 字号，leading-normal 约 20px）+ flex items-start
  total += 20

  // gap-2：标题与 badge 之间
  total += 8

  // source badge 行：py-0.5 + text-[11px] + border ≈ 20px
  if (cardSource.includes("plugin.source === 'extended'")) {
    total += 20
    // badge 与描述之间 gap-2
    total += 8
  }

  // 描述块：2 行 line-clamp（min-h-8 = 32px）+ gap-1 4px + 阅读详情按钮约 16px
  total += 32 + 4 + 16

  // 描述与 meta 之间的 gap-2
  total += 8

  // meta 网格：border-t pt-2 9px + 2 行（每行约 16px）+ gap-y-1 4px
  total += 9 + 32 + 4

  // 底部按钮栏：py-3 上下各 12px + size=sm 按钮约 32px
  total += 12 + 32 + 12

  return total
}

describe('VirtualPluginGrid 卡片尺寸', () => {
  it('应该能容纳带 source badge 的插件卡片（拓展检索 / 社区插件）', () => {
    const rowHeight = readCardHeight()
    const contentHeight = estimateCardContentHeight()

    expect(rowHeight).toBeGreaterThanOrEqual(contentHeight)
  })

  it('行高不应低于 250px 的历史值', () => {
    expect(readCardHeight()).toBeGreaterThanOrEqual(250)
  })

  it('卡片应该声明 extended source badge', () => {
    // 拓展检索结果必须能被视觉区分，否则用户无法判断来源
    expect(cardSource).toContain("plugin.source === 'extended'")
  })
})
