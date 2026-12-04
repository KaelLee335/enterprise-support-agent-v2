# Enterprise Support Agent V2.5 — 项目工程审计

审计日期：2026-11-29

范围：现有 `D:\project_2` 仓库、当前项目虚拟环境、独立 V2.5 开发环境与非破坏性验证。

状态：Phase 0 审计报告；尚未开始 Phase 1 数据层改造。

## 1. 执行摘要

当前仓库是可运行的 V2.1 售后 Agent 演示项目，不是空白工程。它已经有 FastAPI、SQLite 业务数据、LangGraph 路由和人工审批、LangChain/Chroma 政策 RAG、MockShop/模拟物流、Vue 工作台、Langfuse Callback、pytest 和 Docker Compose。

V2.5 开发环境也已具备：本机 PostgreSQL 16.16、pgvector 0.8.7、SQLAlchemy/Alembic/psycopg 专用虚拟环境均可用。但这些只在独立环境中安装和启动，当前仓库的 `pyproject.toml`、`uv.lock`、`src/` 与项目 Compose 仍使用 SQLite + Chroma。对 V2.5 目标而言，数据库、业务流程、评估和观测属于“待迁移/待补齐”，不能按环境已安装推断为代码已集成。

本轮测试实测：Python 全量测试 **157 passed / 27.49s**；Vue `npm run build` 通过；只读 PostgreSQL 检查得到扩展 `vector 0.8.7`，目标开发库 `esa25` 的 `public` schema 当前没有业务表。审计未读取或修改项目持久 SQLite/Chroma，也没有启动、停止或重建容器。

## 2. Skills 与审计方法

- 在本机已安装目录和当前可用 Skills 中找到 `spec-driven-development`；已读取其完整 `SKILL.md`，采用“先明确规格、再分阶段计划、实现与验证分开”的做法。该 Skill 不构成代码质量保证。
- 没有找到 Addy Osmani 专用 Agent Skills。当前环境说明网络不可用，因此没有尝试在线安装，也没有虚构其名称或能力。
- 依据仓库源代码、测试、配置、数据集元信息和既有验收记录进行审计。运行了全量 pytest、Vue production build 与 PostgreSQL 只读探测。
- Docker 检查只使用 `docker ps`；没有运行 Compose up/down，也没有连接、读取、迁移项目 SQLite 业务数据。
- 既有本地 SQLite 备份和其他未提交工作区文件保持不变；不得将其纳入后续文档提交或迁移脚本。

## 3. 当前架构

```mermaid
flowchart LR
  UI[Vue 3 + Vite 工作台] --> API[FastAPI]
  API --> AUTH[固定 Demo Bearer → tenant membership / role]
  API --> GRAPH[LangGraph SupportState]
  GRAPH --> ROUTE[确定性规则路由]
  ROUTE --> SQL[(SQLite 业务库)]
  ROUTE --> RAG[LangChain Retriever]
  RAG --> CHROMA[(Chroma 持久向量库)]
  RAG --> MODEL[SiliconFlow Embedding / Qwen]
  ROUTE --> SHOP[MockShop Adapter / HTTP 服务]
  ROUTE --> LOGISTICS[模拟物流 HTTP 服务]
  GRAPH --> CHECKPOINT[(SQLite LangGraph Checkpointer)]
  API --> RUNS[(SQLite agent_runs / 审批 / 售后 / Webhook)]
  API --> LF[Langfuse Callback，可选]
```

主要实现位置：

- API 与生命周期：`src/support_agent/main.py`、`schemas.py`、`config.py`
- 身份：`src/support_agent/auth.py`
- 业务 SQL：`src/support_agent/db.py`
- Agent：`src/support_agent/agent/{state,nodes,graph}.py`
- RAG：`src/support_agent/rag/`
- 平台接入：`src/support_agent/integrations/`、`mock_shop_api.py`、`logistics.py`
- 观测：`observability.py`、`langfuse_observability.py`
- 前端：`frontend/src/`

