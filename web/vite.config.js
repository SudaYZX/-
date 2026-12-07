import { demoAccounts } from './demo-accounts.js'
import { defineConfig } from 'vite'
import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'

const proxy = {
  '^/api/v1/education/(products(?:/[0-9]+)?|orders(?:/ORD[0-9]+)?|learning/progress|after-sales)(?:[?]|$)': {
    target: process.env.EDU_SERVICE_URL || 'http://127.0.0.1:8001',
    rewrite: path => path.replace('/education/', '/')
  },
  // ai-service 的路由统一经 observability 前缀转发，避免与 customer-service 的 /admin/metrics 冲突
  '^/api/v1/observability/(admin/metrics|runs(?:/[a-zA-Z0-9_-]+)?|knowledge(?:/upload)?)(?:[?]|$)': {
    target: process.env.AI_SERVICE_URL || 'http://127.0.0.1:8002',
    rewrite: path => path.replace('/observability/', '/')
  },
  '/api': { target: process.env.CUSTOMER_SERVICE_URL || 'http://127.0.0.1:8000', ws: true }
}
export default defineConfig(({mode}) => {
  const portal = mode === 'staff' ? 'staff' : 'student'
  const local = path => fileURLToPath(new URL(path, import.meta.url))
  const port = portal === 'staff' ? 5184 : 5183
  return {
    root: local('./' + portal + '/'),
    cacheDir: local('./node_modules/.vite/' + portal),
    resolve: {alias:{'/src':local('./src')}},
    plugins: [vue(), demoAccounts(portal, process.env.EDU_LOCAL_SESSION_KEY)],
    server: {host:'127.0.0.1', port, strictPort:true, cors:false, proxy,
      fs:{allow:[local('./src'),local('./' + portal),local('./node_modules')]}},
    preview: {host:'127.0.0.1', port, strictPort:true, cors:false, proxy},
    build: {outDir:local('./dist/' + portal), emptyOutDir:true}
  }
})
