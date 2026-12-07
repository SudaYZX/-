<script setup>
import { computed, ref, watch } from 'vue'
import { api, usePolling } from '../lib/api.js'
import Badge from '../components/Badge.vue'
import Empty from '../components/Empty.vue'
import Icon from '../components/Icon.vue'
import Drawer from '../components/Drawer.vue'
import { date, label, money } from '../lib/format.js'

const props = defineProps({ token: String })
const emit = defineEmits(['consult'])

const keyword = ref('')
const query = ref('')
const page = ref(1)
const detail = ref(null)
const detailLoading = ref(false)
const detailError = ref('')

let timer
watch(keyword, value => {
  clearTimeout(timer)
  timer = setTimeout(() => { query.value = value.trim(); page.value = 1 }, 300)
})

const { data, error, loading } = usePolling(
  () => api(props.token, `/education/products?query=${encodeURIComponent(query.value)}&page=${page.value}`),
  { interval: 0 }
)

const list = computed(() => data.value?.data?.list || [])
const total = computed(() => data.value?.data?.total || 0)
const pages = computed(() => Math.max(1, Math.ceil(total.value / 20)))

async function open(row) {
  detailLoading.value = true
  detailError.value = ''
  detail.value = { seriesId: row.seriesId, seriesName: row.seriesName, cohorts: [] }
  try {
    const payload = await api(props.token, '/education/products/' + row.seriesId)
    detail.value = payload.data
  } catch (e) {
    detailError.value = e.message
  } finally {
    detailLoading.value = false
  }
}

function go(delta) {
  page.value = Math.min(pages.value, Math.max(1, page.value + delta))
}
</script>

<template>
  <div class="content">
    <div class="card">
      <div class="card-head">
        <div class="search" style="max-width: 320px; width: 100%">
          <Icon name="search" :size="15" />
          <input v-model="keyword" class="input" placeholder="搜索课程名称，例如 Python" />
        </div>
        <span class="hint">共 {{ total }} 门在售课程</span>
        <div class="actions">
          <button class="btn ghost sm" @click="go(-1)" :disabled="page <= 1">上一页</button>
          <span class="small muted">{{ page }} / {{ pages }}</span>
          <button class="btn ghost sm" @click="go(1)" :disabled="page >= pages">下一页</button>
        </div>
      </div>

      <p v-if="error" class="notice" style="margin: 16px"><Icon name="alert" :size="16" />{{ error }}</p>

      <div v-if="loading && !data" class="card-body">
        <div class="skeleton" style="height: 72px" />
      </div>
      <div v-else-if="!list.length" class="card-body tight">
        <Empty icon="book" title="没有找到匹配的课程" hint="换个关键词试试，或直接问智能客服" />
      </div>
      <div v-else class="course-grid">
        <article v-for="row in list" :key="row.seriesId" class="course" @click="open(row)">
          <div class="course-cover">{{ (row.seriesName || '课').slice(0, 1) }}</div>
          <div class="course-body">
            <div class="course-title">{{ row.seriesName }}</div>
            <div class="row small muted">
              <Badge :value="label(row.deliveryModeCode)" />
              <span v-if="row.reviewCount">★ {{ row.avgScore.toFixed(1) }} · {{ row.reviewCount }} 条评价</span>
            </div>
          </div>
          <Icon name="arrow" :size="15" />
        </article>
      </div>
    </div>

    <Drawer v-if="detail" :title="detail.seriesName || '课程详情'" subtitle="课程内容与在售班次"
            @close="detail = null">
      <div v-if="detailError" class="notice"><Icon name="alert" :size="16" />{{ detailError }}</div>
      <div v-else class="stack">
        <div class="row wrap">
          <Badge v-if="detail.deliveryModeCode" :value="label(detail.deliveryModeCode)" tone="brand" />
          <Badge v-if="detail.reviewCount" :value="`★ ${Number(detail.avgScore || 0).toFixed(1)}（${detail.reviewCount}）`" />
        </div>
        <p v-if="detail.description" class="small" style="margin: 0; color: var(--text-2); line-height: 1.75">
          {{ detail.description }}
        </p>
        <div>
          <div class="row" style="margin-bottom: 8px">
            <h3 style="font-size: 13px">在售班次</h3>
            <span class="small muted">{{ detail.cohorts?.length || 0 }} 个</span>
          </div>
          <div v-if="detailLoading" class="skeleton" style="height: 60px" />
          <div v-else-if="!detail.cohorts?.length" class="small muted">暂无剩余名额的班次，可咨询客服。</div>
          <ul v-else class="cohort-list">
            <li v-for="cohort in detail.cohorts" :key="cohort.cohortId">
              <div class="row">
                <strong style="font-size: 13px">{{ cohort.cohortName }}</strong>
                <span class="spacer" />
                <span style="font-weight: 600">{{ money(cohort.salePrice) }}</span>
              </div>
              <div class="small muted">
                {{ date(cohort.startDate) }} 开课 · {{ cohort.headTeacherName || '待定' }}
                <template v-if="cohort.campusName"> · {{ cohort.campusName }}</template>
              </div>
            </li>
          </ul>
        </div>
      </div>
      <template #footer>
        <button class="btn primary block" @click="emit('consult', `我想了解《${detail.seriesName}》的班次和价格`)">
          <Icon name="chat" :size="15" />咨询这门课
        </button>
      </template>
    </Drawer>
  </div>
</template>

<style scoped>
.course-grid {
  display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr));
  gap: 12px; padding: 16px;
}
.course {
  display: flex; align-items: center; gap: 12px; padding: 12px 14px;
  border: 1px solid var(--line); border-radius: var(--radius-sm);
  cursor: pointer; transition: border-color .12s, background .12s;
}
.course:hover { background: var(--surface-2); border-color: var(--line-strong); }
.course-cover {
  width: 38px; height: 38px; flex: none; border-radius: 9px;
  display: grid; place-items: center;
  background: var(--brand-soft); color: var(--brand); font-weight: 600;
}
.course-body { flex: 1; min-width: 0; }
.course-title {
  font-size: 13.5px; font-weight: 500; margin-bottom: 4px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.cohort-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.cohort-list li { padding: 10px 12px; border: 1px solid var(--line); border-radius: var(--radius-sm); }
</style>