## 4. 功能现状矩阵

| 领域 | 当前状态 | 审计证据与边界 |
|---|---|---|
| FastAPI | 已实现并有测试 | `/chat`、订单、审批、MockShop 售后、Webhook、知识检索、运行记录、评估资产等接口已存在。 |
| 身份与租户 | Demo 级已实现 | 固定 Bearer token 映射用户；角色和 customer binding 从 SQLite membership 查询。没有真实登录、密码、OAuth/OIDC 或租户注册流程。 |
| 关系数据 | SQLite 已实现 | `db.py` 定义 tenants、orders、demo_users、customers、tenant_users、service grants、订单 ownership、approval tasks/events、agent_runs、aftersale_requests、webhook_events、platform_order_states 等。 |
| 支持工单 | 未实现 | 当前没有 `support_tickets`、`ticket_messages` 或相应工单生命周期 API；对话只处理单次请求并留下最小 run 记录。 |
| Agent 路由 | 单轮确定性路由已实现 | `route_request` 主要用规则/正则识别单一 intent 和 order ID；没有一般性的多意图拆解、会话记忆或跨轮工单 State。 |
| 人工审批 | 已实现，需可靠性升级 | LangGraph `interrupt` + SQLite Checkpointer；审批任务在 SQLite。审批决定事务与 Graph resume 不原子，Thread/Run/Action 的持久关联不完整，异常恢复需要增强。 |
| 电商/物流 | 模拟 Adapter 已实现 | MockShop HTTP Adapter、租户/店铺权限、售后资格、幂等售后记录与 HMAC Webhook；不是商业平台真实连接。 |
| RAG | Chroma 版已实现 | 12 份政策 Markdown 进入 Chroma；每份当前通常为一个 Chunk；检索 Top-K 默认 4。现有编号校验不证明主张语义受证据支持。 |
| 业务规则 | 部分确定性保护已实现 | `answer_constraints.py` 含政策约束；RET-01/QUA-01 是明确的 V2 规则来源，后续必须原样保留。 |
| 无证据与低相关拒答 | 部分实现 | 空召回/依赖异常有安全降级；非空但不相关 Top-K 仍可能送入生成。历史距离校准不支持未经验证的统一阈值。 |
| 评估 | 开发与回归素材已实现 | 45 条 RAG 开发案例（36 条带证据标签）；OOS-v1/v2 各 15 条，均为已观察回归集；路由记录 35/35、Safety 4/4 是已保存历史结果，不是本轮新跑指标。 |
| Langfuse | 代码集成且已有实测 | 可选 Callback 记录请求和 Graph 节点，导出前有内容遮蔽。项目记录有 2026-11-25 合成问题的 Cloud Trace 验收；本轮未发送新 Trace。自托管配置在独立 Compose profile，当前未运行。 |
| 前端 | Vue 工作台已实现并验证构建 | 有 Dashboard、聊天、订单、审批、知识库、评估和观测页面；构建通过。页面已有功能依赖当前 API/SQLite/本地评估文件。 |
| Docker/CI | V2.1 Compose 与 CI 已实现 | 项目 Compose 启动 Agent、MockShop、Mock Logistics；没有 PostgreSQL。CI 运行 Python 测试、Vue build、Compose/Docker build 与 no-key smoke，没有 PostgreSQL 集成测试。 |
| SQLAlchemy/Alembic/pgvector | 仅开发环境就绪 | 独立 `D:\AI-Tools\esa25-env` 环境含 SQLAlchemy 2.1.9、Alembic 1.20.1、psycopg 3.3.9；这些不在项目锁文件/运行环境。 |

## 5. 数据库与数据现状

### 5.1 仓库当前业务库

