# EduPulse（智脉学诊）

> 基于 **RAG 课标检索** 与 **多步 Agent 工作流** 的 K12 错题智能诊断与变式训练工作台

EduPulse 面向 K12 教师与学生，聚焦解决通用大模型在错题辅导场景中**脱离课标、易产生幻觉、直接泄露答案、无法沉淀学情**的核心痛点，构建“**错题录入 → 本地课标溯源与三步诊断 → 分层变式题生成 → 学情可视化沉淀**”的轻量级闭环教学系统。

---

## 核心亮点

- **RAG 本地课标前置溯源（Anti-Hallucination）**：内置 30 份 K12 理科（初中数学 15 篇、初中物理 15 篇）课标与易错点语料，基于 ChromaDB 本地持久化向量检索 + 中文字符/二元组词法双路重排；严格展示 `doc_id`、章节标题、片段摘要与相关度，未达置信度阈值时明确标注“未命中本地课标依据”，杜绝编造课标。
- **可观测三步 Agent 工作流**：将单次黑盒问答拆分为 **Step 1 检索课标考点 → Step 2 结构化错因诊断与苏格拉底引导 → Step 3 生成 2 道分层变式题（基础巩固 + 能力提升）**，前端实时呈现执行状态与耗时。
- **Schema-First 强契约与 LaTeX JSON 容错引擎**：全链路使用 Pydantic v2 校验数据结构，内置字符级状态机修复大模型 JSON 中的 LaTeX 反斜杠转义冲突（如 `\frac`、`\times`、`\neq`、`\sqrt`），并支持校验错误反馈自动重试。
- **沉浸式教研工作台与学情看板**：Vue 3 + TypeScript + `markdown-it` + KaTeX 实现行内/块级公式实时预览与渲染；ECharts 展示薄弱考点高频排行与 5 类错误类型（概念混淆 / 计算失误 / 审题偏差 / 公式误用 / 思路缺失）分布；SQLite 零外部中间件持久化历史记录。
- **容器化一键交付**：提供前后端独立 `Dockerfile` 与根目录 `docker-compose.yml`，配置好 `.env` 后一条命令即可拉起完整服务（Nginx 反向代理消除跨域与长耗时超时问题）。

> 相关产品调研与竞品对比详见：[docs/product_research.md](./docs/product_research.md)

---

## 系统架构与工作流

```mermaid
flowchart TB
    User["教师 / 学生浏览器"] -->|"HTTP :5173"| Nginx["Frontend Container · Nginx + Vue 3 SPA"]

    subgraph Frontend["前端工作台 · Vue 3 + TypeScript + Vite"]
        InputPanel["错题录入 & 示例一键填充 & KaTeX 实时预览"]
        Stepper["三步 Agent 工作流进度条"]
        DiagView["错因诊断 / 苏格拉底引导 / 折叠式分层变式题"]
        RagPanel["RAG 课标溯源依据面板"]
        Dashboard["ECharts 学情看板 & 历史回溯列表"]
    end

    Nginx --> Frontend
    Nginx -->|"/api/* & /health 反向代理"| FastAPI["Backend Container · FastAPI :8000"]

    subgraph Backend["后端服务 · Python 3.11 + FastAPI + Pydantic v2"]
        Router["API 路由层 /api/diagnose, /history, /stats, /samples"]
        Workflow["AgentWorkflow 三步编排器"]
        RagSvc["RagService · 向量检索 + 中文词法重排"]
        LLMClient["LLMClient · Strip Fences + LaTeX JSON 修复 + 重试"]
        ORM["SQLAlchemy ORM"]
    end

    FastAPI --> Router
    Router --> Workflow
    Router --> ORM
    Workflow -->|"Step 1: Top-3 检索"| RagSvc
    Workflow -->|"Step 2 & 3: 结构化生成"| LLMClient
    RagSvc <-->|"PersistentClient"| Chroma[("ChromaDB 本地向量库 · 30 篇 K12 课标")]
    ORM <-->|"零外部依赖"| SQLite[("SQLite · edupulse.db")]
    LLMClient <-->|"OpenAI 兼容接口"| LLM["DeepSeek / Qwen 等大模型 API"]
```

### 三步 Agent 诊断流水线

