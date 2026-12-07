# 教育智能客服系统

面向在线教育行业的智能客服系统：学员可以在对话里查课程、查订单、看学习进度，也可以发起退款、提交工单、转人工；客服在后台接入会话、回复并结束接待；运营在观测台查看指标与 Agent 调用轨迹。

核心设计原则是**模型只读、写操作由人确认**：大模型没有任何写权限，只能查询业务数据并输出一个「页面动作」，真正落库发生在学员于页面点击确认之后。

---

## 界面预览

| 学员端 · 概览 | 学员端 · 咨询 |
|---|---|
| ![学员概览](web/docs/shots/student-overview.png) | ![学员咨询](web/docs/shots/student-chat.png) |

| 学员端 · 学习进度 | 客服端 · 接待工作台 |
|---|---|
| ![学习进度](web/docs/shots/student-progress.png) | ![接待工作台](web/docs/shots/staff-workspace.png) |

| 客服端 · 观测台 | 管理端 · 知识库 |
|---|---|
| ![观测台](web/docs/shots/staff-observability.png) | ![知识库](web/docs/shots/staff-knowledge.png) |

---

## 能力范围

**学员端**

- 课程中心：按关键词搜索在售课程，查看班次、价格、授课老师
- 我的班次：出勤、视频、作业、考试的完成度与考试成绩
- 我的订单：订单状态、课程明细、可退金额
- 退款记录 / 服务工单：审批与处理进度
- 咨询客服：多轮对话、会话切换、历史只读回看、办理确认、满意度评价、排队位次

**客服端**

- 接待队列：待接入 / 我的接待 / 全部，显示转人工摘要与等待时长
- 会话工作台：接入、回复、结束接待
- 观测台：会话与工单指标、学员满意度分布、Agent 调用轨迹（含工具参数与校验结果）
- 知识库：上传 PDF，按片段入库，供政策类问题引用原文

**Agent 能力**

- 6 个领域技能（课程 / 订单 / 退款 / 工单 / 学习 / 政策），按技能动态裁剪可用工具
- 9 个只读工具，全部通过 edu-service 的 HTTP 接口访问业务数据
- 结构化输出（`reply_type` / `text` / `page_action`），便于前端渲染与校验
- 三道校验：事实比对 → 语义护栏 → 失败回灌重试

---

## 架构

```
┌─ 前端 ───────────────────────────────────────────────┐
│  学员学习中心 :5183          教务客服工作台 :5184      │
│  Vue 3 + Vite，同一套组件两个入口分别打包              │
└──────────────────────────────────────────────────────┘
        │ /api/v1/chat/*                │ /api/v1/handoffs + WS
        ▼                               ▼
┌─ customer-service :8000 ─────────────────────────────┐
│  会话编排 · 轮次合并 · 业务任务槽位机                  │
│  人工接管（Handoff）· 实时推送（DB → Redis → WS）      │
└──────────────────────────────────────────────────────┘
        │ 下游业务令牌（120s + scope）      ▲
        ▼                                  │ X-Internal-Service-Token
┌─ ai-service :8002 ───────────────────────┴───────────┐
│  LangChain Agent · 技能目录 · 工具目录                 │
│  SkillScopeMiddleware · 结构化输出 · 三道校验          │
└──────────────────────────────────────────────────────┘
        │ 只读 HTTP
        ▼
┌─ edu-service :8001 ──────────────────────────────────┐
│  BFF 适配层 /api/v1（success·code·message·data）      │
│  课程 · 订单 · 支付退款 · 学习进度 · 工单 · 办理确认   │
└──────────────────────────────────────────────────────┘
        │
        ▼
  PostgreSQL ×2（会话/轨迹）   Redis（推送）   MySQL（教育业务）
```

**一次「查学习进度」的链路**

1. 学员发消息 → customer-service 落库 `messages`，按 `collect_until` 合并 800ms 内的连发消息，写入 `conversation_turns`（`COLLECTING`）
2. 后台 Worker 用 `FOR UPDATE SKIP LOCKED` 领取到期轮次，置 `RUNNING` 并记录 `snapshot_message_id`
3. Worker 签发 120 秒的 read 令牌，带 `X-Internal-Service-Token` 调用 ai-service
4. ai-service 先跑 Jev 前置检查（识别技能、情绪、是否转人工），再由 Agent 加载技能、裁剪工具、调用 `get_cohort_progress`
5. 校验器比对回复与工具结果 → 语义护栏复核 → 通过后返回 `ANSWER`
6. Worker 回写 `messages` 与 `realtime_events`，Realtime Worker 发布到 Redis，WebSocket 推给学员端
7. 若期间学员又发了消息（`snapshot_message_id` 变化），本轮次置 `SUPERSEDED`，不写入回复

**一次「退款」的链路**

1. 学员说「我要退款」→ customer-service 的正则状态机识别为确定性办理意图，进入槽位收集（订单号 → 原因 → 类型）
2. 槽位齐全后返回 `page_action`，前端弹出「核对并办理」抽屉
3. 学员选明细、填金额、点确认 → customer-service 签发 **write** scope 令牌调用 edu-service
4. edu-service 以 `(user_id, task_id, fingerprint)` 做幂等：重复提交返回同一张回执，内容不一致返回 409
5. 退款在 MySQL 单事务内创建，回执写回 `support_task_receipt`