- `src/support_agent/db.py` 是 SQLite 手写 SQL/Repository 边界，当前代码 `SCHEMA_VERSION = 1`。
- 迁移使用 `PRAGMA user_version`、显式事务、少量 SQLite 专用表重建和 `ALTER TABLE`；不是 Alembic。
- SQLite 通过 `connect()` 设置外键约束；订单、租户、任务、服务客户授权、Webhook 与订单状态等有唯一键、索引或复合范围约束。
- `DATABASE_PATH` 默认指向 `data/support_agent.db`；LangGraph 的 `SqliteSaver` 使用独立 checkpoint 文件。
- 初始化代码会幂等插入固定演示租户、角色和样例订单。历史 SQLite 文件和备份含持久演示数据，本轮未检查行内容。

### 5.2 独立 V2.5 数据库环境

经只读实测：

| 项目 | 结果 |
|---|---|
| 容器 | `esa25-pgvector`，healthy；端口 `localhost:5433 → container:5432` |
| PostgreSQL | 16.16 |
| pgvector 扩展 | 0.8.7；数据库支持 HNSW 与 IVFFlat access methods |
| 数据库 | `esa25` |
| `public` schema | 当前无业务表 |
| V2.5 Python venv | Python 3.12.10；SQLAlchemy 2.1.9、Alembic 1.20.1、psycopg 3.3.9 等已安装 |
| Langfuse 自托管容器 | 独立 Compose 中为可选 profile；当前 `docker ps` 未显示运行中的自托管 Langfuse 服务 |

该 PostgreSQL 是 V2.5 的空开发目标库，不代表应用已连接或数据已迁移。项目自己的 `.env`、业务 SQLite 与 Chroma 均未被本次探测读取。

## 6. RAG 与政策资产

1. `data/policies/` 中 12 份文件由 LangChain `Document` 加载，metadata 有 `source_id`、标题、来源文件、版本、Chunk ID 和内容 Hash。
2. 当前索引在 `data/vector_store/`；embedding 由 SiliconFlow 兼容 API 提供，默认 `BAAI/bge-large-zh-v1.5`；Chat 默认 Qwen。
3. `retrieve_policies()` 使用 query expansion 后调用 Chroma `similarity_search_with_score()`，Top-K 默认 4；返回原文和 distance。
4. `citation_check_passed` 只验证回答包含的编号是否来自本次召回来源，不是 Groundedness/事实蕴含证明。
5. 现有距离校准样本中，可回答与无答案距离有明显重叠，不足以设安全的统一拒答阈值。
6. Phase 2 应从政策原文重新生成 Embedding 写入 pgvector，核对源文件/Chunk/模型/维度/检索结果后切换；不能把 SQLite 或 Chroma 目录当成 PostgreSQL 迁移输入。
7. RET-01 与 QUA-01 现有文本必须保持原意和版本标识，不允许数据迁移时合并或改写。

## 7. Agent、审批与观测

- `SupportState` 保存 question、tenant/user/role、run/trace、order、evidence、answer 与 approval 字段；当前不含 message history 和明确 action lifecycle。
- LangGraph 路由到订单、物流、政策、拒绝、澄清、MockShop 或审批节点；当前主要为一个 intent 一次执行。
- 请求中创建 `agent_runs`；退款演示节点通过 `interrupt()` 暂停，审批 API 校验当前角色和分配后写 SQLite，再 `Command(resume=...)`。
- Approval task 关联 `thread_id`，Graph State 内有 `run_id`，但任务表没有明确 `run_id`/`action_id` 关联；DB 决定提交和 checkpoint resume 跨库，失败时不能在同一个 SQL 事务回滚。
- Langfuse 现有代码将原始输入/输出掩码后导出，结构性观测可用。V2.5 扩展需评估哪些 tenant/request identifiers 可进入外部观测系统，避免把 tenant ID/PII 作为 span 属性无审查外传。

## 8. 测试、CI 与已有评估

本轮验证结果：

- `.venv\Scripts\python.exe -m pytest -q --basetemp=.pytest-tmp-phase0 -p no:cacheprovider` → **157 passed / 27.49s**。
- `frontend\npm run build` → Vite production build 通过（35 modules）。
- PostgreSQL 检查全部只读：连接成功、vector extension 可见、public schema 无业务表。
- 项目运行容器在审计前已存在且 healthy；本轮没有运行 Compose 命令。

