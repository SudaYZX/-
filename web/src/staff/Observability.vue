<script setup>
import { computed, ref } from 'vue'
import { api, usePolling } from '../lib/api.js'
import StatCard from '../components/StatCard.vue'
import Badge from '../components/Badge.vue'
import Empty from '../components/Empty.vue'
import Icon from '../components/Icon.vue'
import Drawer from '../components/Drawer.vue'
import Stars from '../components/Stars.vue'
import { dateTime, label, tone } from '../lib/format.js'

const props = defineProps({ token: String })

const traceId = ref('')
const trace = ref(null)
const traceError = ref('')
const traceLoading = ref(false)

async function load() {
  const [chat, agent, runs] = await Promise.all([
    api(props.token, '/admin/metrics'),
    api(props.token, '/observability/admin/metrics'),
    api(props.token, '/observability/runs'),
  ])
  return { chat, agent, runs: runs || [] }
}

const { data, error, loading, refresh } = usePolling(load, { interval: 15000 })

const chat = computed(() => data.value?.chat || {})
const agent = computed(() => data.value?.agent || {})
const runs = computed(() => data.value?.runs || [])
const csat = computed(() => chat.value.csat || {})
const totalTokens = computed(() => Number(agent.value.input_tokens || 0) + Number(agent.value.output_tokens || 0))

async function openTrace(id) {
  traceId.value = id
  trace.value = null
  traceError.value = ''
  traceLoading.value = true
  try {
    trace.value = await api(props.token, '/observability/runs/' + encodeURIComponent(id))
  } catch (e) {
    traceError.value = e.message
  } finally {
    traceLoading.value = false
  }
}
</script>

<template>
  <div class="content">
    <p v-if="error" class="notice"><Icon name="alert" :size="16" />{{ error }}</p>

    <div class="stats">
      <StatCard label="会话总数" icon="chat" :value="chat.conversations ?? '—'" />
      <StatCard label="待接入" icon="inbox" :value="chat.queued ?? '—'" foot="转人工排队中" />
      <StatCard label="人工接待中" icon="user" :value="chat.human ?? '—'" />
      <StatCard label="已结束工单" icon="check" :value="chat.resolved ?? '—'" />
    </div>

    <div class="card mt-16">
      <div class="card-head">
        <h2>学员满意度</h2>
        <span class="hint">学员在会话结束前对服务打分（1-5 分）</span>
        <div class="actions">
          <button class="btn ghost sm" @click="refresh"><Icon name="refresh" :size="14" />刷新</button>
        </div>
      </div>
      <div class="card-body">
        <div v-if="!csat.count" class="small muted">还没有收到评价。</div>
        <div v-else class="row wrap" style="gap: 28px">
          <div>
            <div style="font-size: 28px; font-weight: 600; line-height: 1.2">{{ csat.average }}</div>
            <Stars :model-value="Math.round(csat.average)" readonly :size="15" />
            <div class="small muted mt-8">{{ csat.count }} 条评价</div>
          </div>
          <div style="flex: 1; min-width: 220px">
            <div v-for="score in [5, 4, 3, 2, 1]" :key="score" class="row" style="gap: 8px; margin-bottom: 6px">
              <span class="small muted" style="width: 28px">{{ score }} 分</span>
              <div class="meter" style="flex: 1">
                <i :style="{ width: ((csat.distribution?.[score] || 0) / csat.count * 100) + '%' }" />
              </div>
              <span class="small muted" style="width: 28px; text-align: right">
                {{ csat.distribution?.[score] || 0 }}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="stats mt-16">
      <StatCard label="Agent 调用次数" icon="spark" :value="agent.agent_runs ?? '—'" />
      <StatCard label="平均耗时" icon="clock" :value="Math.round(agent.average_latency_ms || 0)"
                foot="毫秒 / 次" />
      <StatCard label="输入 Token" icon="arrow" :value="Number(agent.input_tokens || 0).toLocaleString()" />
      <StatCard label="输出 Token" icon="arrow" :value="Number(agent.output_tokens || 0).toLocaleString()"
                :foot="`合计 ${totalTokens.toLocaleString()}`" />
    </div>

    <div class="card">
      <div class="card-head">
        <h2>最近调用轨迹</h2>
        <span class="hint">点开可以看意图、工具调用与校验结果</span>
      </div>
      <div v-if="loading && !data" class="card-body"><div class="skeleton" style="height: 64px" /></div>
      <div v-else-if="!runs.length" class="card-body tight">
        <Empty icon="chart" title="还没有调用记录" hint="在学员端发起一次咨询就会产生轨迹" />
      </div>
      <table v-else class="table">
        <thead>
          <tr><th>轨迹</th><th>回复类型</th><th>模型</th><th class="right">耗时</th><th class="right">Token</th><th class="right">时间</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in runs" :key="row.id" class="row-click" @click="openTrace(row.id)">
            <td class="num small">{{ row.id.slice(0, 14) }}…</td>
            <td><Badge :value="label(row.state)" :tone="tone(row.state)" /></td>
            <td class="small muted">{{ row.model_name }}</td>
            <td class="right small">{{ row.latency_ms ?? '—' }} ms</td>
            <td class="right small muted">{{ (row.input_tokens || 0) + (row.output_tokens || 0) }}</td>
            <td class="right small muted">{{ dateTime(row.created_at) }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <Drawer v-if="traceId" :title="'轨迹 ' + traceId.slice(0, 12)" @close="traceId = ''">
      <div v-if="traceError" class="notice"><Icon name="alert" :size="16" />{{ traceError }}</div>
      <div v-else-if="traceLoading" class="skeleton" style="height: 120px" />
      <div v-else-if="trace" class="stack">
        <dl class="kv">
          <dt>回复类型</dt><dd>{{ label(trace.run.state) }}</dd>
          <dt>提示词版本</dt><dd>{{ trace.run.prompt_version }}</dd>
          <dt>耗时</dt><dd>{{ trace.run.latency_ms ?? '—' }} ms</dd>
          <dt>Token</dt><dd>入 {{ trace.run.input_tokens }} / 出 {{ trace.run.output_tokens }}</dd>
        </dl>
        <div>
          <h3 style="font-size: 13px; margin-bottom: 8px">工具调用（{{ trace.tool_calls.length }}）</h3>
          <div v-if="!trace.tool_calls.length" class="small muted">本轮没有调用工具。</div>
          <div v-for="call in trace.tool_calls" :key="call.tool_call_id" class="call">
            <div class="row">
              <strong style="font-size: 12.5px">{{ call.tool_name }}</strong>
              <Badge :value="call.success ? '成功' : '失败'" :tone="call.success ? 'ok' : 'danger'" />
              <span class="spacer" />
              <span class="small muted">{{ call.latency_ms ?? '—' }} ms</span>
            </div>
            <pre class="args">{{ JSON.stringify(call.arguments, null, 2) }}</pre>
          </div>
        </div>
        <div>
          <h3 style="font-size: 13px; margin-bottom: 8px">最终回复</h3>
          <pre class="args">{{ JSON.stringify(trace.run.outcome, null, 2) }}</pre>
        </div>
      </div>
    </Drawer>
  </div>
</template>

<style scoped>
.call { padding: 10px 12px; border: 1px solid var(--line); border-radius: var(--radius-sm); margin-bottom: 8px; }
.args {
  margin: 8px 0 0; padding: 8px 10px; background: var(--surface-2);
  border-radius: 6px; font-family: var(--mono); font-size: 11.5px;
  white-space: pre-wrap; word-break: break-all; max-height: 220px; overflow: auto;
}
</style>
