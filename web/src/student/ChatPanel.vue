<script setup>
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import { api, followReply, usePolling } from '../lib/api.js'
import TaskReview from './TaskReview.vue'
import Stars from '../components/Stars.vue'
import Badge from '../components/Badge.vue'
import Icon from '../components/Icon.vue'
import Empty from '../components/Empty.vue'
import { renderMarkdown } from '../lib/markdown.js'
import { label, messageText, relative, tone } from '../lib/format.js'

const props = defineProps({ token: String })

const viewing = ref('')
const text = ref('')
const sending = ref(false)
const status = ref('')
const failure = ref('')
const taskId = ref('')
const pending = ref(null)
const scrollBox = ref(null)
const ratingScore = ref(0)
const ratingComment = ref('')
const ratingBusy = ref(false)
const ratingDone = ref(false)

let controller

const { data, error, loading, refresh } = usePolling(
  () => api(props.token, '/chat/history' + (viewing.value ? '?conversation_id=' + viewing.value : '')),
  { token: props.token, interval: 5000, socket: true }
)

const messages = computed(() => data.value?.messages || [])
const conversations = computed(() => data.value?.conversations || [])
const activeId = computed(() => data.value?.conversation_id || '')
const viewingId = computed(() => data.value?.viewing_conversation_id || activeId.value)
const isViewingHistory = computed(() => Boolean(activeId.value) && viewingId.value !== activeId.value)
const queue = computed(() => data.value?.queue || null)
const rating = computed(() => data.value?.rating || null)

const viewingMode = computed(() => {
  if (viewingId.value === activeId.value) return data.value?.conversation_mode || 'AI'
  return conversations.value.find(row => row.id === viewingId.value)?.mode || 'CLOSED'
})

const thread = computed(() => {
  const rows = [...messages.value]
  if (pending.value) rows.push(pending.value)
  return rows
})

const canRate = computed(() =>
  !isViewingHistory.value && messages.value.length >= 2 && viewingMode.value !== 'QUEUED')

watch(() => thread.value.length, () => nextTick(scroll))
watch(() => viewing.value, () => nextTick(scroll))
watch(rating, value => {
  if (value) { ratingScore.value = value.score; ratingComment.value = value.comment || '' }
}, { immediate: true })

function scroll() {
  const box = scrollBox.value
  if (box) box.scrollTop = box.scrollHeight
}

function newId() {
  return 'msg-' + (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2))
}

async function send(preset) {
  const content = String(preset ?? text.value).trim()
  if (!content || sending.value || isViewingHistory.value) return
  text.value = ''
  failure.value = ''
  sending.value = true
  status.value = '已发送，正在处理…'
  pending.value = { role: 'USER', content: { text: content }, created_at: new Date().toISOString() }
  const messageId = newId()
  controller?.abort()
  controller = new AbortController()
  try {
    await api(props.token, '/chat/messages', {
      message_id: messageId,
      conversation_id: activeId.value || undefined,
      type: 'text',
      content: { text: content },
    })
    const reply = await followReply(props.token, messageId, controller.signal, value => { status.value = value })
    if (reply?.content?.page_action?.task_id) taskId.value = reply.content.page_action.task_id
  } catch (e) {
    if (!controller.signal.aborted) failure.value = e.message
  } finally {
    pending.value = null
    sending.value = false
    status.value = ''
    await refresh()
    nextTick(scroll)
  }
}

async function pick(choice) {
  if (sending.value || isViewingHistory.value) return
  failure.value = ''
  sending.value = true
  pending.value = { role: 'USER', content: { label: choice.label }, created_at: new Date().toISOString() }
  try {
    await api(props.token, '/chat/messages', {
      message_id: newId(),
      type: 'object',
      content: choice,
    })
  } catch (e) {
    failure.value = e.message
  } finally {
    pending.value = null
    sending.value = false
    await refresh()
    nextTick(scroll)
  }
}

async function newConversation() {
  try {
    await api(props.token, '/chat/conversations', {})
    viewing.value = ''
    await refresh()
  } catch (e) {
    failure.value = e.message
  }
}

async function resume(id) {
  try {
    await api(props.token, '/chat/conversations/' + id + '/resume', {})
    viewing.value = ''
    await refresh()
  } catch (e) {
    failure.value = e.message
  }
}

async function submitRating() {
  if (!ratingScore.value || ratingBusy.value) return
  ratingBusy.value = true
  try {
    await api(props.token, `/chat/conversations/${viewingId.value}/rating`, {
      score: ratingScore.value,
      comment: ratingComment.value.trim() || null,
    })
    ratingDone.value = true
    await refresh()
  } catch (e) {
    failure.value = e.message
  } finally {
    ratingBusy.value = false
  }
}

function onKeydown(event) {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    send()
  }
}

function autoGrow(event) {
  const el = event.target
  el.style.height = 'auto'
  el.style.height = Math.min(el.scrollHeight, 132) + 'px'
}

function bubbleClass(row) {
  return row.role === 'USER' ? 'user' : ''
}

function roleName(row) {
  return row.role === 'USER' ? '我' : row.role === 'HUMAN' ? '人工客服' : '智能助手'
}

onUnmounted(() => controller?.abort())

defineExpose({ send, newConversation })
</script>

