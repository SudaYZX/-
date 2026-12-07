<script setup>
import { computed, ref, watch } from 'vue'
import { api, usePolling } from '../lib/api.js'
import Badge from '../components/Badge.vue'
import Empty from '../components/Empty.vue'
import Icon from '../components/Icon.vue'
import Drawer from '../components/Drawer.vue'
import { date, duration, label, percent, tone } from '../lib/format.js'

const props = defineProps({ token: String })
const emit = defineEmits(['consult'])

const keyword = ref('')
const query = ref('')
const progress = ref(null)
const loadingProgress = ref(false)
const progressError = ref('')

let timer
watch(keyword, value => {
  clearTimeout(timer)
  timer = setTimeout(() => { query.value = value.trim() }, 300)
})

const { data, error, loading } = usePolling(
  () => api(props.token, `/education/learning/progress?query=${encodeURIComponent(query.value)}&page=1`),
  { interval: 0 }
)

const list = computed(() => {
  const payload = data.value?.data
  if (!payload) return []
  if (Array.isArray(payload.list)) return payload.list
  return payload.cohortId ? [payload] : []
})

async function open(row) {
  loadingProgress.value = true
  progressError.value = ''
  progress.value = { cohortId: row.cohortId, cohortName: row.cohortName, seriesName: row.seriesName }
  try {
    const payload = await api(props.token, '/education/learning/progress?cohort_id=' + row.cohortId)
    progress.value = payload.data
  } catch (e) {
    progressError.value = e.message
  } finally {
    loadingProgress.value = false
  }
}

const meters = computed(() => {
  const detail = progress.value
  if (!detail?.attendance) return []
  return [
    { name: '出勤', part: detail.attendance.presentCount, total: detail.attendance.totalSessions },
    { name: '视频', part: detail.video.completedVideos, total: detail.video.totalVideos },
    { name: '作业', part: detail.homework.submittedCount, total: detail.homework.totalHomeworks },
    { name: '考试', part: detail.exam.submittedCount, total: detail.exam.totalExams },
  ]
})
</script>

<template>
  <div class="content">
    <div class="card">
      <div class="card-head">
        <div class="search" style="max-width: 320px; width: 100%">
          <Icon name="search" :size="15" />
          <input v-model="keyword" class="input" placeholder="搜索课程或班次名称" />
        </div>
        <span class="hint">{{ list.length }} 个班次</span>
      </div>

      <p v-if="error" class="notice" style="margin: 16px"><Icon name="alert" :size="16" />{{ error }}</p>

      <div v-if="loading && !data" class="card-body"><div class="skeleton" style="height: 72px" /></div>
      <div v-else-if="!list.length" class="card-body tight">
        <Empty icon="calendar" title="还没有报名班次" hint="到课程中心选一门课，或让客服帮你查" />
      </div>
      <table v-else class="table">
        <thead>
          <tr><th>课程 / 班次</th><th>报名状态</th><th class="right">报名时间</th><th class="right">操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in list" :key="row.cohortId">
            <td>
              <div style="font-weight: 500">{{ row.seriesName }}</div>
              <div class="small muted">{{ row.cohortName }}</div>
            </td>
            <td><Badge :value="label(row.enrollStatusCode)" :tone="tone(row.enrollStatusCode)" /></td>
            <td class="right muted small">{{ date(row.enrollAt) }}</td>
            <td class="right">
              <button class="btn ghost sm" @click="open(row)">查看进度</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <Drawer v-if="progress" :title="progress.seriesName || '学习进度'"
            :subtitle="progress.cohortName" @close="progress = null">
      <div v-if="progressError" class="notice"><Icon name="alert" :size="16" />{{ progressError }}</div>
      <div v-else-if="loadingProgress" class="stack">
        <div class="skeleton" style="height: 64px" />
        <div class="skeleton" style="height: 160px" />
      </div>
      <div v-else class="stack">
        <div class="grid-2">
          <div v-for="meter in meters" :key="meter.name" class="metric">
            <div class="row small">
              <span class="muted">{{ meter.name }}</span>
              <span class="spacer" />
              <strong>{{ meter.part }} / {{ meter.total }}</strong>
            </div>
            <div class="meter mt-8" :class="percent(meter.part, meter.total) < 40 ? 'warn' : ''">
              <i :style="{ width: percent(meter.part, meter.total) + '%' }" />
            </div>
          </div>
        </div>

        <div class="row small muted">
          <Icon name="clock" :size="14" />
          累计观看 {{ duration(progress.video?.watchedSeconds) }}
          <template v-if="progress.homework?.expiredUnsubmittedCount">
            · 逾期未交 {{ progress.homework.expiredUnsubmittedCount }} 次
          </template>
        </div>

        <div>
          <h3 style="font-size: 13px; margin-bottom: 8px">考试成绩</h3>
          <div v-if="!progress.exam?.scores?.length" class="small muted">还没有已批改的考试。</div>
          <table v-else class="table" style="border: 1px solid var(--line); border-radius: var(--radius-sm)">
            <thead><tr><th>考试</th><th class="right">得分</th><th class="right">满分</th></tr></thead>
            <tbody>
              <tr v-for="(score, index) in progress.exam.scores" :key="index">
                <td>{{ score.examName }}</td>
                <td class="right">{{ score.score }}</td>
                <td class="right muted">{{ score.totalScore }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <template #footer>
        <button class="btn primary block" @click="emit('consult', `我在${progress.cohortName}的学习进度怎么样？`)">
          <Icon name="chat" :size="15" />问问客服
        </button>
      </template>
    </Drawer>
  </div>
</template>

<style scoped>
.metric { padding: 12px; border: 1px solid var(--line); border-radius: var(--radius-sm); }
</style>
