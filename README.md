# AI Chat — 一个可运行的 LLM 应用（Vue 3 + FastAPI + RAG）

> 前后端分离的对话应用：流式生成、会话持久化、工具调用、知识库检索（两段式召回 + 精排），
> 本地 `docker compose up` 即可跑起来。

技术栈：Vue 3 / TypeScript / FastAPI / MySQL / Chroma ｜ 演示方式：本地运行（见「快速开始」）

---

## 功能

| 能力 | 说明 | 状态 |
|---|---|---|
| 流式对话 | 流式输出，可中途停止 | ✅ |
| 会话持久化 | 会话 / 消息落 MySQL，刷新不丢，消息带状态 | ✅ |
| 工具调用 | 模型按需调用外部工具（如取当前时间），最多 3 轮 | ✅ 非流式 |
| 知识库（RAG） | 上传 → 分块 → embedding → 检索 → 回答带出处 | ✅ 非流式 |
| 两段式检索 | 向量宽召回 20 → reranker 精排 5，**精排失败降级为向量顺序** | ✅ |
| 引用展示 | 回答下方显示引用片段，同文档多块合并，悬停看原文 | ✅ |
| 结构化日志 | `request_id` 贯穿请求、上游调用、耗时、错误 | ✅ |
| 失败重试 | 429 / 5xx 指数退避重试（最多 3 次）；**4xx 不重试** | ✅ |
| 双超时 | 非流式 60s；流式空闲 30s、总时长 5 分钟 | ✅ |

## 技术栈

- **前端**：Vue 3（`<script setup>`）+ TypeScript + Vite，`markdown-it` 渲染（HTML 转义防 XSS），`AbortController` 中止生成
- **后端**：FastAPI + Pydantic v2 + httpx（全异步）
- **数据**：MySQL 8.4 + SQLAlchemy 2 async + aiomysql + Alembic 迁移
- **向量库**：Chroma（本地持久化）
- **模型**：siliconflow `bge-m3`（embedding，1024 维）、`bge-reranker`（精排）、DeepSeek（对话，OpenAI 兼容）
- **部署**：Dockerfile + docker-compose（MySQL / 后端 / 前端 + Nginx 反代三容器）

## 架构

```
浏览器 (Vue 3)
   │  fetch + ReadableStream（流式）/ axios（普通请求）
   ▼
FastAPI ── routers ──► services ──► providers/deepseek
                          │
                          ├─► rag/{embedding, store, rerank} ──► Chroma
                          └─► db/{models, database}          ──► MySQL
   └── logging_setup（request_id / 上游耗时 / 错误）
```

后端分层：`routers`（HTTP 编排）→ `services`（业务）→ `providers`（模型调用）/ `rag`（检索）/ `db`（持久化）。

### RAG 链路

```
文档 → 分块（500 字 / 重叠 50）→ bge-m3 embedding（1024 维）→ Chroma
    → 向量召回 top-20 ─► bge-reranker 精排 top-5 ─► 拼入 system prompt ─► LLM 回答（带引用）
                            └─ 精排异常时降级：按向量顺序取前 5，不阻塞回答
```

## 快速开始

### 方式一：Docker（推荐）

```bash
git clone https://github.com/leon-wwj/ai-chat.git
cd ai-chat
cp .env.example .env          # 填入 MYSQL_PASSWORD / SILICONFLOW_API_KEY
docker compose up -d --build
```

- 前端：http://localhost
- 后端文档：http://127.0.0.1:8000/docs（仅本机可访问）

### 部署说明（服务器）

- 端口：前端容器 `80:80`，由 Nginx 对外提供 80 端口；后端容器 `127.0.0.1:8000:8000`，只绑本机，不直接对外暴露。
- 国内源：前端构建在 `npm ci` 前设置 `https://registry.npmmirror.com`；后端构建通过 `PIP_INDEX_URL` / `PIP_TRUSTED_HOST` 使用阿里云 pypi 镜像（见两个 Dockerfile）。
- Docker 引擎的 `registry-mirrors` 配置在服务器 `/etc/docker/daemon.json` 层，不进仓库。

### 方式二：本地开发

```bash
# 后端
cd backend
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 前端（另开终端，项目根目录）
npm install
npm run dev
```

环境变量见 `.env.example`（`.env` 不入库）。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/chat` | 对话；`stream=true` 流式，`use_knowledge=true` 走知识库检索 |
| POST | `/chat/tools` | 工具调用（非流式，最多 3 轮） |
| GET / POST / DELETE | `/conversations...` | 会话列表 / 新建 / 删除 |
| POST | `/documents` | 上传文档并建索引 |
| GET | `/documents` | 知识库文档列表 |
| DELETE | `/documents/{id}` | 删除文档及其向量 |
| POST | `/search` | 直接检索（调试用） |
| GET | `/models` | 可用模型列表 |

## 测试

```bash
cd backend
python -m pytest -q
```

22 个测试函数（`pytest` 报 24 passed，含参数化），覆盖重试与退避、**4xx 不重试**、流式解析、**流式 idle 超时**、错误分支、provider 参数、工具调用轮次上限、RAG 检索与空库不调用模型（`backend/tests/`）。

## 已知限制

- 工具调用与知识库问答目前**只走非流式**（流式 + 工具未打通）
- 前端无自动化测试（状态流转靠手测）
- 知识库按单文档管理，暂无批量上传与索引重建
- 未做鉴权与限流，定位是学习 / 演示项目

## 目录结构

```
├─ src/                    # 前端（Vue 3）
│  ├─ components/          # ChatWindow / ChatMessage / ChatInput / Sidebar / KnowledgePanel
│  ├─ views/ChatView.vue   # 页面状态编排
│  └─ service/chat.ts      # API 层（流式解析 / 普通请求）
├─ backend/
│  ├─ app/routers/         # chat / conversations / knowledge / models
│  ├─ app/services/        # 对话 / 会话 / 知识库业务
│  ├─ app/rag/             # embedding / store / rerank
│  ├─ app/providers/       # DeepSeek 调用封装
│  ├── app/db/             # 模型与连接
│  └─ tests/               # pytest 用例
├─ docker-compose.yml      # MySQL + 后端 + 前端
└─ nginx.conf              # 前端静态资源 + /api 反代
```
