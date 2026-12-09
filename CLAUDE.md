# CLAUDE.md — EduPulse（智脉学诊）工程规范

本文件为 `EduPulse` 项目的最高工程约束，所有架构设计、代码生成与调试均须严格遵守以下规范。

---

## 1. 项目定位

- **项目名称**：EduPulse（智脉学诊）—— 基于 RAG 与多步 Agent 工作流的 K12 错题智能诊断与变式训练工作台
- **目标场景**：服务 K12 教师与学生，解决通用大模型在错题辅导中**脱离课标、易产生幻觉、无法沉淀学情**的痛点
- **交付节奏**：聚焦核心闭环（错题录入 → 课标检索与诊断 → 变式题生成与练习 → 学情沉淀可视化），在 **1~3 天**内完成可演示 MVP

---

## 2. 固定技术栈（严禁擅自替换）

禁止引入 Next.js、Nuxt、Redux、PostgreSQL、Redis、LangChain/LlamaIndex 等重型替代方案，保持轻量、可控、零外部中间件依赖。

| 层级 | 强制选型 | 说明 |
| :--- | :--- | :--- |
| **前端** | Vue 3 + TypeScript + Vite | 组合式 API（`<script setup lang="ts">`） |
| **样式** | Tailwind CSS（或原生 CSS 变量极简风） | 二选一并保持全局统一，避免混用重型 UI 库 |
| **渲染与图表** | `katex` + `markdown-it` + `echarts` | 公式渲染、题目与解析排版、学情雷达/趋势图 |
| **后端** | Python 3.11+ + FastAPI + Pydantic v2 | 异步接口与严格数据契约校验 |
| **关系型存储** | SQLite（SQLAlchemy 异步或 `aiosqlite`） | 单文件本地持久化，零外部数据库依赖 |
| **向量存储** | ChromaDB（本地持久化模式 `PersistentClient`） | 存放本地 K12 课标、考点与典型错因知识库 |
| **LLM 调用** | 官方 `openai` Python SDK | 对接 OpenAI 兼容接口（如 DeepSeek / Qwen） |
| **容器部署** | Docker + `docker-compose.yml` | 前后端一体化或双服务编排交付 |

### 环境变量约定（`.env`）
所有模型与密钥配置必须通过 `.env` 注入，**严禁在代码中硬编码任何 API Key、Base URL 或模型名**：
- `LLM_API_KEY`
- `LLM_BASE_URL`
- `LLM_MODEL`
- `EMBEDDING_MODEL`（如使用独立向量模型接口）
- `DATABASE_URL`（默认指向本地 SQLite 文件）
- `CHROMA_PERSIST_DIR`（默认指向本地 ChromaDB 持久化目录）

---

## 3. 目录与模块边界（推荐骨架）

```text
EduPulse/
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI 入口、生命周期与路由挂载
│   │   ├── config.py        # 基于 pydantic-settings 读取 .env
│   │   ├── schemas/         # Pydantic v2 请求/响应与 LLM 结构化输出契约
│   │   ├── models/          # SQLite 数据模型（错题、诊断记录、变式题、学情快照）
│   │   ├── db/              # 数据库连接、初始化建表与本地课标导入脚本
│   │   ├── rag/             # ChromaDB 索引构建与检索（返回 source_id 与原文片段）
│   │   ├── agents/          # 多步 Agent 工作流（解析 → 检索 → 诊断 → 变式生成）
│   │   ├── llm/             # openai SDK 封装、JSON/LaTeX 容错解析与重试器
│   │   └── api/             # 按业务拆分的路由模块
│   ├── data/                # 本地课标语料、SQLite 与 Chroma 持久化目录（不提交敏感数据）
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/             # 与后端 Schema 对齐的 TypeScript 类型与请求封装
│   │   ├── components/      # 公式 Markdown 渲染器、诊断溯源卡片、ECharts 学情图等
│   │   └── views/           # 错题工作台、变式训练、学情看板
│   └── package.json
├── docker-compose.yml
├── .env.example
└── CLAUDE.md
```

---

## 4. 关键编码与质量约定

### 4.1 先契约后实现（Schema-First）
1. 新增任何功能前，必须先在 `backend/app/schemas/` 中定义 Pydantic v2 模型（请求体、响应体、Agent 中间态与 LLM 输出结构），并同步导出/对齐前端 `frontend/src/api/` 的 TypeScript 接口类型。
2. 禁止在路由层或 Agent 节点间直接传递无约束的裸 `dict` 作为跨层核心数据结构。

### 4.2 LLM 结构化输出强约束与 LaTeX 容错
1. 涉及**错题诊断结果**与**变式训练题**的 LLM 输出，必须通过 Pydantic v2 `model_validate` / `model_validate_json` 强制校验。
2. 必须封装统一的 LLM JSON 解析与重试机制，专门处理 K12 理科题目中常见的问题：
   - **LaTeX 反斜杠转义容错**：LLM 在输出 JSON 时极易写出未双写转义的 `\frac`、`\sqrt`、`\times`、`\alpha` 等序列（如 `\f` 被 JSON 误解析为换页符，或触发 `Invalid \escape`）。解析前须先剥离 Markdown 代码块围栏，并对非合法 JSON 转义反斜杠做规范化修复后再反序列化。
   - **校验失败自动重试**：当 JSON 解析或 Pydantic 校验失败时，将具体校验错误信息反馈给模型执行有限次数重试（如最多 2~3 次）；仍失败则显式返回可观测错误，禁止静默降级为无结构纯文本。

### 4.3 RAG 课标溯源硬性要求
1. 诊断工作流必须先检索本地 ChromaDB 课标/考点库，再生成诊断结论。
2. 所有诊断输出 Schema 中必须强制包含引用字段（如 `citations` 列表），每条引用至少携带：
   - **来源标识**（如 `source_id` / 文档名 / 课标章节编号）
   - **命中原文片段**（`snippet`）
3. **禁止无依据幻觉编造**：若本地知识库未检索到匹配考点或置信度不足，应在结果中明确标注“未命中本地课标依据”，不得伪造课标条文或来源编号。

### 4.4 代码简洁性与 MVP 边界控制
- **单模块职责单一**：路由只做参数校验与调用编排；RAG 检索、Agent 步骤、LLM 调用、数据库读写严格分离；单个函数保持简短清晰。
- **拒绝过度工程**：MVP 阶段**不编写**用户注册、登录鉴权、RBAC 权限系统、多租户隔离及复杂异步消息队列；使用固定或轻量默认学习者/班级标识沉淀学情数据即可。
- **前端渲染安全**：使用 `markdown-it` + `katex` 统一渲染题干、诊断解析与变式题，确保行内 `$...$` 与块级 `$$...$$` 公式正确展示且不破坏页面布局。

---

## 5. 标准运行与验证命令规范

> 以下为项目标准命令占位，具体路径与脚本随工程落地保持一致，任何变更须同步更新本节。

### 数据库与知识库初始化
```bash
# 1. 初始化 SQLite 表结构
python -m app.db.init_db

# 2. 导入本地 K12 课标/考点语料至 ChromaDB
python -m app.rag.ingest
```

### 后端启动（开发模式）
```bash
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 前端安装、开发与构建验证
```bash
cd frontend
npm install
npm run dev      # 本地联调开发服务器
npm run build    # TypeScript 类型检查与 Vite 生产构建验证
```

### 接口健康检查
```bash
curl -f http://localhost:8000/health
```

### 容器化一键启动（可选验证）
```bash
docker compose up --build
```