已有评估素材：

- `data/evaluation/v1_eval_cases.json`：45 条，36 条带 `required_evidence`。
- `data/evaluation/oos/rag_oos_v1.json`、`rag_oos_v2_holdout.json`：各 15 条；两者均已参与开发/复核，不能再称为盲测。
- `data/evaluation/v2_agent_routes.json`：2026-11-18 保存的 35/35 确定性路由结果。
- `data/evaluation/v2_agent_safety.json`：4/4 安全路由记录。
- `data/evaluation/grounding/rag_grounding_claim_cases_v1.draft.json`：15 条待人工审查草稿。案例和主张标签审批前不实现评估 runner；新数据的真实模型调用需单独授权。

自动指标需按数据集、执行时间、模型与筛查规则分开报告。既有 OOS 词面筛查通过率不能表述为语义准确率。

## 9. 主要技术债务与风险

| 优先级 | 问题 | 风险/影响 | 推荐处理阶段 |
|---|---|---|---|
| P0 | 业务库是 SQLite，V2.5 target 尚未落到 repo dependencies/models/migrations | 数据库新栈有了，但代码仍走旧栈；误把环境当成迁移完成 | Phase 1 |
| P0 | 没有 support ticket / message 数据模型与生命周期 | 复杂、多轮、混合意图请求缺少稳定业务上下文 | Phase 1/3 |
| P1 | 审批 DB commit 与 LangGraph resume 分离，任务缺少 action/run 强关联 | 中断/超时/重试可能形成“已审批但 Graph 未完成”状态 | Phase 4 |
| P1 | 合法 citation ID 不等于证据支持结论 | 可能产生无关证据下的错误主张 | Phase 2/6 |
| P1 | 非空低相关 Top-K 没有经验证的拒答门 | 不相关政策可能进入生成；全局距离阈值现无依据 | Phase 2/6 |
| P1 | 当前固定身份和单意图规则不足以表示真实客户流程 | 多轮、混合意图、实体提取需要独立状态和评估 | Phase 3/6 |
| P1 | CI 不含 PostgreSQL/pgvector 服务验证 | 新后端模型/迁移无法在 CI 发现兼容性问题 | Phase 1 |
| P2 | Evaluation 文件与线上运行历史分离，Bad Case 尚无生命周期管理 | 不能按评估版本、追踪、修复建立可靠关联 | Phase 5/6/8 |
| P2 | Langfuse 多为结构性 Trace；成本/完整工具耗时/业务结果不是完整的持久指标 | 无法形成完整 SLA/成本分析 | Phase 7 |
| P2 | 客服数据语料许可、脱敏、会话划分尚未形成项目数据流水线 | 版权、隐私、数据泄漏和评测污染风险 | Phase 5 |

## 10. 审计结论与依赖关系

建议顺序：**Phase 1 数据层与模型 → Phase 2 pgvector RAG → Phase 3 业务生命周期 → Phase 4 Agent/HITL 可靠性 → Phase 5 数据处理与案例 → Phase 6 评估与 Bad Case → Phase 7 观测补全 → Phase 8 前端/交付对齐**。

Phase 2 的知识表和 Phase 3 的业务接口都依赖 Phase 1 的多租户模型。Phase 4 需要稳定的 ticket/action/approval 数据模型。Phase 6 需要 Phase 3/4 的业务结果字段，也应与实际客服数据许可策略一起完成。Phase 7 可在 Phase 1 后增量补充 trace linkage，但只有稳定的 `run_id`/`action_id` 才能形成全链路关联。Phase 8 应基于真实后端/评估历史，不用硬编码指标替代。

**Phase 0 验收建议：**用户审核本报告、`REFACTOR_PLAN.md` 与 `ARCHITECTURE.md`。本轮到此暂停，未经 Phase 0 验收不开始 Phase 1。
