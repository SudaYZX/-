<script setup>
import { computed, ref } from 'vue'
import { api, usePolling } from '../lib/api.js'
import Badge from '../components/Badge.vue'
import Empty from '../components/Empty.vue'
import Icon from '../components/Icon.vue'
import Drawer from '../components/Drawer.vue'
import { date, dateTime, label, money, tone } from '../lib/format.js'

const props = defineProps({ token: String })
const emit = defineEmits(['consult'])

const status = ref('')
const detail = ref(null)
const loadingDetail = ref(false)
const detailError = ref('')

const filters = [
  { value: '', label: '全部' },
  { value: 'pending', label: '待支付' },
  { value: 'paid', label: '已支付' },
  { value: 'refunded', label: '已退款' },
]

const { data, error, loading, refresh } = usePolling(
  () => api(props.token, `/education/orders?page=1${status.value ? '&status=' + status.value : ''}`),
  { interval: 0 }
)

const list = computed(() => data.value?.data?.list || [])

async function open(row) {
  loadingDetail.value = true
  detailError.value = ''
  detail.value = { orderNo: row.orderNo, items: [] }
  try {
    const payload = await api(props.token, '/education/orders/' + row.orderNo)
    detail.value = payload.data
  } catch (e) {
    detailError.value = e.message
  } finally {
    loadingDetail.value = false
  }
}
</script>

<template>
  <div class="content">
    <div class="card">
      <div class="card-head">
        <div class="row" style="gap: 6px">
          <button v-for="item in filters" :key="item.value" class="btn sm"
                  :class="status === item.value ? 'primary' : 'ghost'" @click="status = item.value">
            {{ item.label }}
          </button>
        </div>
        <span class="hint">{{ list.length }} 条</span>
        <div class="actions">
          <button class="btn ghost sm" @click="refresh"><Icon name="refresh" :size="14" />刷新</button>
        </div>
      </div>

      <p v-if="error" class="notice" style="margin: 16px"><Icon name="alert" :size="16" />{{ error }}</p>

      <div v-if="loading && !data" class="card-body"><div class="skeleton" style="height: 72px" /></div>
      <div v-else-if="!list.length" class="card-body tight">
        <Empty icon="receipt" title="没有符合条件的订单" />
      </div>
      <table v-else class="table">
        <thead>
          <tr><th>订单号</th><th>应付</th><th>实付</th><th>状态</th><th class="right">下单时间</th><th class="right">操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in list" :key="row.orderId">
            <td class="num">{{ row.orderNo }}</td>
            <td>{{ money(row.payableAmount) }}</td>
            <td class="muted">{{ money(row.paidAmount) }}</td>
            <td><Badge :value="label(row.orderStatusCode)" :tone="tone(row.orderStatusCode)" /></td>
            <td class="right muted small">{{ date(row.createdAt) }}</td>
            <td class="right"><button class="btn ghost sm" @click="open(row)">详情</button></td>
          </tr>
        </tbody>
      </table>
    </div>

    <Drawer v-if="detail" :title="'订单 ' + detail.orderNo" @close="detail = null">
      <div v-if="detailError" class="notice"><Icon name="alert" :size="16" />{{ detailError }}</div>
      <div v-else-if="loadingDetail" class="stack">
        <div class="skeleton" style="height: 88px" />
        <div class="skeleton" style="height: 120px" />
      </div>
      <div v-else class="stack">
        <div class="row wrap">
          <Badge :value="label(detail.orderStatusCode)" :tone="tone(detail.orderStatusCode)" />
          <Badge v-if="detail.paymentSummary?.paymentStatusCode
                       && detail.paymentSummary.paymentStatusCode !== detail.orderStatusCode"
                 :value="'支付 ' + label(detail.paymentSummary.paymentStatusCode)" />
        </div>

        <dl class="kv">
          <dt>课程总额</dt><dd>{{ money(detail.totalAmount) }}</dd>
          <dt>优惠</dt><dd>{{ money(detail.discountAmount) }}</dd>
          <dt>应付</dt><dd><strong>{{ money(detail.payableAmount) }}</strong></dd>
          <dt>已付</dt><dd>{{ money(detail.paidAmount) }}</dd>
          <dt>支付时间</dt><dd>{{ dateTime(detail.paymentSummary?.paidAt) }}</dd>
          <template v-if="detail.refundSummary?.refundRequestCount">
            <dt>退款笔数</dt><dd>{{ detail.refundSummary.refundRequestCount }} 笔</dd>
            <dt>已退金额</dt><dd>{{ money(detail.refundSummary.refundAmount) }}</dd>
          </template>
        </dl>

        <div>
          <h3 style="font-size: 13px; margin-bottom: 8px">课程明细</h3>
          <ul class="items">
            <li v-for="item in detail.items" :key="item.orderItemId">
              <div class="row">
                <span style="font-weight: 500">{{ item.itemName }}</span>
                <span class="spacer" />
                <span>{{ money(item.payableAmount) }}</span>
              </div>
              <div class="row small muted mt-8">
                <Badge :value="label(item.orderItemStatusCode)" :tone="tone(item.orderItemStatusCode)" />
                <span>可退 {{ money(item.refundableAmount) }}</span>
                <span>服务期 {{ item.servicePeriodDays }} 天</span>
              </div>
            </li>
          </ul>
        </div>
      </div>
      <template #footer>
        <button class="btn block" @click="emit('consult', `帮我查下订单 ${detail.orderNo}`)">
          <Icon name="chat" :size="15" />就这笔订单咨询
        </button>
        <button v-if="detail.orderStatusCode === 'paid'" class="btn primary block"
                @click="emit('consult', '我要退款')">
          <Icon name="refund" :size="15" />申请退款
        </button>
      </template>
    </Drawer>
  </div>
</template>

<style scoped>
.items { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.items li { padding: 10px 12px; border: 1px solid var(--line); border-radius: var(--radius-sm); }
</style>