```mermaid
sequenceDiagram
    autonumber
    actor U as 教师 / 学生
    participant FE as Vue 3 工作台
    participant API as FastAPI /api/diagnose
    participant RAG as ChromaDB 课标库
    participant LLM as LLMClient (容错+重试)
    participant DB as SQLite 持久化

    U->>FE: 提交学科、年级、原题与错误作答
    FE->>API: POST /api/diagnose
    API->>RAG: Step 1 · 检索 Top-3 课标与易错点片段
    alt 最高分 >= 0.12
        RAG-->>API: 返回匹配片段 (doc_id, title, content, score)
    else 低于置信度阈值
        RAG-->>API: 返回空列表，触发“未命中本地课标依据”诚实兜底
    end
    API->>LLM: Step 2 · 生成结构化错因诊断 + 苏格拉底引导 (StepDiagnosisDraft)
    LLM-->>API: JSON 围栏剥离 -> LaTeX 转义修复 -> Pydantic 校验 (失败自动重试 1 次)
    API->>LLM: Step 3 · 基于考点与错因生成 2 道分层变式题 (StepVariantsOutput)
    LLM-->>API: 返回「基础巩固」与「能力提升」各 1 题
    API->>DB: 写入 diagnosis_records 与 variant_questions
    API-->>FE: 返回 DiagnosisResponse (含 workflow_steps 耗时明细)
    FE-->>U: 渲染公式解析、课标溯源卡片并刷新 ECharts 学情看板
```

---

## 快速启动

### 1. 环境准备

复制环境变量模板并填入有效的 OpenAI 兼容大模型 API Key（默认适配 DeepSeek，也可替换为 Qwen 等兼容接口）：

```bash
cp .env.example .env
```

`.env` 核心配置项说明：

```env
LLM_API_KEY=your_api_key_here
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
EMBEDDING_MODEL=text-embedding-v3

SQLITE_DB_PATH=./data/edupulse.db
CHROMA_PERSIST_DIR=./data/chroma
```

> 说明：若所使用的 API Key 仅支持对话而不支持 Embedding（如部分 DeepSeek Key），后端 `RagService` 在启动探活失败后会自动平滑回退至 ChromaDB 内置本地模型（`all-MiniLM-L6-v2`）+ 中文词法重排，无需额外配置。

---

### 2. 方式 A：Docker Compose 一键启动（推荐）

确认 `.env` 已配置且本机已安装 Docker 与 Docker Compose，在项目根目录执行：

```bash
docker compose up --build -d
```

启动成功后访问：
- **前端工作台**：http://localhost:5173
- **后端 API 文档（Swagger UI）**：http://localhost:8000/docs
- **健康检查**：`curl -f http://localhost:8000/health`

常用运维命令：

```bash
# 查看容器状态与健康检查
docker compose ps

# 查看实时日志
docker compose logs -f

# 停止并清理容器（./backend/data 下的 SQLite 与 ChromaDB 数据默认保留）
docker compose down
```

---

### 3. 方式 B：本地源码开发模式

#### 后端启动（Python 3.11+）

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux / macOS: source .venv/bin/activate
pip install -r requirements.txt

# 启动服务（lifespan 钩子会自动初始化 SQLite 表并增量导入 30 篇本地课标至 ChromaDB）
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

#### 前端启动（Node.js 20+）

```bash
cd frontend
npm install
npm run dev      # 启动 Vite 开发服务器（http://localhost:5173，自动代理 /api 与 /health 到 8000）
npm run build    # TypeScript 类型检查 + 生产构建验证
```

#### 运行后端自动化测试（无需真实 API Key）

```bash
cd backend
python -m unittest discover -s tests -v
```

测试覆盖：`test_db_and_schemas.py`（SQLite 建表、级联删除、Pydantic v2 契约校验）与 `test_ai_pipeline_and_api.py`（30 篇知识库增量入库去重、RAG 检索、LaTeX JSON 修复、自动重试及全链路 API 集成测试）。

---

## 核心接口说明

后端路由定义于 [backend/app/main.py](./backend/app/main.py) 与 [backend/app/api/diagnosis.py](./backend/app/api/diagnosis.py)，请求与响应模型严格对齐 [backend/app/schemas/diagnosis.py](./backend/app/schemas/diagnosis.py)：

| 方法 | 路径 | 说明 | 关键参数 / 返回摘要 |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | 服务健康检查 | 返回 `{"status": "ok", "service": "edupulse-backend"}` |
| `GET` | `/api/samples` | 获取内置典型错题示例 | 返回 3 组初一/初二数学及初三物理错题示例（含标准 LaTeX） |
| `POST` | `/api/diagnose` | 执行三步错题诊断并落库 | 入参：`subject`, `grade`, `question_text`, `student_answer`<br>出参：`record_id`, `knowledge_point`, `error_type`, `diagnosis_summary`, `guiding_hint`, `variants`(2 题), `rag_sources`, `workflow_steps` |
| `GET` | `/api/history` | 获取历史诊断记录 | Query：`subject`（可选）、`limit`（默认 50，范围 1~200）；返回历史列表（含变式题与溯源依据） |
| `GET` | `/api/stats` | 获取学情聚合统计 | 返回 `total_records`、`knowledge_point_stats`（考点频次排行）、`error_type_stats`（5 类错因分布） |

