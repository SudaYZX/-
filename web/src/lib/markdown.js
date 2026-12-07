import MarkdownIt from 'markdown-it'
import DOMPurify from 'dompurify'

// 智能客服回复会输出加粗、列表、表格等 Markdown 语法，气泡需要按富文本渲染。
// 解析结果按原文缓存，避免流式追加时每一帧重复解析同一段文本。
const md = new MarkdownIt({
  html: false,      // 源文本中的裸 HTML 一律转义，杜绝注入入口
  linkify: true,    // 自动识别网址
  breaks: true,     // 单个换行即换行，贴合对话气泡的阅读习惯
  typographer: false
})

// 外链一律新窗口打开，并切断 opener 引用。
const defaultLinkOpen =
  md.renderer.rules.link_open ||
  ((tokens, idx, options, env, self) => self.renderToken(tokens, idx, options))

md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
  tokens[idx].attrSet('target', '_blank')
  tokens[idx].attrSet('rel', 'noopener noreferrer')
  return defaultLinkOpen(tokens, idx, options, env, self)
}

// DOMPurify 配置：允许 Markdown 产出的语义标签，其余一律剥离。
const PURIFY_CONFIG = {
  ALLOWED_TAGS: [
    'p', 'br', 'hr', 'strong', 'b', 'em', 'i', 'del', 's', 'code', 'pre',
    'blockquote', 'ul', 'ol', 'li', 'a', 'table', 'thead', 'tbody', 'tr',
    'th', 'td', 'span', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'
  ],
  ALLOWED_ATTR: ['href', 'title', 'target', 'rel', 'class'],
  // 只放行 http/https/mailto，阻断 javascript: 与 data: 协议。
  ALLOWED_URI_REGEXP: /^(?:https?|mailto):/i
}

const cache = new Map()
const CACHE_LIMIT = 300

/**
 * 把一段 Markdown 文本渲染为经过消毒的 HTML 字符串。
 * @param {unknown} source 原始回复文本
 * @returns {string} 可安全交给 v-html 的 HTML
 */
export function renderMarkdown(source) {
  if (source == null) return ''
  const text = String(source)
  if (!text.trim()) return ''

  const hit = cache.get(text)
  if (hit !== undefined) return hit

  let html
  try {
    html = DOMPurify.sanitize(md.render(text), PURIFY_CONFIG)
  } catch {
    // 解析异常时退化为纯文本，保证内容仍可阅读。
    return escapeHtml(text)
  }

  // 简单的先进先出淘汰，避免长会话无限增长。
  if (cache.size >= CACHE_LIMIT) cache.delete(cache.keys().next().value)
  cache.set(text, html)
  return html
}

function escapeHtml(text) {
  return text.replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[ch]))
}
