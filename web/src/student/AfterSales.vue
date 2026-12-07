<script setup>
import { computed } from 'vue'
import { api, usePolling } from '../lib/api.js'
import Badge from '../components/Badge.vue'
import Empty from '../components/Empty.vue'
import Icon from '../components/Icon.vue'
import { date, dateTime, label, money, tone } from '../lib/format.js'

const props = defineProps({ token: String, kind: { type: String, default: 'refund' } })
const emit = defineEmits(['consult'])

const isRefund = computed(() => props.kind === 'refund')

const { data, error, loading, refresh } = usePolling(
  () => api(props.token, `/education/after-sales?kind=${props.kind}&page=1`),
  { interval: 0 }
)

const list = computed(() => data.value?.data?.list || [])
</script>

<template>
  <div class="content">
    <div class="card">
      <div class="card-head">
        <h2>{{ isRefund ? '退款记录' : '服务工单' }}</h2>
        <span class="hint">{{ isRefund ? '审批通过后原路退回，通常 1-3 个工作日到账' : '售后、投诉与退款工单的处理进度' }}</span>
        <div class="actions">
          <button class="btn ghost sm" @click="refresh"><Icon name="refresh" :size="14" />刷新</button>
          <button class="btn primary sm" @click="emit('consult', isRefund ? '我要退款' : '我要提交工单')">
            <Icon name="plus" :size="14" />{{ isRefund ? '申请退款' : '提交工单' }}
          </button>
        </div>
      </div>

      <p v-if="error" class="notice" style="margin: 16px"><Icon name="alert" :size="16" />{{ error }}</p>

      <div v-if="loading && !data" class="card-body"><div class="skeleton" style="height: 72px" /></div>
      <div v-else-if="!list.length" class="card-body tight">
        <Empty :icon="isRefund ? 'refund' : 'ticket'"
               :title="isRefund ? '还没有退款申请' : '还没有服务工单'"
               :hint="isRefund ? '在咨询窗口发送「我要退款」即可发起' : '在咨询窗口发送「我要提交工单」即可发起'" />
      </div>

      <table v-else-if="isRefund" class="table">
        <thead>
          <tr><th>退款单号</th><th>申请金额</th><th>已批金额</th><th>状态</th><th class="right">申请时间</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in list" :key="row.refundRequestId">
            <td class="num">{{ row.refundNo }}</td>
            <td>{{ money(row.applyAmount) }}</td>
            <td class="muted">{{ money(row.approvedAmount) }}</td>
            <td><Badge :value="label(row.refundStatusCode)" :tone="tone(row.refundStatusCode)" /></td>
            <td class="right muted small">{{ dateTime(row.appliedAt) }}</td>
          </tr>
        </tbody>
      </table>

      <table v-else class="table">
        <thead>
          <tr><th>工单号</th><th>类型</th><th>标题</th><th>状态</th><th class="right">提交时间</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in list" :key="row.ticketId">
            <td class="num">{{ row.ticketNo }}</td>
            <td><Badge :value="label(row.ticketType)" /></td>
            <td>{{ row.title }}</td>
            <td><Badge :value="label(row.ticketStatus)" :tone="tone(row.ticketStatus)" /></td>
            <td class="right muted small">{{ date(row.openedAt) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
