/** 展示层格式化与状态映射。 */

const LABELS = {
  // 订单
  pending: '待支付', paid: '已支付', completed: '已完成', cancelled: '已取消',
  refunded: '已退款', partial_refunded: '部分退款', closed: '已关闭',
  // 退款
  approved: '已通过', rejected: '已拒绝', processing: '处理中',
  // 工单
  open: '待处理', resolved: '已解决', submitted: '已提交',
  // 履约
  active: '在读', in_progress: '进行中',
  // 授课形式
  online_live: '在线直播', online_recorded: '录播课程',
  offline_face_to_face: '线下面授', hybrid: '混合授课',
  // 考勤
  present: '出勤', absent: '缺勤', leave: '请假',
  // 作业
  corrected: '已批改', expired_unsubmitted: '逾期未交',
  // 会话
  AI: '智能助手', QUEUED: '排队中', HUMAN: '人工接待', CLOSED: '已结束',
  // 工单状态
  WAITING: '待接入', ACTIVE: '接待中', RESOLVE: '已结束',
}

const TONES = {
  paid: 'ok', completed: 'ok', approved: 'ok', resolved: 'ok', present: 'ok', corrected: 'ok',
  AI: 'info', ACTIVE: 'ok', RESOLVE: '',
  ANSWER: 'ok', COMPLETED: 'ok',
  CLARIFY: 'warn', DECLINE: 'warn', RUNNING: 'warn',
  pending: 'warn', processing: 'warn', submitted: 'warn', in_progress: 'warn', open: 'warn',
  QUEUED: 'warn', WAITING: 'warn', partial_refunded: 'warn', leave: 'warn',
  rejected: 'danger', cancelled: '', closed: '', absent: 'danger', refunded: '',
  expired_unsubmitted: 'danger', HUMAN: 'brand', CLOSED: '', FAILED: 'danger',
  REQUEST_HANDOFF: 'brand',
}

export const label = value => LABELS[value] || value || '—'
export const tone = value => TONES[value] ?? ''

export const money = value => (value == null ? '—' : '¥' + Number(value).toFixed(2))

export function date(value) {
  if (!value) return '—'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return String(value).slice(0, 10)
  return parsed.toLocaleDateString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit' })
}

export function dateTime(value) {
  if (!value) return '—'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return String(value)
  return parsed.toLocaleString('zh-CN', {
    month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit'
  })
}

export function relative(value) {
  if (!value) return '—'
  const diff = Date.now() - new Date(value).getTime()
  if (Number.isNaN(diff)) return '—'
  if (diff < 60_000) return '刚刚'
  if (diff < 3_600_000) return Math.floor(diff / 60_000) + ' 分钟前'
  if (diff < 86_400_000) return Math.floor(diff / 3_600_000) + ' 小时前'
  return Math.floor(diff / 86_400_000) + ' 天前'
}

export function percent(part, total) {
  if (!total) return 0
  return Math.min(100, Math.round((Number(part || 0) / Number(total)) * 100))
}

export function duration(seconds) {
  const total = Number(seconds || 0)
  if (total < 60) return total + ' 秒'
  const minutes = Math.floor(total / 60)
  if (minutes < 60) return minutes + ' 分钟'
  return Math.floor(minutes / 60) + ' 小时 ' + (minutes % 60) + ' 分'
}

export function messageText(content) {
  if (!content) return ''
  if (typeof content === 'string') return content
  return content.text || content.label || ''
}
