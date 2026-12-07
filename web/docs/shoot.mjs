// 生成 README 用的界面截图。
//
// 前置：先启动 mock-api 与 vite preview（见 web/README.md），再执行
//   npm i -D playwright && npx playwright install chromium
//   node docs/shoot.mjs

import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'

const OUT = fileURLToPath(new URL('./shots/', import.meta.url))
const STUDENT = process.env.STUDENT_URL || 'http://127.0.0.1:5183/'
const STAFF = process.env.STAFF_URL || 'http://127.0.0.1:5184/'

const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })

async function shot(name) {
  await page.waitForTimeout(700)
  await page.screenshot({ path: OUT + name + '.png' })
  console.log('saved', name)
}

async function closeDrawer() {
  await page.click('.overlay', { position: { x: 40, y: 40 } }).catch(() => {})
  await page.waitForTimeout(300)
}

await page.goto(STUDENT, { waitUntil: 'networkidle' })
await page.waitForTimeout(1500)
await shot('student-overview')

await page.click('text=课程中心')
await shot('student-courses')
await page.click('.course >> nth=0')
await shot('student-course-detail')
await closeDrawer()

await page.click('text=我的班次')
await shot('student-cohorts')
await page.click('text=查看进度 >> nth=0')
await shot('student-progress')
await closeDrawer()

await page.click('text=我的订单')
await shot('student-orders')
await page.click('text=详情 >> nth=0')
await shot('student-order-detail')
await closeDrawer()

await page.click('text=退款记录')
await shot('student-refunds')

await page.click('text=咨询客服')
await shot('student-chat')

await page.goto(STAFF, { waitUntil: 'networkidle' })
await page.waitForTimeout(1500)
await shot('staff-queue')
await page.click('.queue-head >> text=全部')
await page.waitForTimeout(500)
await page.click('.queue-item >> nth=1')
await shot('staff-workspace')

await page.selectOption('select', 'edu-admin-01')
await page.waitForTimeout(1800)
await shot('staff-observability')
await page.click('text=知识库')
await shot('staff-knowledge')

await browser.close()
