<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from '../lib/api.js'
import Drawer from '../components/Drawer.vue'
import Badge from '../components/Badge.vue'
import Icon from '../components/Icon.vue'
import { label, money } from '../lib/format.js'

const props = defineProps({ token: String, id: String })
const emit = defineEmits(['close', 'done'])

const data = ref(null)
const itemId = ref(null)
const refundId = ref(null)
const amount = ref('')
const busy = ref(false)
const error = ref('')

const NAMES = { refund: '退款申请', ticket: '服务工单', cancel_order: '取消订单' }

const items = computed(() => {
  const detail = data.value
  if (!detail) return []
  const task = detail.task
  return detail.order.items.filter(item =>
    task.kind !== 'refund' || item.refundableAmount > 0 || item.orderItemId === task.submission?.itemId)
})
const item = computed(() => items.value.find(row => row.orderItemId === itemId.value))
const refunds = computed(() => data.value?.refunds?.filter(row => row.itemId === itemId.value) || [])

const canSubmit = computed(() => {
  const task = data.value?.task
  if (!task || busy.value) return false
  if (task.submission) return true
  if (task.kind === 'cancel_order') return data.value.order.orderStatusCode === 'pending'
  if (!item.value) return false
  if (task.kind === 'refund') return Number(amount.value) > 0
  if (task.category === 'refund') return Boolean(refundId.value)
  return true
})

function selectItem() {
  amount.value = item.value?.refundableAmount ?? ''
  refundId.value = null
}

async function load() {
  error.value = ''
  try {
    data.value = await api(props.token, '/chat/tasks/' + props.id)
    const saved = data.value.task.submission
    itemId.value = saved?.itemId ?? (items.value.length === 1 ? items.value[0].orderItemId : null)
    selectItem()
    if (saved) { amount.value = saved.amount; refundId.value = saved.refundId }
  } catch (e) {
    error.value = e.message
  }
}

onMounted(load)

async function submit() {
  if (!canSubmit.value) return
  busy.value = true
  error.value = ''
  try {
    const task = data.value.task
    await api(props.token, '/chat/tasks/' + props.id + '/confirm', {
      itemId: task.kind === 'cancel_order' ? null : itemId.value,
      amount: task.kind === 'refund' ? String(amount.value) : null,
      refundId: task.kind === 'ticket' && task.category === 'refund' ? refundId.value : null
    })
    emit('done')
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Drawer :title="data ? NAMES[data.task.kind] : '核对并办理'"
          :subtitle="data ? '订单 ' + data.task.orderNo : ''" @close="emit('close')">
    <div v-if="error" class="notice"><Icon name="alert" :size="16" />{{ error }}</div>
    <button v-if="!data && error" class="btn mt-16" @click="load">重新加载</button>

    <div v-if="!data && !error" class="stack">
      <div class="skeleton" style="height: 60px" />
      <div class="skeleton" style="height: 120px" />
    </div>

    <div v-if="data" class="stack">
      <div class="summary">
        <div class="row">
          <Badge :value="label(data.task.category)" tone="brand" />
          <span class="spacer" />
          <span class="small muted">{{ data.task.orderNo }}</span>
        </div>
        <p class="small" style="margin: 8px 0 0; color: var(--text-2)">{{ data.task.description }}</p>
      </div>

      <div v-if="data.task.submission" class="notice info">
        <Icon name="clock" :size="16" />上次提交正在核实，点击下方按钮重取回执。
      </div>

      <div v-if="data.task.kind !== 'cancel_order'" class="field">
        <label>课程明细</label>
        <select v-model="itemId" class="select" :disabled="busy || Boolean(data.task.submission)" @change="selectItem">
          <option :value="null" disabled>请选择订单明细</option>
          <option v-for="row in items" :key="row.orderItemId" :value="row.orderItemId">
            {{ row.itemName }} · {{ money(row.payableAmount) }}
          </option>
        </select>
        <div v-if="!items.length" class="small muted">这笔订单没有可申请退款的明细。</div>
      </div>

      <div v-if="data.task.kind === 'refund'" class="field">
        <label>申请金额（元）</label>
        <input v-model="amount" class="input" type="number" min="0.01" step="0.01"
               :max="item?.refundableAmount" :disabled="busy || Boolean(data.task.submission)" />
        <div v-if="item" class="small muted">最多可退 {{ money(item.refundableAmount) }}</div>
      </div>

      <div v-if="data.task.kind === 'ticket' && data.task.category === 'refund'" class="field">
        <label>关联退款申请</label>
        <select v-model="refundId" class="select" :disabled="busy || Boolean(data.task.submission)">
          <option :value="null" disabled>请选择退款申请</option>
          <option v-for="row in refunds" :key="row.refundId" :value="row.refundId">{{ row.refundNo }}</option>
        </select>
        <div v-if="item && !refunds.length" class="small muted">这笔明细还没有可关联的退款申请。</div>
      </div>

      <div v-if="data.task.kind === 'cancel_order'" class="notice info">
        <Icon name="alert" :size="16" />只有待支付订单可以取消，取消后不可恢复。
      </div>
    </div>

    <template #footer>
      <button class="btn block" :disabled="busy" @click="emit('close')">返回对话</button>
      <button class="btn primary block" :disabled="!canSubmit" @click="submit">
        {{ busy ? '正在提交…' : data?.task?.submission ? '重取办理回执' : '确认提交' }}
      </button>
    </template>
  </Drawer>
</template>

<style scoped>
.summary {
  padding: 12px 14px; border: 1px solid var(--line);
  border-radius: var(--radius-sm); background: var(--surface-2);
}
</style>
