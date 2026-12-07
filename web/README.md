# 前端 · 两个门户

同一套 Vue 3 组件，用两个 Vite 入口分别打包：

| 入口 | 端口 | 身份 | 首屏 |
|---|---:|---|---|
| 学员学习中心 | 5183 | 学员 386 / 573 / 366 | 概览 |
| 教务客服工作台 | 5184 | 接待客服 `edu-staff-01` / 管理员 `edu-admin-01` | 接待队列 |

两个入口可以在同一个浏览器里同时打开，各自记住上次选择的演示身份。

## 启动

```bash
cd web
npm ci
npm run dev          # 会顺带拉起三个后端（需要各服务已有 .venv 与 .env）
```

`dev.py` 做三件事：检查三个服务的 `.env` 是否存在、为本次运行生成临时签名密钥、依次启动 edu-service / ai-service / customer-service 再启动两个前端。日志在 `web/logs/`，`npm run logs` 可以合并跟踪。

只想改前端、不想起后端：

```bash
python mock-api.py --role customer  --port 8099
python mock-api.py --role education --port 8098
python mock-api.py --role agent     --port 8097
```

然后：

```bash
EDU_LOCAL_SESSION_KEY=dev-secret \
CUSTOMER_SERVICE_URL=http://127.0.0.1:8099 \
EDU_SERVICE_URL=http://127.0.0.1:8098 \
AI_SERVICE_URL=http://127.0.0.1:8097 \
npm run dev
```

`mock-api.py` 按角色返回与真实后端一致的响应结构，不需要数据库。

## 结构

```
src/
├── student/            学员端
│   ├── StudentApp.vue    侧栏导航与页面切换
│   ├── Overview.vue      概览：统计卡 + 班次 + 最近订单
│   ├── Courses.vue       课程中心（搜索 + 详情抽屉）
│   ├── Cohorts.vue       我的班次（进度抽屉）
│   ├── Orders.vue        我的订单（详情抽屉）
│   ├── AfterSales.vue    退款记录 / 服务工单（kind 参数复用）
│   ├── ChatPanel.vue     咨询客服：会话列表、消息、评价、排队位次
│   └── TaskReview.vue    核对并办理抽屉
├── staff/              客服端
│   ├── StaffApp.vue      按角色决定可见菜单
│   ├── Queue.vue         接待队列 + 会话工作台
│   ├── Observability.vue 指标、满意度、调用轨迹
│   └── Knowledge.vue     知识库上传与列表
├── components/         AppShell / Drawer / Badge / StatCard / Empty / Stars / Icon
├── lib/                api.js（请求与轮询）· format.js（展示映射）· session.js（演示会话）· markdown.js
└── styles/app.css      设计令牌与全局样式
```

## 设计约定

- 颜色、圆角、阴影都走 `styles/app.css` 里的 CSS 变量，组件不写死颜色
- 状态与文案映射集中在 `lib/format.js` 的 `LABELS` / `TONES`，新增枚举只改这一处
- 回复渲染走 `lib/markdown.js`：`html:false` + DOMPurify + URI 白名单
- 数据刷新统一用 `lib/api.js` 的 `usePolling`：WebSocket 只负责触发刷新，数据永远走 HTTP，避免两套数据源
- 回复进度用 `followReply`：服务端推真实阶段，校验通过后一次性下发内容，不做假的逐字流式

## 构建

```bash
npm run build     # 产出 dist/student 与 dist/staff
npm run preview   # 预览构建结果
```

截图（需要先起 preview 与 mock-api，并安装 playwright）：

```bash
node docs/shoot.mjs
```
