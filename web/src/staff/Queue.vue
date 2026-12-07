<script setup>
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import { api, usePolling } from '../lib/api.js'
import Badge from '../components/Badge.vue'
import Empty from '../components/Empty.vue'
import Icon from '../components/Icon.vue'
import { label, messageText, relative, tone } from '../lib/format.js'

const props = defineProps({ token: String, me: String })

const filter = ref('waiting')
const selected = ref(null)
const replyText = ref('')
const busy = ref(false)
const failure = ref('')
const scrollBox = ref(null)

const filters = [
  { value: 'waiting', label: '待接入' },
  { value: 'mine', label: '我的接待' },
  { value: 'all', label: '全部' },
]

const { data, error, loading, refresh } = usePolling(
  () => api(props.token, '/handoffs'),
  { token: props.token, interval: 5000, socket: true }
)

const handoffs = computed(() => data.value || [])

const list = computed(() => {
  const rows = handoffs.value
  if (filter.value === 'waiting') return rows.filter(row => row.status === 'WAITING')
  if (filter.value === 'mine') return rows.filter(row => row.status === 'ACTIVE' && row.staff_id === props.me)
  return rows
})

const waitingCount = computed(() => handoffs.value.filter(row => row.status === 'WAITING').length)

const { data: messageData, refresh: refreshMessages } = usePolling(
  () => selected.value
    ? api(props.token, '/handoffs/' + selected.value.id + '/messages')
    : Promise.resolve({ messages: [] }),
  { token: props.token, interval: 3000 }
)

const messages = computed(() => messageData.value?.messages || [])
const canReply = computed(() => selected.value?.status === 'ACTIVE' && selected.value?.staff_id === props.me)

watch(() => messages.value.length, () => nextTick(scroll))

function scroll() {
  const box = scrollBox.value
  if (box) box.scrollTop = box.scrollHeight
}

function select(row) {
  selected.value = row
  refreshMessages()
  nextTick(scroll)
}

async function accept() {
  if (!selected.value || busy.value) return
  busy.value = true
  failure.value = ''
  try {
    await api(props.token, '/handoffs/' + selected.value.id + '/accept', {})
    await refresh()
    selected.value = handoffs.value.find(row => row.id === selected.value.id) || selected.value
  } catch (e) {
    failure.value = e.message
  } finally {
    busy.value = false
  }
}

async function reply() {
  const content = replyText.value.trim()
  if (!content || busy.value || !canReply.value) return
  busy.value = true
  failure.value = ''
  try {
    await api(props.token, '/handoffs/' + selected.value.id + '/messages', { text: content })
    replyText.value = ''
    await refreshMessages()
    nextTick(scroll)
  } catch (e) {
    failure.value = e.message
  } finally {
    busy.value = false
  }
}

async function resolve() {
  if (!selected.value || busy.value) return
  busy.value = true
  failure.value = ''
  try {
    await api(props.token, '/handoffs/' + selected.value.id + '/resolve', {})
    selected.value = null
    await refresh()
  } catch (e) {
    failure.value = e.message
  } finally {
    busy.value = false
  }
}

function onKeydown(event) {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    reply()
  }
}

onUnmounted(() => { selected.value = null })
</script>