<template>
  <div class="chat-layout">
    <aside class="chat-side">
      <div class="chat-side-head">
        <button class="btn primary block sm" @click="newConversation">
          <Icon name="plus" :size="14" />新建会话
        </button>
      </div>
      <div style="flex: 1; overflow-y: auto; padding: 8px">
        <button v-for="row in conversations" :key="row.id" class="session"
                :class="{ active: row.id === viewingId }" @click="viewing = row.id === activeId ? '' : row.id">
          <div class="session-title">{{ row.title }}</div>
          <div class="session-time">
            {{ relative(row.lastActiveAt) }}
            <template v-if="row.id === activeId"> · 当前</template>
          </div>
        </button>
      </div>
    </aside>

    <section class="chat-main">
      <header class="chat-head">
        <Icon name="chat" :size="16" />
        <strong style="font-size: 13.5px">智能客服</strong>
        <Badge :value="label(viewingMode)" :tone="tone(viewingMode)" />
        <span class="spacer" />
        <span v-if="queue?.position" class="small muted">
          排队中 · 前面还有 {{ queue.position - 1 }} 位
        </span>
        <button class="btn ghost sm" @click="refresh"><Icon name="refresh" :size="14" /></button>
      </header>

      <div v-if="isViewingHistory" class="notice info" style="margin: 12px 20px 0">
        <Icon name="clock" :size="16" />
        正在查看历史会话，仅可阅读。
        <span class="spacer" />
        <button class="btn sm" @click="resume(viewingId)">继续此会话</button>
      </div>

      <div ref="scrollBox" class="chat-scroll">
        <div class="thread">
          <div v-if="loading && !data" class="stack">
            <div class="skeleton" style="height: 54px; width: 60%" />
            <div class="skeleton" style="height: 54px; width: 46%; margin-left: auto" />
          </div>

          <Empty v-else-if="!thread.length" icon="chat" title="有什么可以帮您？"
                 hint="试试：查一下我的订单 / 我在 Python 全栈的学习进度 / 我要退款">
            <div class="row wrap" style="justify-content: center">
              <button class="choice" @click="send('查一下我的订单')">查一下我的订单</button>
              <button class="choice" @click="send('我的学习进度怎么样')">我的学习进度</button>
              <button class="choice" @click="send('退款政策是什么')">退款政策</button>
            </div>
          </Empty>

          <div v-for="row in thread" :key="row.message_id || row.id" class="msg" :class="bubbleClass(row)">
            <div class="msg-avatar">{{ roleName(row).slice(0, 1) }}</div>
            <div style="min-width: 0">
              <div class="bubble">
                <template v-if="row.content?.object_type">
                  <span class="badge brand">{{ row.content.label || row.content.object_id }}</span>
                </template>
                <div v-else v-html="renderMarkdown(messageText(row.content))" />
                <div v-if="row.content?.choices?.length" class="choices">
                  <button v-for="choice in row.content.choices" :key="choice.object_id"
                          class="choice" :disabled="sending || isViewingHistory" @click="pick(choice)">
                    {{ choice.label }}
                  </button>
                </div>
                <div v-if="row.content?.page_action?.task_id" style="margin-top: 10px">
                  <button class="btn primary sm" @click="taskId = row.content.page_action.task_id">
                    <Icon name="check" :size="14" />{{ row.content.page_action.label || '核对并办理' }}
                  </button>
                </div>
              </div>
              <div class="msg-time">{{ relative(row.created_at) }}</div>
            </div>
          </div>

          <div v-if="sending && !pending" class="msg">
            <div class="msg-avatar">智</div>
            <div class="bubble">
              <span class="typing"><i /><i /><i /></span>
              <span class="small muted" style="margin-left: 8px">{{ status || '正在处理…' }}</span>
            </div>
          </div>

          <div v-if="canRate" class="card" style="box-shadow: none">
            <div class="card-body">
              <div class="row">
                <strong style="font-size: 13px">这次服务满意吗？</strong>
                <span class="spacer" />
                <span v-if="rating" class="small muted">已评价</span>
              </div>
              <div class="row mt-8">
                <Stars v-model="ratingScore" />
                <span class="spacer" />
                <button class="btn primary sm" :disabled="!ratingScore || ratingBusy" @click="submitRating">
                  {{ ratingBusy ? '提交中…' : rating ? '更新评价' : '提交评价' }}
                </button>
              </div>
              <input v-model="ratingComment" class="input mt-8" maxlength="200"
                     placeholder="补充一句（可选）" :disabled="ratingBusy" />
            </div>
          </div>
        </div>
      </div>

      <div class="composer">
        <div class="composer-inner">
          <p v-if="failure" class="notice" style="margin-bottom: 8px"><Icon name="alert" :size="16" />{{ failure }}</p>
          <div class="composer-box">
            <textarea v-model="text" rows="1" :disabled="sending || isViewingHistory"
                      :placeholder="isViewingHistory ? '历史会话仅可阅读' : '描述你的问题，Enter 发送，Shift + Enter 换行'"
                      @keydown="onKeydown" @input="autoGrow" />
            <button class="btn primary" :disabled="sending || isViewingHistory || !text.trim()" @click="send()">
              <Icon name="send" :size="15" />发送
            </button>
          </div>
        </div>
      </div>
    </section>

    <TaskReview v-if="taskId" :token="token" :id="taskId"
                @close="taskId = ''" @done="taskId = ''; refresh()" />
  </div>
</template>