---

## 目录结构

```
.
├── ai-service/          Agent 推理服务（FastAPI + LangChain）
│   ├── src/agent/       技能、工具、校验、提示词
│   ├── src/app/         路由、模型、知识库服务
│   └── migrate.py       补齐表结构（可重复执行）
├── customer-service/    会话与人工接管服务（FastAPI + SQLAlchemy async）
│   ├── src/app/services/chat.py     轮次与消息编排
│   ├── src/app/services/tasks.py    办理任务槽位机
│   ├── src/app/worker/              AI Worker / Realtime Worker
│   └── tests/                       意图守卫与任务流单元测试
├── edu-service/         教育业务服务（FastAPI + MySQL）
│   ├── src/app/routers/             13 个业务路由 + BFF 适配层
│   ├── sql/edu.sql                  建表与示例数据
│   ├── seeds/                       课程、题库等种子数据
│   └── tests/                       60 个接口级测试
├── web/                 两个 Vue 3 门户
│   ├── src/student/     学员端页面
│   ├── src/staff/       客服端页面
│   ├── src/components/  通用组件（AppShell / Drawer / Badge…）
│   ├── src/styles/      设计令牌与全局样式
│   ├── dev.py           本地一键启动（自动生成密钥）
│   └── mock-api.py      纯前端联调用的 Mock API
├── deploy/              compose 用的初始化脚本
├── docs/                需求说明、项目汇报、历史文档
└── docker-compose.yml   PostgreSQL + MySQL + Redis + 三个服务
```

---

## 快速开始

### 方式一：本地一键启动（推荐）

需要：Python 3.12、Node 18+、PostgreSQL、MySQL、Redis 各一份。

```bash
# 1. 各服务建虚拟环境并装依赖
cd edu-service       && uv venv && uv sync --extra test && cd ..
cd customer-service  && uv venv && uv sync --extra test && cd ..
cd ai-service        && uv venv && uv sync && cd ..

# 2. 生成密钥并写配置
python -c "import secrets;print(secrets.token_urlsafe(48))"   # 跑三次，分别填 JWT_SECRET / EDU_SERVICE_JWT_SECRET / INTERNAL_SERVICE_TOKEN
cp edu-service/.env.example edu-service/.env
cp customer-service/.env.example customer-service/.env
cp ai-service/.env.example ai-service/.env
# 编辑三个 .env：填数据库地址、两个服务密钥保持一致、填 LLM_API_KEY

# 3. 初始化数据库
cd edu-service && uv run init_db.py && uv run -m generate.main --profile smoke && cd ..
cd customer-service && uv run migrate_tasks.py && cd ..
cd ai-service && uv run migrate.py && cd ..

# 4. 启动前端与三个后端
cd web && npm ci && npm run dev
```

打开 http://127.0.0.1:5183/（学员）与 http://127.0.0.1:5184/（客服）。

`web/dev.py` 会为本次运行生成临时密钥，并注入三个服务与 Vite 插件，因此本地演示不必把密钥写进代码。

### 方式二：Docker 启动后端

```bash
cp .env.example .env    # 填三个数据库口令
docker compose up -d --build
```

三个后端在 8000 / 8001 / 8002，前端仍按上面的第 4 步本地启动。

### 只改前端

不用起后端，用 Mock API 即可：

```bash
cd web
python mock-api.py --role customer  --port 8099
python mock-api.py --role education --port 8098
python mock-api.py --role agent     --port 8097
# 另一个窗口
EDU_LOCAL_SESSION_KEY=dev-secret \
CUSTOMER_SERVICE_URL=http://127.0.0.1:8099 \
EDU_SERVICE_URL=http://127.0.0.1:8098 \
AI_SERVICE_URL=http://127.0.0.1:8097 \
npm run dev
```

---

## 配置

三个服务各自读取自己目录下的 `.env`，样例见 `*.env.example`。密钥类字段**没有默认值**，缺失或长度不足 32 字符时启动直接失败。

| 变量 | 作用 | 要求 |
|---|---|---|
| `JWT_SECRET` | 门户令牌签名（浏览器 ↔ customer-service / edu-service 只读接口） | 三个服务一致，≥32 字符 |
| `EDU_SERVICE_JWT_SECRET` | 下游业务令牌签名（customer-service → ai-service → edu-service） | 三个服务一致，≥32 字符 |
| `INTERNAL_SERVICE_TOKEN` | 服务间调用令牌（customer-service → ai-service） | 两个服务一致 |
| `LLM_API_KEY` | 主模型 Key | ai-service 专用 |
| `LLM_FALLBACK_API_KEY` | 备用模型 Key，主模型失败时自动切换 | 可选 |
| `TYPESAFE_API_KEY` | 语义护栏模型 Key，留空则跳过后置语义校验 | 可选 |

生成密钥：

```bash
python -c "import secrets;print(secrets.token_urlsafe(48))"
```

---

## 令牌与权限