<template>
  <div class="queue">
    <aside class="queue-side">
      <div class="queue-head">
        <div class="row" style="gap: 4px">
          <button v-for="item in filters" :key="item.value" class="btn sm"
                  :class="filter === item.value ? 'primary' : 'ghost'" @click="filter = item.value">
            {{ item.label }}
            <span v-if="item.value === 'waiting' && waitingCount" class="nav-count">{{ waitingCount }}</span>
          </button>
        </div>
      </div>

      <p v-if="error" class="notice" style="margin: 10px"><Icon name="alert" :size="16" />{{ error }}</p>

      <div v-if="loading && !data" style="padding: 12px">
        <div class="skeleton" style="height: 58px" />
      </div>
      <Empty v-else-if="!list.length" icon="inbox"
             :title="filter === 'waiting' ? '队列已清空' : '暂无会话'"
             :hint="filter === 'waiting' ? '有学员转人工时会出现在这里' : ''" />
      <div v-else class="queue-list">
        <button v-for="row in list" :key="row.id" class="queue-item"
                :class="{ active: selected?.id === row.id }" @click="select(row)">
          <div class="row">
            <span class="avatar" style="width: 24px; height: 24px; font-size: 11px">
              {{ String(row.user_id).slice(-2) }}
            </span>
            <strong style="font-size: 13px">学员 {{ row.user_id }}</strong>
            <span class="spacer" />
            <Badge :value="label(row.status)" :tone="tone(row.status)" />
          </div>
          <p class="queue-summary">{{ row.summary }}</p>
          <div class="small muted">
            {{ relative(row.created_at) }}
            <template v-if="row.status === 'ACTIVE' && row.staff_id"> · {{ row.staff_id }}</template>
          </div>
        </button>
      </div>
    </aside>

    <section class="chat-main">
      <template v-if="selected">
        <header class="chat-head">
          <Icon name="user" :size="16" />
          <strong style="font-size: 13.5px">学员 {{ selected.user_id }}</strong>
          <Badge :value="label(selected.status)" :tone="tone(selected.status)" />
          <span class="spacer" />
          <button v-if="selected.status === 'WAITING'" class="btn primary sm" :disabled="busy" @click="accept">
            <Icon name="check" :size="14" />接入
          </button>
          <button v-if="canReply" class="btn sm" :disabled="busy" @click="resolve">结束接待</button>
        </header>

        <div ref="scrollBox" class="chat-scroll">
          <div class="thread">
            <div class="summary-card">
              <div class="small muted">转人工摘要</div>
              <p style="margin: 6px 0 0; font-size: 13px">{{ selected.summary }}</p>
            </div>
            <!-- 客服视角：学员与智能助手在左，自己发出的消息在右 -->
            <div v-for="(row, index) in messages" :key="row.message_id || index" class="msg"
                 :class="{ user: row.role === 'HUMAN' }">
              <div class="msg-avatar">{{ row.role === 'USER' ? '学' : row.role === 'HUMAN' ? '客' : '智' }}</div>
              <div style="min-width: 0">
                <div class="bubble">
                  <span v-if="row.content?.object_type" class="badge brand">
                    {{ row.content.label || row.content.object_id }}
                  </span>
                  <span v-else style="white-space: pre-wrap">{{ messageText(row.content) }}</span>
                </div>
                <div class="msg-time">{{ relative(row.created_at) }}</div>
              </div>
            </div>
          </div>
        </div>

        <div class="composer">
          <div class="composer-inner">
            <p v-if="failure" class="notice" style="margin-bottom: 8px"><Icon name="alert" :size="16" />{{ failure }}</p>
            <div v-if="!canReply" class="small muted" style="padding-bottom: 8px">
              {{ selected.status === 'WAITING' ? '接入后即可回复学员。' : '该会话由其他客服接待中。' }}
            </div>
            <div class="composer-box">
              <textarea v-model="replyText" rows="1" :disabled="!canReply || busy"
                        placeholder="回复学员，Enter 发送，Shift + Enter 换行" @keydown="onKeydown" />
              <button class="btn primary" :disabled="!canReply || busy || !replyText.trim()" @click="reply">
                <Icon name="send" :size="15" />发送
              </button>
            </div>
          </div>
        </div>
      </template>

      <div v-else class="center-fill">
        <Empty icon="chat" title="选择左侧会话开始接待"
               hint="学员发送「转人工」或情绪激烈时会自动进入队列" />
      </div>
    </section>
  </div>
</template>

<style scoped>
.queue { display: grid; grid-template-columns: 320px minmax(0, 1fr); height: calc(100vh - 57px); }
.queue-side { border-right: 1px solid var(--line); background: var(--surface); display: flex; flex-direction: column; overflow: hidden; }
.queue-head { padding: 12px; border-bottom: 1px solid var(--line); }
.queue-list { flex: 1; overflow-y: auto; padding: 8px; }
.queue-item {
  display: block; width: 100%; padding: 10px 12px; margin-bottom: 4px;
  border: 1px solid transparent; border-radius: var(--radius-sm);
  background: transparent; text-align: left; cursor: pointer;
}
.queue-item:hover { background: var(--surface-2); }
.queue-item.active { background: var(--brand-soft); border-color: #d6e2fb; }
.queue-summary {
  margin: 6px 0 4px; font-size: 12.5px; color: var(--text-2);
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}
.summary-card {
  padding: 12px 14px; background: var(--surface);
  border: 1px solid var(--line); border-radius: var(--radius-sm);
}
@media (max-width: 900px) {
  .queue { grid-template-columns: 1fr; }
  .queue-side { display: none; }
}
</style>