**可观测错误码约定**：
- `503 Service Unavailable`：未在 `.env` 配置有效的 `LLM_API_KEY`。
- `502 Bad Gateway`：上游大模型接口调用失败，或在重试后输出仍未通过 JSON / Pydantic 校验（明确报错，不静默降级）。

---

## 专栏：AI 辅助开发（Vibe Coding）实践与 LaTeX JSON 容错问题解决复盘

### 一、AI 辅助开发（Vibe Coding）工程实践复盘

在 1~3 天冲刺高质量 MVP 的过程中，单纯依靠“即兴提问写代码”容易导致架构漂移与前后端接口割裂。本项目采用 **“规范约束 + 契约驱动 + 测试护栏”** 的结构化 Vibe Coding 方法：

1. **以 `CLAUDE.md` 作为最高工程宪章**
   在编码前先沉淀 [CLAUDE.md](./CLAUDE.md)，明确锁定轻量化技术栈（拒绝 LangChain/Redis/PostgreSQL 等重型依赖）、环境变量规范、RAG 溯源铁律与禁止过度工程的 MVP 边界，确保每轮 AI 生成的代码都在统一约束下收敛。
2. **Schema-First（先契约后实现）消除联调摩擦**
   先完成后端 [schemas/diagnosis.py](./backend/app/schemas/diagnosis.py)（Pydantic v2）与前端 [types/diagnosis.ts](./frontend/src/types/diagnosis.ts) 的一对一类型映射，随后并行开发 RAG 服务、Agent 编排器与 Vue 工作台组件，前后端联调阶段几乎零字段不匹配。
3. **测试先行/伴随护航**
   针对容易失真的核心链路（SQLite 级联、RAG 幂等入库、LaTeX 转义修复、Mock LLM 重试逻辑），同步编写 `unittest` 自动化用例，让每一次重构都能秒级回归验证。

| 阶段 | 任务内容 | 关键工程决策 |
| :--- | :--- | :--- |
| **Phase 0** | 工程规范与项目骨架初始化 | 制定 `CLAUDE.md`，建立前后端目录边界与 `.env.example` |
| **Phase 1** | 数据层与强契约建模 | 完成 SQLite ORM（`DiagnosisRecord` / `VariantQuestion`）与 Pydantic v2 Schema |
| **Phase 2** | 知识库与 RAG 检索引擎 | 编写 30 篇 K12 理科 Markdown 课标语料，实现 ChromaDB + 中文词法混合重排 |
| **Phase 3** | Agent 工作流与 LaTeX 容错 | 实现三步诊断状态机、`repair_latex_in_json` 修复器与校验失败反馈重试 |
| **Phase 4** | 前端工作台与容器化交付 | 实现 `markdown-it + KaTeX`、ECharts 学情看板、Nginx 反代与 `docker-compose.yml` |

---

### 二、技术攻坚复盘：K12 场景下 LLM 输出“LaTeX + JSON”转义崩坏与容错设计

#### 1. 问题现象与根因分析

要求大模型返回包含理科公式的 JSON 时，即使在 Prompt 中反复强调“反斜杠必须双写”，真实调用仍会高频出现三类导致前端公式碎裂或后端崩溃的故障：

