<script setup>
import { computed, nextTick, ref } from 'vue'
import AppShell from '../components/AppShell.vue'
import Icon from '../components/Icon.vue'
import Overview from './Overview.vue'
import Courses from './Courses.vue'
import Cohorts from './Cohorts.vue'
import Orders from './Orders.vue'
import AfterSales from './AfterSales.vue'
import ChatPanel from './ChatPanel.vue'
import { useSession } from '../lib/session.js'

const { session, loading, error, accounts, connect } = useSession(false)

const section = ref('overview')
const chat = ref(null)

const groups = [
  {
    label: '学习',
    items: [
      { key: 'overview', label: '概览', icon: 'grid' },
      { key: 'courses', label: '课程中心', icon: 'book' },
      { key: 'cohorts', label: '我的班次', icon: 'calendar' },
    ],
  },
  {
    label: '服务',
    items: [
      { key: 'orders', label: '我的订单', icon: 'receipt' },
      { key: 'refund', label: '退款记录', icon: 'refund' },
      { key: 'ticket', label: '服务工单', icon: 'ticket' },
      { key: 'chat', label: '咨询客服', icon: 'chat' },
    ],
  },
]

const META = {
  overview: { title: '概览', subtitle: '你的课程、订单与售后一览' },
  courses: { title: '课程中心', subtitle: '浏览在售课程与班次' },
  cohorts: { title: '我的班次', subtitle: '考勤、视频、作业与考试成绩' },
  orders: { title: '我的订单', subtitle: '订单状态与课程明细' },
  refund: { title: '退款记录', subtitle: '退款申请的审批与到账进度' },
  ticket: { title: '服务工单', subtitle: '售后与投诉的处理进度' },
  chat: { title: '咨询客服', subtitle: '智能助手 7×24 在线，可转人工' },
}

const meta = computed(() => META[section.value] || META.overview)

function go(key) {
  section.value = key
}

async function consult(text) {
  section.value = 'chat'
  await nextTick()
  chat.value?.send(text)
}
</script>

<template>
  <div v-if="!session" class="boot">
    <div class="card" style="width: min(360px, 92vw)">
      <div class="card-body" style="text-align: center">
        <div class="brand-mark" style="margin: 0 auto 12px">教</div>
        <h2 style="font-size: 15px">学员学习中心</h2>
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
            :active="section" :session="session" :accounts="accounts" role-label="学员"
            @navigate="go" @switch="connect">
    <ChatPanel v-if="section === 'chat'" ref="chat" :token="session.token" />
    <Overview v-else-if="section === 'overview'" :token="session.token" @navigate="go" />
    <Courses v-else-if="section === 'courses'" :token="session.token" @consult="consult" />
    <Cohorts v-else-if="section === 'cohorts'" :token="session.token" @consult="consult" />
    <Orders v-else-if="section === 'orders'" :token="session.token" @consult="consult" />
    <AfterSales v-else-if="section === 'refund'" :token="session.token" kind="refund" @consult="consult" />
    <AfterSales v-else-if="section === 'ticket'" :token="session.token" kind="ticket" @consult="consult" />
  </AppShell>
</template>

<style scoped>
.boot { min-height: 100vh; display: grid; place-items: center; padding: 20px; }
</style>