系统里有两类令牌，用两套密钥、两套 audience 隔离：

| 令牌 | 签发方 | 使用方 | audience | 有效期 | 能力 |
|---|---|---|---|---|---|
| 门户令牌 | 认证中心 / 本地演示插件 | 浏览器 | `user-portal` | 小时级 | 只读接口 + 用户本人写操作 |
| 下游令牌 | customer-service | ai-service、edu-service | `ai-service` / `edu-service` | **120 秒** | 带 `scope`，`read` 不能写 |

- edu-service 的写接口（办理确认）要求 `source=portal`（用户本人）或 `scope=write`（服务间）。ai-service 拿到的永远是 `read` 令牌，因此模型侧没有任何写能力。
- 令牌校验强制要求 `exp` / `iat` / `aud`，过期与 audience 不匹配都会被拒绝。

---

## 主要接口

| 服务 | 方法 | 路径 | 说明 |
|---|---|---|---|
| customer-service | POST | `/api/v1/chat/messages` | 发送消息（写入轮次） |
| | GET | `/api/v1/chat/history` | 会话列表 + 指定会话消息（分页） |
| | POST | `/api/v1/chat/conversations` | 新建会话 |
| | POST | `/api/v1/chat/conversations/{id}/resume` | 切回历史会话 |
| | POST | `/api/v1/chat/conversations/{id}/rating` | 满意度评价（1-5） |
| | GET | `/api/v1/chat/queue` | 人工排队位次 |
| | GET | `/api/v1/chat/messages/{id}/stream` | 回复进度（SSE） |
| | GET | `/api/v1/handoffs` | 工单队列 |
| | POST | `/api/v1/handoffs/{id}/accept` | 接入 |
| | POST | `/api/v1/handoffs/{id}/messages` | 回复 |
| | POST | `/api/v1/handoffs/{id}/resolve` | 结束接待 |
| | GET | `/api/v1/admin/metrics` | 会话/工单/满意度指标 |
| ai-service | POST | `/internal/v1/agent/runs` | 执行一次 Agent 推理（仅内部） |
| | GET | `/api/v1/runs` | 最近调用轨迹 |
| | GET | `/api/v1/runs/{id}` | 轨迹详情（含工具调用） |
| | POST | `/api/v1/knowledge/upload` | 上传 PDF 知识文档 |
| edu-service | GET | `/api/v1/products` | 课程搜索 |
| | GET | `/api/v1/orders` | 订单列表 |
| | GET | `/api/v1/learning/progress` | 学习进度 |
| | GET | `/api/v1/after-sales` | 退款 / 工单记录 |
| | POST | `/api/v1/support-tasks/{id}/confirm` | 办理确认（幂等） |
| | GET | `/health/ready` | 就绪探针（真实访问 MySQL） |

各服务的 OpenAPI 文档：`http://127.0.0.1:8000/docs`、`8001/docs`、`8002/docs`。

---

## 测试

```bash
# customer-service：意图守卫 + 任务槽位机（无需数据库）
cd customer-service && uv run pytest

# edu-service：接口级测试，需要一个灌好 edu.sql + seeds 的 MySQL
cd edu-service && uv run pytest
```

`customer-service/tests/test_intent.py` 覆盖了一个真实踩过的坑：「我想了解退款政策」曾被正则判成退款办理意图，直接进入槽位收集而不走大模型。

---

## 安全说明

本仓库已做过一轮安全整改，主要变更：

- `.env` 全部移出版本控制，只保留 `.env.example`；密钥类配置不再有弱默认值
- 令牌拆分为门户令牌与下游令牌两套密钥、两套 audience，下游令牌 120 秒过期并带 `scope`
- edu-service 写接口校验 `scope`，模型侧无法发起写操作
- 数据库不再使用 root 账号，`docker-compose.yml` 的口令全部走环境变量
- 服务间令牌比较改为常量时间比较

历史遗留文档（含旧口令与内网地址）已移到 `docs/archive/`，仅供追溯，请勿据此配置环境。

---

## 已知限制

- **回复不是逐字流式**：ai-service 采用「结构化输出 + 完整校验」，必须拿到整段回复才能比对事实，因此 SSE 只推送真实处理阶段（已收到 / 正在查询），校验通过后一次性下发。前端按这个语义设计，不做假打字机。
- **知识库是关键词检索**：按段落切片 + 中文二元组打分，没有向量化。文档量上去后建议换 `pgvector` 或 PostgreSQL 全文检索，`search_kb` 的接口形状不用改。
- **办理意图走正则**：写流程需要确定性，因此「我要退款」这类明确指令由 customer-service 的状态机处理，问句与政策类问题交给 Agent。正则只保留确定性指令，遇到「政策/规则/流程/须知」等词一律让给模型。
- **数据库迁移是脚本而非框架**：三个服务各有一个可重复执行的迁移脚本，没有引入 Alembic。表结构变动较大时建议补上。
- **测试覆盖不均**：edu-service 有 60 个接口测试但依赖真实数据库，ai-service 目前只有手工验证。CI 化的前提是先把测试改成容器内临时库。

---

## 许可

见 [LICENSE](LICENSE)。
