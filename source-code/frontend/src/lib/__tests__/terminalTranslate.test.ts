/**
 * terminalTranslate 单元测试
 *
 * 对应缺陷：终端右键「翻译」此前只弹一句「翻译功能开发中」，
 * 现在走 AI 助手链路。提示词内容必须保证技术细节不被翻译掉。
 */

import { describe, it, expect } from 'vitest'
import { buildTranslatePrompt } from '../terminalTranslate'

describe('buildTranslatePrompt', () => {
  it('包含翻译要求与日志正文', () => {
    const prompt = buildTranslatePrompt('ERROR: pip install torch failed')

    expect(prompt).toContain('翻译成简体中文')
    expect(prompt).toContain('ERROR: pip install torch failed')
  })

  it('要求保留命令、路径、包名等技术内容', () => {
    const prompt = buildTranslatePrompt('ModuleNotFoundError: No module named torch')

    expect(prompt).toContain('命令')
    expect(prompt).toContain('路径')
    expect(prompt).toContain('包名')
    expect(prompt).toContain('只输出译文')
  })

  it('正文为空时不追加空行', () => {
    const prompt = buildTranslatePrompt('   ')

    expect(prompt.endsWith('只输出译文。')).toBe(true)
    expect(prompt).not.toContain('\n\n\n')
  })

  it('去掉正文首尾空白', () => {
    const prompt = buildTranslatePrompt('  \n  some log line  \n  ')

    expect(prompt.endsWith('some log line')).toBe(true)
  })

  it('多行日志原样保留换行', () => {
    const prompt = buildTranslatePrompt('line one\nline two')

    expect(prompt).toContain('line one\nline two')
  })
})
