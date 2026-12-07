<script setup>
import { computed } from 'vue'
import { api, usePolling } from '../lib/api.js'
import StatCard from '../components/StatCard.vue'
import Badge from '../components/Badge.vue'
import Empty from '../components/Empty.vue'
import Icon from '../components/Icon.vue'
import { date, label, money, percent, tone } from '../lib/format.js'

const props = defineProps({ token: String })
const emit = defineEmits(['navigate'])

function normalizeCohorts(payload) {
  const data = payload?.data
  if (!data) return []
  if (Array.isArray(data.list)) return data.list
  return data.cohortId ? [data] : []
}

async function load() {
  const [cohorts, orders, refunds, tickets] = await Promise.all([
    api(props.token, '/education/learning/progress?page=1'),
    api(props.token, '/education/orders?page=1'),
    api(props.token, '/education/after-sales?kind=refund&page=1'),
    api(props.token, '/education/after-sales?kind=ticket&page=1'),
  ])
  return {
    cohorts: normalizeCohorts(cohorts),
    orders: orders?.data?.list || [],
    refunds: refunds?.data?.list || [],
    tickets: tickets?.data?.list || [],
  }
}

const { data, error, loading } = usePolling(load)

const cohorts = computed(() => data.value?.cohorts || [])
const orders = computed(() => data.value?.orders || [])
const refunds = computed(() => data.value?.refunds || [])
const tickets = computed(() => data.value?.tickets || [])

const pendingOrders = computed(() => orders.value.filter(row => row.orderStatusCode === 'pending'))
const activeRefunds = computed(() => refunds.value.filter(row => ['pending', 'approved'].includes(row.refundStatusCode)))
const openTickets = computed(() => tickets.value.filter(row => row.ticketStatus !== 'closed'))
const recentOrders = computed(() => orders.value.slice(0, 5))
</script>

<template>
  <div class="content">
    <p v-if="error" class="notice"><Icon name="alert" :size="16" />{{ error }}</p>

    <div class="stats">
      <StatCard label="我的班次" icon="calendar" :value="cohorts.length" foot="含已完成班次" />
      <StatCard label="待支付订单" icon="receipt" :value="pendingOrders.length"
                :foot="pendingOrders.length ? '可在订单页继续支付' : '暂无待付款'" />
      <StatCard label="处理中退款" icon="refund" :value="activeRefunds.length" foot="审批通过后原路退回" />
      <StatCard label="进行中工单" icon="ticket" :value="openTickets.length" foot="含售后与投诉" />
    </div>

    <div class="card mt-16">
      <div class="card-head">
        <h2>我的班次</h2>
        <span class="hint">点击查看考勤、视频、作业与考试成绩</span>
        <div class="actions">
          <button class="btn ghost sm" @click="emit('navigate', 'cohorts')">
            全部<Icon name="arrow" :size="14" />
          </button>
        </div>
      </div>
      <div v-if="loading && !data" class="card-body">
        <div class="skeleton" style="height: 56px" />
      </div>
      <div v-else-if="!cohorts.length" class="card-body tight">
        <Empty icon="calendar" title="还没有报名任何班次" hint="到课程中心看看在售的课程" />
      </div>
      <ul v-else class="list">
        <li v-for="row in cohorts.slice(0, 4)" :key="row.cohortId" class="list-row row-click"
            @click="emit('navigate', 'cohorts')">
          <div class="list-main">
            <div class="list-title">{{ row.seriesName || row.cohortName }}</div>
            <div class="list-sub">{{ row.cohortName }}</div>
          </div>
          <Badge :value="label(row.enrollStatusCode)" :tone="tone(row.enrollStatusCode)" />
          <span class="small muted">{{ date(row.enrollAt) }}</span>
        </li>
      </ul>
    </div>

    <div class="card">
      <div class="card-head">
        <h2>最近订单</h2>
        <div class="actions">
          <button class="btn ghost sm" @click="emit('navigate', 'orders')">
            全部<Icon name="arrow" :size="14" />
          </button>
        </div>
      </div>
      <div v-if="loading && !data" class="card-body"><div class="skeleton" style="height: 56px" /></div>
      <div v-else-if="!recentOrders.length" class="card-body tight">
        <Empty icon="receipt" title="暂无订单" />
      </div>
      <table v-else class="table">
        <thead>
          <tr><th>订单号</th><th>金额</th><th>状态</th><th class="right">下单时间</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in recentOrders" :key="row.orderId">
            <td class="num">{{ row.orderNo }}</td>
            <td>{{ money(row.payableAmount) }}</td>
            <td><Badge :value="label(row.orderStatusCode)" :tone="tone(row.orderStatusCode)" /></td>
            <td class="right muted small">{{ date(row.createdAt) }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="card">
      <div class="card-head"><h2>需要帮助？</h2><span class="hint">智能助手可以直接查订单、班次和售后进度</span></div>
      <div class="card-body">
        <div class="row wrap">
          <button class="btn primary" @click="emit('navigate', 'chat')">
            <Icon name="chat" :size="16" />咨询智能客服
          </button>
          <button class="btn" @click="emit('navigate', 'refund')">查看退款记录</button>
          <button class="btn" @click="emit('navigate', 'ticket')">查看服务工单</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.list { list-style: none; margin: 0; padding: 0; }
.list-row {
  display: flex; align-items: center; gap: 12px;
  padding: 12px 18px; border-bottom: 1px solid var(--line);
}
.list-row:last-child { border-bottom: 0; }
.list-main { min-width: 0; flex: 1; }
.list-title { font-size: 13.5px; font-weight: 500; }
.list-sub { font-size: 12px; color: var(--text-3); }
</style>
