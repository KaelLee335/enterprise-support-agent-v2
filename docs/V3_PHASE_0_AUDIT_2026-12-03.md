# Enterprise Support Agent V3 — Phase 0 项目现状审计

审计日期：2026-12-03  
审计范围：当前 `D:\project_2` 工作区、GitHub `main` 对应提交、SQLite/PG 结构、Agent/RAG/观测代码、前端、测试与 Compose。  
原则：以当前代码和只读数据库检查为依据；不迁移 Schema、不改运行逻辑、不写向量、不部署。

## 结论摘要

当前项目已有一套可运行的售后业务 Agent：FastAPI 接口、租户/角色身份、SQLite 与 PostgreSQL 存储、订单与工单、政策 RAG、LangGraph 路由与人工审批、Vue 工作台、测试和 Langfuse 接口均已存在。V3 应在这些能力上增量扩展，不应重建 Agent、RAG、审批、PostgreSQL 或前端。

Phase 4.10 的退款阶段边界修复在本地代码和报告中存在。按隔离测试配置重新运行后，当前工作区 **243 项测试通过**；因此“239 项”是 12 月 1 日时的历史数字，不是本次最新总数。

本次也发现需要用户知情的数据库副作用：第一次测试未覆盖本机 `.env` 的 PostgreSQL 后端设置，30 项失败、213 项通过。随后从 PostgreSQL 只读统计发现测试起始时间窗后有多张表出现新行。**没有删除或回滚这些记录。** 因无测试前行数快照，不能把时间窗内全部增量都绝对归因于该次测试；详细数量见“测试安全与数据状态”。

## 仓库与发布状态

- 当前分支：`main`；HEAD 与审计时 `origin/main` 均为 `7a1cf9d`。
- 生成 Phase 0 文档前，工作树快照有 **29 个已跟踪文件修改、89 个未跟踪条目**；生成后读数为 29 个修改、92 个未跟踪条目。既有本地内容包括 Phase 2 Ticket/Conversation、Phase 4 grounding 修复、报告、迁移、测试和前端页面；没有自动暂存或提交。
- GitHub `main` 的 `7a1cf9d` 对应 Actions run `46670295308`（run #53）通过，包含 pytest、Vue 构建、Compose 配置、Docker 镜像构建和无 API Key 容器冒烟。该 CI 结果只覆盖已推送提交，不覆盖本地未提交改动。
- 已在本会话的独立克隆验证 GitHub 版本：`uv sync --locked --extra dev` 完成，**194 项测试通过**，Vue 构建与 Compose 配置通过；Docker 镜像构建在本机因 Docker RPC EOF 两次失败，但同提交 CI 的 Docker build/smoke 成功。
- 因此 README/公开仓库所展示的版本与本机 V3 Phase 0 所审计的完整工作树不是同一份内容。开始 V3 业务开发前，建议先确定这些未提交改动的归属与基线；本阶段没有替用户整理、提交或推送。

现有 `docs/PROJECT_AUDIT.md` 与 `docs/REFACTOR_PLAN.md` 是 V2.5 工程审计和路线历史文档。本次没有覆盖它们；V3 状态以本报告为准，待用户验收后再决定是否合并整理旧计划。

## 当前架构

```mermaid
flowchart LR
  U[Vue 3 工作台] -->|Bearer 演示身份 / HTTP| F[FastAPI]
  F --> A[身份认证与租户授权]
  A --> G[LangGraph StateGraph]
  G --> R[确定性意图路由与业务规则]
  R --> SQL[(PostgreSQL 业务数据 / SQLite 本地与 Checkpoint)]
  R --> RET[政策 Retriever]
  RET --> CH[(Chroma 默认政策检索)]
  RET -. 实验后端 .-> PGV[(PostgreSQL + pgvector)]
  R --> MOCK[MockShop / 模拟物流 Adapter]
  G --> H[人工审批 / Checkpoint 恢复]
  G --> OBS[本地 Run 记录 / 可选 Langfuse Trace]
  OBS --> E[pytest / RAG 与 Agent 评估]
```

**数据流：**请求进入 FastAPI 后，从可信 Bearer 身份映射 tenant/user/role；LangGraph 依据确定性规则路由到订单、物流、政策、模拟电商售后、澄清或审批节点；Repository/Adapter 分别读取结构化数据或政策证据；运行和审批状态写入现有存储；Langfuse 为可选观测出口。

## 模块状态