1. **Markdown 围栏与冗余说明包裹**：模型在 `{"..."}` 外层输出 ```` ```json ```` 围栏或前后附带说明文本。
2. **非法 JSON 转义符报错**：例如 `$\sqrt{16}$`、`\alpha`、`\cdot` 中的 `\s`、`\a`、`\c` 不是合法 JSON 转义符，直接触发 `json.JSONDecodeError: Invalid \escape`。
3. **隐蔽的“合法转义字符碰撞”（最致命）**：部分常见 LaTeX 命令的首字母恰好与 JSON 标准控制字符转义重合：
   - `\frac{2x-1}{3}` 中的 `\f` 被静默解析为 **换页符（`\x0c`）**，`rac` 裸露；
   - `\times`、`\text{V}` 中的 `\t` 被静默解析为 **制表符（Tab）**；
   - `\right)` 中的 `\r` 被静默解析为 **回车符（CR）**；
   - `\begin`、`\beta` 中的 `\b` 被静默解析为 **退格符（BS）**；
   - `\neq`、`\nabla` 中的 `\n` 被静默解析为 **换行符（LF）**。
   这类错误 **不会触发 `JSONDecodeError`**，却会导致前端 KaTeX 渲染出乱码或残缺公式。

#### 2. 解决方案：三层纵深防御架构

在 [backend/app/services/llm_client.py](./backend/app/services/llm_client.py) 与 [frontend/src/utils/markdown.ts](./frontend/src/utils/markdown.ts) 中落地了三层防御机制：

1. **第一层：围栏剥离与 JSON 主干提取（`strip_markdown_fences`）**
   正则提取代码块内容，并基于最外层 `{ ... }` / `[ ... ]` 起止下标裁切出纯 JSON 片段。
2. **第二层：字符串级状态机转义修复（`repair_latex_in_json`）**
   不同于粗暴的全局正则替换（容易误伤正常换行符 `\n` 或 JSON 结构引号），系统实现了逐字符扫描的有限状态机，**仅在 JSON 字符串字面量（`in_string == True`）内部**进行上下文判定：
   - 保留合法的 `\"`、`\\`、`\/` 以及 4 位十六进制 `\uXXXX`；
   - 将字符串内部未转义的原始换行/制表符规范转义为 `\\n` / `\\r` / `\\t`；
   - 对 `\b` / `\f` / `\r` / `\t` 进行**单字符前瞻**：若后续字符为 ASCII 字母（如 `\frac`、`\times`、`\text`、`\right`、`\beta`），判定为 LaTeX 命令并补全为双反斜杠 `\\`；否则视为普通控制转义保留；
   - 对 `\n` 匹配 `_LATEX_N_COMMANDS` 词表（覆盖 `neq`、`nabla`、`notin`、`nu`、`ni` 等 12 个高频命令），精确区分“正文换行 `\n`”与“不等于符号 `\neq`”；
   - 其余所有非标准 JSON 转义 `\X` 统一补全为 `\\X`，并保留 `json.loads(stripped)` 兜底分支。
3. **第三层：Pydantic v2 校验与错因反馈自愈重试（`LLMClient.generate_structured`）**
   一旦仍出现 JSON 语法错误或业务契约错误（如 `error_type` 不在 5 个枚举值内、变式题数量不为 2），客户端会将上一次原始输出与具体 `ValidationError` 详情注入下一轮对话触发自动重试（默认 `max_retries=1`）；若重试后仍失败，显式抛出 `LLMValidationError` 并向上返回 `502`，保证系统行为完全可观测。
   在前端展示层，`markdown.ts` 注册了自定义 `mathBlockRule` 与 `mathInlineRule`，统一兼容 `$...$`、`$$...$$`、`\(...\)`、`\[...\]` 四种公式边界，并开启 `throwOnError: false`，彻底消除渲染白屏风险。

---

## 目录结构

```text
EduPulse/
├── backend/
│   ├── app/
│   │   ├── api/diagnosis.py          # /api/diagnose, /history, /stats, /samples 路由
│   │   ├── core/config.py            # pydantic-settings 配置管理
│   │   ├── db/                       # SQLite 引擎、建表与 ORM 模型
│   │   ├── schemas/diagnosis.py      # Pydantic v2 请求/响应/Agent 中间态契约
│   │   └── services/
│   │       ├── agent_workflow.py     # 三步 Agent 工作流编排
│   │       ├── llm_client.py         # OpenAI SDK + LaTeX JSON 状态机修复 + 重试
│   │       └── rag_service.py        # ChromaDB 知识库入库与混合重排检索
│   ├── data/knowledge/               # 30 份 K12 数学/物理课标与易错点 Markdown 语料
│   ├── tests/                        # 数据库契约与端到端管线单元测试
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/diagnosis.ts          # 类型安全 API 请求封装
│   │   ├── components/               # MathMarkdown、WorkflowStepper、RagSourcesPanel、AnalyticsDashboard 等
│   │   ├── types/diagnosis.ts        # 与后端对齐的 TypeScript 类型定义
│   │   ├── utils/markdown.ts         # markdown-it + KaTeX 公式解析扩展
│   │   └── views/WorkbenchView.vue   # 错题智能诊断主工作台
│   ├── Dockerfile
│   ├── nginx.conf                    # 生产环境静态托管与 /api 反向代理配置
│   └── package.json
├── docs/
│   └── product_research.md           # 产品需求与同类方案竞品调研报告
├── docker-compose.yml                # 前后端一键编排配置
├── .env.example                      # 环境变量配置模板
├── CLAUDE.md                         # 项目工程规范与架构约束
└── README.md
```
