/** 统一的后端调用封装与轮询组合式函数。 */

import { onMounted, onUnmounted, ref } from 'vue'

export async function api(token, path, body, options = {}) {
  const method = options.method || (body === undefined ? 'GET' : 'POST')
  const response = await fetch('/api/v1' + path, {
    method,
    headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(options.timeout || 15000)
  })
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}))
    const message = typeof detail.detail === 'string' ? detail.detail
      : Array.isArray(detail.detail) ? detail.detail.map(item => item.msg).join('；')
        : `请求失败（HTTP ${response.status}）`
    throw Error(message)
  }
  return response.status === 204 ? null : response.json()
}

/** 文件上传：不能手工设置 Content-Type，浏览器需要自己补 boundary。 */
export async function upload(token, path, file) {
  const form = new FormData()
  form.append('file', file)
  const response = await fetch('/api/v1' + path, {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + token },
    body: form,
    signal: AbortSignal.timeout(60000)
  })
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}))
    throw Error(typeof detail.detail === 'string' ? detail.detail : `上传失败（HTTP ${response.status}）`)
  }
  return response.json()
}

/**
 * 跟进一条消息的回复进度。
 *
 * 服务端推送的是真实处理阶段（received / querying），校验通过后一次性下发完整内容。
 * 不做假的逐字流式 —— ai-service 必须拿到完整回复才能跑事实校验与语义护栏。
 *
 * @returns {Promise<{message_id:string, content:object}|null>} 超时未完成时返回 null
 */
export async function followReply(token, messageId, signal, onStatus) {
  const response = await fetch('/api/v1/chat/messages/' + encodeURIComponent(messageId) + '/stream', {
    headers: { Authorization: 'Bearer ' + token, Accept: 'text/event-stream' },
    signal
  })
  if (!response.ok) throw Error('回复连接中断')

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += value
      let end
      while ((end = buffer.indexOf('\n\n')) !== -1) {
        const block = buffer.slice(0, end)
        buffer = buffer.slice(end + 2)
        const name = block.split('\n').find(line => line.startsWith('event: '))?.slice(7)
        const data = block.split('\n').find(line => line.startsWith('data: '))?.slice(6)
        if (!data) continue
        const payload = JSON.parse(data)
        if (name === 'status') onStatus?.(payload.text)
        if (name === 'done') return payload
        if (name === 'pending') return null
      }
    }
  } finally {
    reader.releaseLock()
  }
  return null
}

/**
 * 拉取 + 定时轮询 + WebSocket 触发刷新。
 * WebSocket 只负责"有变化了去拉一次"，真实数据永远走 HTTP，避免两套数据源。
 */
export function usePolling(load, { token = '', interval = 0, socket = false } = {}) {
  const data = ref(null)
  const error = ref('')
  const loading = ref(true)
  let timer, ws, active = true, sequence = 0

  async function refresh() {
    const id = ++sequence
    try {
      const value = await load()
      if (active && id === sequence) { data.value = value; error.value = '' }
    } catch (e) {
      if (active && id === sequence) error.value = e.message
    } finally {
      if (active && id === sequence) loading.value = false
    }
  }

  function schedule() {
    if (interval > 0 && active) timer = setTimeout(async () => { await refresh(); schedule() }, interval)
  }

  onMounted(() => {
    refresh().then(schedule)
    if (!socket || !token) return
    const url = new URL('/api/v1/realtime', location.href)
    url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
    ws = new WebSocket(url)
    ws.onopen = () => ws.send(JSON.stringify({ token }))
    ws.onmessage = () => refresh()
  })

  onUnmounted(() => { active = false; clearTimeout(timer); ws?.close() })

  return { data, error, loading, refresh }
}