| 领域 | 当前实现与证据 | V3 结论 |
|---|---|---|
| API 与身份 | `src/support_agent/main.py`、`auth.py`、`integrations/permissions.py`；Bearer 映射固定演示身份，按 tenant/role/customer scope 授权 | 保留；ML/LLM 不得成为授权来源 |
| 业务数据 | SQLite `user_version=3`，包括 tenant、customer、order、order ownership、售后、审批、ticket、message、run、webhook 等；PG 使用 SQLAlchemy/Alembic | 复用现有 Repository 和迁移；仅对真实缺口做增量建模 |
| PostgreSQL | `esa25` 只读检查成功，revision `e4c281a8d2f0`；22 张 public base tables | PostgreSQL 已能承担主业务存储，不是待从零建设的功能 |
| pgvector | PostgreSQL extension `vector` 为 `0.8.7`；已有 `knowledge_documents` / `knowledge_chunks` 和实验隔离字段 | 保留现有模型隔离与过滤；不覆盖历史 Chroma/PG 索引 |
| RAG | Chroma 默认后端；可切换 PGVector；Embedding Adapter、Chunk/Metadata、评估、查询扩展与确定性答案约束已存在 | Phase 4 只补业务边界；后续比较 BM25/Hybrid/Reranker 前先建立可比基线 |
| Agent | `agent/graph.py` + `agent/nodes.py`；LangGraph StateGraph、条件路由、Thread/Checkpoint、审批暂停/恢复、失败和工具事件 | 复用图与身份校验；ML 分类作为建议信号，不替代规则 |
| Ticket | 本地工作树含 Ticket Repository/API、消息关联、`TicketsPage.vue` 和测试；未全部进入 GitHub HEAD | 可在其上扩充生命周期/统计，不另建平行工单系统 |
| Langfuse | `.env` 中启用配置存在；代码以 LangChain CallbackHandler 建 Trace，并对 span 输入/输出做遮蔽 | 本次只核对配置和代码，没有发 Trace；历史 11/25 曾有真实合成 Trace 验证 |
| Vue | Dashboard、Chat、Orders、Approvals、Knowledge、Evaluation、Observability；本地还有 Tickets 页面 | 保留工作台与设计系统，新增必要运营分析页/组件 |
| ML | `pyproject.toml` 无 Pandas、scikit-learn、XGBoost；源码/脚本没有 TF-IDF、Logistic Regression、train/test 评估流程 | 这是 V3 的主要新增技术能力，应从小型、许可清晰的分类基线开始 |
| ETL | 有种子 JSON 初始化、政策索引和公开语料预检；没有通用客户/订单/工单 CSV/JSON 导入、质量报告与幂等导入流水线 | 需要新增独立导入模块，先 dry-run、质量校验，再执行写入 |
| 检索实验 | 有 dense Chroma/pgvector、查询扩展和检索评估；没有 BM25、Cross-Encoder 或系统化稀疏/混合对照实现 | Phase 4 是新增对照实验，不是重写 Retriever |
| 运营分析 | 已有运行/审批计数、评估结果页和 Trace/Run 可见性 | 尚无稳定的工单分类分布、SLA、自动处理率、ML 指标等完整运营 KPI |
| FDE 交付 | 已有 API 参考、演示 Runbook、故障指南、架构/评估说明 | 后续整理 BRD、数据字典、映射、UAT、部署/限制清单，不复制已存在文档 |

### 当前关系型模型摘要

只读检查所得 SQLite 业务库：`integrity_check=ok`、`user_version=3`、外键检查 0 项；包含 16 张业务表。PG `esa25`：revision `e4c281a8d2f0`、pgvector `0.8.7`、22 张 public base tables。共同已覆盖 tenants、users/memberships、customers、orders、order_items、ownership/grants、tickets/messages、approval tasks/events、agent runs、webhooks 与知识文档/Chunks 等。

V3 规格中的 `products`、`model_predictions`、`human_reviews`、统一 `audit_logs` 不应机械照抄进库。当前应先确定是否需要独立商品主数据、模型预测审计或人工复核实体；现有订单明细、AgentRun、审批事件已覆盖一部分关联需求。Phase 2 只提出模型/字段差异，不执行持久迁移。

## Phase 4.10 核验

- 报告：`reports/phase4/grounding_badcase_gnd13_fix.md`。
- 规则位置：`src/support_agent/rag/answer_constraints.py` 中的退款阶段规则；调用链经过 `agent/nodes.py` 的政策检索/答复节点。
- 回归：`tests/test_rag.py::test_refund_stage_question_does_not_infer_live_request_status`，并由退款边界用例覆盖。
- 行为目标：POL-06 两段时限分别说明；不把“检验通过两天”推断成该订单已发起退款；明确系统不能查实时状态。
- 历史报告记录：239 passed。当前隔离回归：243 passed / 41.87s。这里证明代码和回归测试通过，不等同于全套真实模型语义盲测。

## 测试、运行与数据状态

### 正确隔离后

```powershell
uv run --locked pytest -q --basetemp=.pytest-tmp-v3-phase0-isolated
```

通过前使用进程级设置：`V25_ORDER_STORAGE_BACKEND=sqlite`、`V25_RAG_STORAGE_BACKEND=chroma`、`DATABASE_URL=`、`LANGFUSE_ENABLED=false`、`SILICONFLOW_API_KEY=`。这样不改 `.env`、不连持久 PG、不调用外部模型。结果：**243 passed / 41.87s**。

另有当前前端 `npm run build` 通过、`docker compose config --quiet` 通过。没有重建/启动 Docker 项目。读取到 Docker 的 `project2-support-agent-1` 正在 restart loop（exit code 3）；MockShop、Mock Logistics、PGVector 容器显示 healthy。此处未查看可能包含请求数据的日志，也未重启容器。

