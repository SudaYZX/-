/** 本地演示会话：向 Vite 插件换取一个短期 JWT。 */

import { computed, onMounted, onUnmounted, ref } from 'vue'

const STUDENT_ACCOUNTS = ['386', '573', '366']
const STAFF_ACCOUNTS = ['edu-staff-01', 'edu-admin-01']

export function useSession(staff = false) {
  const accounts = staff ? STAFF_ACCOUNTS : STUDENT_ACCOUNTS
  const preference = staff ? 'education.staff' : 'education.learner'
  const session = ref(null)
  const loading = ref(true)
  const error = ref('')
  const isAdmin = computed(() => session.value?.role === 'admin')

  let timer, controller

  async function connect(id) {
    clearTimeout(timer)
    controller?.abort()
    controller = new AbortController()
    loading.value = true
    error.value = ''
    try {
      const response = await fetch('/api/v1/portal/session', {
        method: 'POST',
        cache: 'no-store',
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)]),
        headers: id ? { 'X-Demo-Account': id } : {}
      })
      const result = await response.json()
      if (!response.ok || !result.token) throw Error(result.detail || '暂时无法连接测试账号。')
      const allowed = staff ? ['staff', 'admin'] : ['user']
      if (!allowed.includes(result.role)) throw Error('当前账号与此入口不匹配。')
      session.value = result
      sessionStorage.setItem(preference, result.id)
      if (result.expiresAt) {
        timer = setTimeout(() => connect(result.id), Math.max(1000, result.expiresAt - Date.now() - 60000))
      }
    } catch (e) {
      if (controller.signal.aborted) return
      error.value = e.message
    } finally {
      loading.value = false
    }
  }

  onMounted(() => {
    const saved = sessionStorage.getItem(preference)
    connect(accounts.includes(saved) ? saved : undefined)
  })
  onUnmounted(() => { clearTimeout(timer); controller?.abort() })

  return { session, loading, error, isAdmin, accounts, connect }
}
