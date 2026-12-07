<script setup>
import { computed, ref, watch } from 'vue'
import AppShell from '../components/AppShell.vue'
import Icon from '../components/Icon.vue'
import Queue from './Queue.vue'
import Knowledge from './Knowledge.vue'
import Observability from './Observability.vue'
import { useSession } from '../lib/session.js'

const { session, loading, error, isAdmin, accounts, connect } = useSession(true)

const section = ref('')

const groups = computed(() => {
  if (isAdmin.value) {
    return [
      {
        label: '运营',
        items: [
          { key: 'observability', label: '观测台', icon: 'chart' },
          { key: 'knowledge', label: '知识库', icon: 'file' },
        ],
      },
    ]
  }
  return [
    {
      label: '接待',
      items: [{ key: 'queue', label: '接待队列', icon: 'inbox' }],
    },
  ]
})

const META = {
  queue: { title: '接待队列', subtitle: '接入学员会话、回复并结束接待' },
  observability: { title: '观测台', subtitle: '服务指标、满意度与 Agent 调用轨迹' },
  knowledge: { title: '知识库', subtitle: '维护政策类问答的原文依据' },
}

const meta = computed(() => META[section.value] || { title: '工作台', subtitle: '' })
const roleLabel = computed(() => (isAdmin.value ? '管理员' : '接待客服'))

watch(session, value => {
  if (!value) return
  const keys = groups.value.flatMap(group => group.items.map(item => item.key))
  if (!keys.includes(section.value)) section.value = keys[0]
}, { immediate: true })

watch(isAdmin, () => {
  const keys = groups.value.flatMap(group => group.items.map(item => item.key))
  if (!keys.includes(section.value)) section.value = keys[0]
})
</script>

<template>
  <div v-if="!session" class="boot">
    <div class="card" style="width: min(360px, 92vw)">
      <div class="card-body" style="text-align: center">
        <div class="brand-mark" style="margin: 0 auto 12px">教</div>
        <h2 style="font-size: 15px">教务客服工作台</h2>
        <p v-if="error" class="notice mt-16" style="text-align: left">
          <Icon name="alert" :size="16" />{{ error }}
        </p>
        <p v-else class="small muted mt-8">正在连接演示账号…</p>
        <button class="btn primary block mt-16" :disabled="loading" @click="connect()">
          {{ loading ? '连接中…' : '重新连接' }}
        </button>
      </div>
    </div>
  </div>

  <AppShell v-else :title="meta.title" :subtitle="meta.subtitle" :groups="groups"
            :active="section" :session="session" :accounts="accounts" :role-label="roleLabel"
            @navigate="key => section = key" @switch="connect">
    <Queue v-if="section === 'queue'" :token="session.token" :me="session.id" />
    <Observability v-else-if="section === 'observability'" :token="session.token" />
    <Knowledge v-else-if="section === 'knowledge'" :token="session.token" />
  </AppShell>
</template>

<style scoped>
.boot { min-height: 100vh; display: grid; place-items: center; padding: 20px; }
</style>
