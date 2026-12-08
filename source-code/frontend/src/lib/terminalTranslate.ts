/**
 * 终端日志翻译的提示词构造
 *
 * 单独抽出来是为了可测：提示词里「保留命令/路径原样」这类要求一旦丢了，
 * 译文就会把 `pip install xxx` 翻译成中文，用户照着改配置必然出错。
 */

/** 翻译要求：技术内容保持原样，只翻自然语言部分 */
const TRANSLATE_INSTRUCTION = [
  '请把下面这条 ComfyUI 运行日志翻译成简体中文。',
  '要求：保留命令、路径、包名、错误类型和数字原样，不要解释，只输出译文。',
].join('\n')

/**
 * 构造发送给 AI 助手的翻译请求。
 *
 * @param message 单条日志正文
 * @returns 完整提示词；message 为空时只返回要求部分（避免发一条空请求）
 */
export function buildTranslatePrompt(message: string): string {
  const body = (message || '').trim()
  if (!body) return TRANSLATE_INSTRUCTION
  return `${TRANSLATE_INSTRUCTION}\n\n${body}`
}
