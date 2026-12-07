<script setup>
import { computed, ref } from 'vue'
import { api, upload, usePolling } from '../lib/api.js'
import Empty from '../components/Empty.vue'
import Icon from '../components/Icon.vue'
import { dateTime } from '../lib/format.js'

const props = defineProps({ token: String })

const busy = ref(false)
const failure = ref('')
const notice = ref('')
const fileInput = ref(null)

const { data, error, loading, refresh } = usePolling(
  () => api(props.token, '/observability/knowledge'),
  { interval: 0 }
)

const documents = computed(() => data.value || [])

async function pick(event) {
  const file = event.target.files?.[0]
  if (!file) return
  busy.value = true
  failure.value = ''
  notice.value = ''
  try {
    const result = await upload(props.token, '/observability/knowledge/upload', file)
    notice.value = `《${result.file_name}》已切分为 ${result.chunks} 个片段`
    await refresh()
  } catch (e) {
    failure.value = e.message
  } finally {
    busy.value = false
    if (fileInput.value) fileInput.value.value = ''
  }
}
</script>

<template>
  <div class="content">
    <div class="card">
      <div class="card-head">
        <h2>知识库</h2>
        <span class="hint">上传平台规则、退款政策等 PDF，智能助手回答政策类问题时会引用</span>
        <div class="actions">
          <input ref="fileInput" type="file" accept="application/pdf" hidden @change="pick" />
          <button class="btn primary sm" :disabled="busy" @click="fileInput?.click()">
            <Icon name="upload" :size="14" />{{ busy ? '上传中…' : '上传 PDF' }}
          </button>
        </div>
      </div>

      <p v-if="failure" class="notice" style="margin: 16px"><Icon name="alert" :size="16" />{{ failure }}</p>
      <p v-if="notice" class="notice info" style="margin: 16px"><Icon name="check" :size="16" />{{ notice }}</p>
      <p v-if="error" class="notice" style="margin: 16px"><Icon name="alert" :size="16" />{{ error }}</p>

      <div v-if="loading && !data" class="card-body"><div class="skeleton" style="height: 64px" /></div>
      <div v-else-if="!documents.length" class="card-body tight">
        <Empty icon="file" title="知识库还是空的" hint="上传一份 PDF 后，政策类问题就能引用原文回答" />
      </div>
      <ul v-else class="docs">
        <li v-for="doc in documents" :key="doc.file_name">
          <div class="doc-icon"><Icon name="file" :size="16" /></div>
          <div style="min-width: 0; flex: 1">
            <div class="row">
              <strong style="font-size: 13.5px">{{ doc.file_name }}</strong>
              <span class="badge">{{ doc.chunks }} 个片段</span>
            </div>
            <p class="doc-preview">{{ doc.preview }}</p>
            <div class="small muted">{{ dateTime(doc.created_at) }}</div>
          </div>
        </li>
      </ul>
    </div>
  </div>
</template>

<style scoped>
.docs { list-style: none; margin: 0; padding: 0; }
.docs li { display: flex; gap: 12px; padding: 14px 18px; border-bottom: 1px solid var(--line); }
.docs li:last-child { border-bottom: 0; }
.doc-icon {
  width: 32px; height: 32px; flex: none; border-radius: 8px;
  display: grid; place-items: center; background: var(--brand-soft); color: var(--brand);
}
.doc-preview {
  margin: 6px 0; font-size: 12.5px; color: var(--text-2);
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}
</style>