### 错误配置测试尝试与数据提醒

第一次测试未覆盖本机 `.env` 的 `V25_ORDER_STORAGE_BACKEND=postgres`、Langfuse 启用和 Key 配置，结果 30 failed / 213 passed。期间 API 测试确实连接了 `esa25`，未执行 schema migration。随后只读查询统计测试起始时间窗（2026-12-03 04:19 UTC 之后）发现：support_tickets 5、ticket_messages 10、agent_runs 39、approval_tasks 14、approval_task_events 19、aftersale_requests 4、webhook_events 5 条新增行。

由于没有运行前行数快照且数据库可能有并发写入，不能把所有行绝对断定为本次测试所写；但数量与 API 测试运行窗口相符，应视为**疑似测试夹具数据**。本次没有清理/回滚。请用户检查后再决定是否按精确 ID 删除；若需要 Codex 处理，应先输出只读候选清单和影响/回滚方案，再等批准。

该首次尝试不是有效验收结果。它说明本项目在“直接用开发 `.env` 跑 pytest”的情况下可能把测试写入 PG；后续必须使用隔离后端或独立测试数据库。

### 当前服务观察

只读 `docker ps`：PG 容器健康；两个模拟服务健康；`project2-support-agent-1` 状态为 restarting、exit code 3。尚未诊断原因，也没有重启或部署。

## 可以直接复用的代码

1. `src/support_agent/persistence/models.py`、`repositories.py`、`postgres_db.py`、`db.py`：已有实体、租户约束和两种存储实现。
2. `src/support_agent/rag/retrieval.py`、`pgvector_store.py`、`index.py`、`evaluation.py`：复用检索协议、索引隔离、评估指标和来源 metadata。
3. `src/support_agent/agent/state.py`、`graph.py`、`nodes.py`：复用 State 与受控流程；分类服务可作为一个可测节点接入，但规则优先。
4. `src/support_agent/integrations/permissions.py`、`factory.py`、`base.py`：数据接入先扩展 Adapter/权限服务，不让 Agent 猜表关系。
5. Vue 现有页面、API client 和路由：直接扩展现有工作台。
6. 已有 evaluation、Langfuse tracing、故障回归测试：用于模型与 Agent 的可追踪评估。

## Phase 4 最终验收清单

- [x] 订单状态与政策时限分离；GND-13 不推断实时退款状态。
- [x] 当前代码回归集 243 项通过（SQLite/Chroma 隔离配置）。
- [x] 当前 Vue 构建和 Compose 配置解析通过。
- [ ] 逐条人工审核所有已观察的 RAG grounding 答案和失败分类，不把引用 ID 有效当作语义支撑证明。
- [ ] 复核关键无证据、政策冲突、订单与政策混淆、转人工边界，并保留各版本报告。
- [ ] 对 Docker agent restart loop 完成独立诊断与实机验收。
- [ ] 将最终接受的本地变更整理入 GitHub 后，在干净克隆上复验同一提交。
- [ ] 用户明确验收 Phase 4；验收前不开始 Phase 1 修改业务代码。

## V3 路线建议

1. **Phase 0（本次）**：审计并冻结事实、风险和基线；已完成文档与教学材料。先处理疑似 PG 测试数据的人工复核。
2. **Phase 1 — Phase 4 收尾**：人工复核真实观察集；针对未解决 Bad Case 做小范围修复、回归、报告；单独诊断 Docker restart loop；用户验收后再继续。
3. **Phase 2 — 业务数据工程**：基于现有模型补 ERD/字典/关系查询；新增 CSV/JSON ETL 的 dry-run、校验、幂等和导入报告；先用虚构数据，不迁移持久库。
4. **Phase 3 — ML 分类基线**：选许可清楚的数据；按会话/来源分组切分，TF-IDF + Logistic Regression，报告 Macro-F1/类别结果/混淆矩阵/延迟和错误案例；与现有规则路由并行，不替代权限和业务规则。
5. **Phase 4 — 检索对照**：固定数据、Chunks、query/gold，比较现有 dense、BM25、hybrid，只有有证据表明需要时再测 reranker。
6. **Phase 5 — Hybrid Agent**：把 ML 置信与不确定性作为 LangGraph 的路由特征；规则与 ACL 最终裁决，高风险人工审核，补超时/重试/幂等与审计测试。
7. **Phase 6 — 评估与可观测**：把 ML/RAG/Agent/system 指标串到已有 Langfuse 和评估工件，失败样本转回归用例。
8. **Phase 7 — 运营与 FDE 交付**：只添加来源明确、计算可验证的运营指标；整理 BRD、ERD、Data Dictionary、Mapping、UAT、部署与故障资料和可配置价值假设模型。

## 本阶段改动

仅新增 Phase 0 审计与学习文档；未改 Python/SQL/业务规则/数据库 Schema/向量索引/部署配置，未提交或推送。完整教学导航见 [`docs/learning/index.html`](learning/index.html)。
