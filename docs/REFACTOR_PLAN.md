# Enterprise Support Agent V2.5 — 重构计划

状态：Phase 0 于 2026-11-29 验收；Phase 1 本机实现与验证完成，用户要求暂缓 GitHub 推送/Actions，先跑通电商数据链路。当前正在本地实施 Phase 2 pgvector RAG；SQLite 与 Chroma 仍独立保留，没有导入旧数据。

原则：在 V2.1 可运行链路上增量改造；不清理、不覆盖旧 SQLite/Chroma，不一次性重写前端或 Agent。

## 1. 目标与范围

逐步将业务数据从 SQLite 迁到 PostgreSQL/SQLAlchemy/Alembic，将政策检索从 Chroma 迁到 pgvector，并补齐工单/多轮处理、可恢复审批、客服数据评估和运行追踪。保留现有政策原文、权限边界、MockShop Adapter、Vue 工作台与可复用测试。

Phase 0 的审计和本计划不修改运行代码。每个后续阶段独立实施、验证并由用户验收后再进入下一阶段。

## 2. 能力地图与依赖

| 模块 ID | 职责 | 依赖 |
|---|---|---|
| `db-platform` | SQLAlchemy 2.x、PostgreSQL engine/session、Alembic、CI PG service | — |
| `tenant-domain` | tenants/users/memberships/customers/orders/tickets/actions 等领域模型与 Repository | `db-platform` |
| `rag-pgvector` | 文档版本、Chunk、Embedding、metadata、pgvector Retriever 与拒答评估 | `db-platform` |
| `agent-workflow` | LangGraph State、多意图分解、工具、审批动作、checkpoint/resume | `tenant-domain`, `rag-pgvector` |
| `support-data` | 公开/合成对话数据许可审查、脱敏、规范化、会话切分 | `agent-workflow` 定义的标注契约 |
| `evaluation` | RAG/路由/实体/工具/任务/Policy/业务结果指标与 Bad Case | `support-data`, `agent-workflow`, `rag-pgvector` |
| `observability` | Request/Thread/Run/Action/Node/Tool/Retrieval/Approval Trace 关联 | `agent-workflow` 稳定 ID |
| `workbench` | 现有 Vue 功能对齐新 API、证据、审批、指标和 Bad Case | `tenant-domain`, `agent-workflow`, `evaluation`, `observability` |

建议构建顺序：`db-platform → tenant-domain → rag-pgvector → agent-workflow → support-data → evaluation`；`observability` 在 `agent-workflow` 标识稳定后深化；`workbench` 在后端接口与评估数据契约稳定后改造。

## 3. 阶段、交付物与验收

### Phase 0：工程审计与重构设计 — 已验收（2026-11-29）

交付：[工程审计](PROJECT_AUDIT.md)、[架构图与 ERD](ARCHITECTURE.md)、本计划。验收用户认可现状、依赖顺序、数据方案和风险。验收前不启动 Phase 1。

### Phase 1：PostgreSQL + SQLAlchemy + Alembic — 本机实现完成，发布延后

**本阶段目标：**让项目代码能以 PostgreSQL 为业务库，SQLite 原库保持独立备份/回退来源，不立即删除。

步骤：

1. 增加配置和连接管理：独立 `DATABASE_URL`、SQLAlchemy Engine/Session 生命周期、连接池参数、启动时连接检查；凭据只由本地 `.env` 提供。
2. 建立模型/Repository：从现有查询和实际售后工作流中抽出 Tenant、User/Membership、Customer、Order/OrderItem、Approval/Action、Webhook/After-sale 等模型；不机械照抄规格字段。
3. 建立 Alembic 初始迁移：外键、复合唯一键、tenant scope、状态约束、必要索引；迁移脚本可重复验证并提供 downgrade/恢复说明。
4. 建立独立开发数据初始化：只装载明确的合成演示样例；不复制现有 D 盘 SQLite 内容。
5. 逐个替换 SQLite Repository，保持 FastAPI API 响应格式；保留或隔离 checkpoint 的 SQLite 存储，等 Phase 4 再决定 checkpoint PostgreSQL 化。
6. 更新项目 Compose 与 CI：加入项目 PG 服务或 CI Postgres service、健康检查、无密钥 smoke 和隔离测试数据库。
7. 验证同租户授权、跨租户拒绝、事务回滚、连接错误、Alembic upgrade/downgrade 和现有 API 回归。

**实施记录（2026-11-29）：**SQLAlchemy/Alembic/psycopg 依赖锁定；18 个业务表、4 条 migration、幂等合成 seed 和按权限过滤的订单 Repository 已完成。显式 PG 模式已分派成员/订单、Dashboard、审批/分配、Agent Run、售后、Webhook、MockShop 授权等 `db.py` 函数；checkpoint 仍使用 SQLite。真实 PG 16.16 migration/schema check、重复 seed、授权/幂等/事件状态/审批/运行记录 smoke、订单 FastAPI API、完整 pytest 163 passed、Vue/Compose 检查通过。详情见 [`Phase 1 PostgreSQL 实施记录`](phase1_postgres_foundation.md)。

**本机验收结果：**FastAPI + PostgreSQL 路由 smoke 已覆盖 Dashboard、订单/运行列表、审批列表/历史、审批决策及 LangGraph SQLite checkpoint resume、MockShop scope、售后与 Webhook。独立随机临时数据库通过 Alembic upgrade→downgrade→upgrade、schema drift、custom backup 与 pg_restore 恢复；配置的 `esa25` public schema 前后未变。全量 pytest 163 passed，锁文件、编译、差异、Compose 静态解析、Vue build 均通过。此前一次 schema 隔离错误导致专用开发 PG 曾被恢复；该事故已如实记录，当前 public schema 未降级。用户决定待电商数据链路跑通后再推送，因此 Actions 与用户最终验收均延后。SQLite 仍为默认与回退；旧 SQLite/Chroma 未导入或修改。

**验收：**新 clone 可锁定安装；Alembic 从空开发库建表；关键 API 使用 PostgreSQL 查询；SQL 测试覆盖 tenant ownership；CI 可运行 PG 集成测试；现有 SQLite/Chroma 文件未被删除或改写。

**数据迁移边界：**本阶段先部署空 schema + 合成 fixtures。若需要迁移 D 盘 SQLite：另行生成只读盘点、备份/恢复流程、dry-run 导入报告和逐表差异；经用户审核和明确批准后才能导入，旧 SQLite 保留为回退源。

### Phase 2：pgvector + RAG 重构

**本机实施状态（2026-11-29）：**已新增知识文档/Chunk 模型与 pgvector(1024) migration、可选 Retriever、dry-run 索引器和 Chroma/PG 对照脚本；默认仍用 Chroma。专用 PG migration 与 `alembic check` 通过；Mock/离线测试 13 项、临时 SQLite migration 往返通过；全套 pytest 170 passed。没有真实 Embedding 调用、没有政策文本写入 PG。真实索引及 36 条有证据标签的开发集对照需在获得单独外发授权后进行。推送延后至电商数据链路跑通。

1. 将政策文档版本与 Chunk 写入 PostgreSQL；Embedding dimension/model/version 同步落元数据。
2. 初始维度按当前 `BAAI/bge-large-zh-v1.5` 的 1024 维计划，建表前运行维度断言；支持 metadata filter 和 tenant/public scope。
3. 根据数据规模先用精确 Top-K 验证；完成基线后再评估 HNSW/IVFFlat，不为了启用索引而盲目配置。
4. 保持 `data/policies/*.md` 为权威来源，重新 embedding 导入；不将 Chroma 内部文件直接复制到 PG。
5. 对照 Chroma 固定测试：Hit@K、Recall@K、MRR、过滤正确性、来源展示、无证据/低相关拒答与错误模型降级。
6. 测试通过后切换 Retriever；保留 Chroma 快照与回退开关，达到用户验收后再决定是否清理旧索引。

**验收：**可入库、按模型与政策元数据检索、返回 Chunk 原文/来源/距离、验证租户过滤；无证据不生成政策结论；Top-K 指标与 Chroma 使用相同数据/查询对照并报告差异。

### Phase 3：真实客服业务流程完善

1. 按 `ticket → messages → linked customer/order → intents/entities → evidence/rules → action/approval → resolution` 建立业务生命周期。
2. 当前确定性规则继续用于明确动作权限和规则；LLM 仅辅助意图/实体抽取、澄清与语言组织。
3. 增量支持订单、物流、退货/退款进度、质量、定制商品、多意图、信息不足、政策冲突和人工升级。
4. 保留现有 Customer/Service/Approver/Admin tenant scope 和 MockShop Adapter；不把模拟数据说成真实业务。
5. RET-01/QUA-01 以政策源文件作 gold，加入专项回归。

**验收：**每类请求落到可观察的业务状态/路由；多意图能分解或澄清；SQL 数据和政策证据来源分别展示；LLM 不独自决定资格或跨租户数据访问。

### Phase 4：LangGraph、审批、状态恢复与可靠性

1. 明确 `thread_id`（流程上下文）、`run_id`（一次执行）、`action_id`（业务动作）和 `idempotency_key`（动作重试键）的关系。
2. 将动作 intent、审批决定和动作结果持久关联；优先使用 PostgreSQL 事务 + outbox/可重试动作记录，消除 DB decision 与 Graph resume 的不可恢复窗口。
3. 审批恢复时始终以当前可信身份重新校验分配；同一 action 重试返回原结果，冲突 payload 拒绝。
4. 使用持久化 checkpoint；在 Phase 1 数据库稳定后评估 LangGraph PostgreSQL checkpointer，迁移前保留 SQLite checkpoint 和备份。
5. 对中断、超时、恢复失败、客户端断开、服务重启、重复与并发提交做故障注入。

**验收：**数据库动作状态与 Graph 状态最终一致；所有重试不重复执行；重启后可从持久动作/Checkpoint 继续；未授权审批不消费动作；全程可用 ID 关联审计事件。

### Phase 5：客服数据集与数据工程

1. 先检查 ABCD、JDDC、E-commerce Dialogue、Chinese Ambiguous Reference、CSDS、ECom-Bench 等来源的许可证、使用和再分发限制。
2. 数据下载前决定只存元数据、仅本地缓存还是允许再分发；不把完整外部原始语料上传 GitHub，除非许可证明确允许。
3. 实现可重复清洗流水线：解析→去重→隐私检查→会话分段→角色标准化→标签→Train/Dev/Validation/Test 按会话划分。
4. 建立约 100 条起始高质量案例，逐条标注真实/合成/人工改写来源，不把合成样本称为真实对话。
5. Evaluation 样本/运行可放隔离目录或单独库，不默认塞入线上业务 DB。

**验收：**来源/许可证可追溯、敏感信息检查可运行、无会话泄漏、原始政策文档优先级高于历史客服答复。

### Phase 6：Agent Evaluation 与 Bad Case

建立每项有定义/公式/数据/局限的指标：intent、多意图、实体、Recall@K/MRR/Context Precision/Recall/Groundedness、Tool Selection/Execution、Task Success、Handoff、Policy Compliance、Resolution、latency/cost/failure/retry。

Bad Case 模板包含 request、expected/actual、失败节点、类别、严重程度、根因、修复与回归用例。Dev/Validation/Test 按 conversation 分离；不把规则筛查率合称准确率，也不制造无解释总分。

**验收：**至少一条失败案例完整经历定位、归因、修复、回归；报告能复现且保留人工审核分母。

### Phase 7：Langfuse 可观测性

在已有 Trace 基础上关联 request/thread/tenant-scope hash/run/action/intent/node/tool/retrieval/generation/approval/final result；补充 latency、token/cost 和失败类型时，明确数据来源与脱敏策略。优先保留当前内容掩码；外发的租户标识需用受控 pseudonymous ID。

**验收：**一次多步骤模拟售后请求可在 Trace 中定位各节点、检索、工具、审批和终态；敏感字段不被导出；测试验证 Langfuse 不可用时业务路径 fail-open。

### Phase 8：前端升级与交付

保留 Vue 3/Vite；对接真实 API 数据，展示 ticket/order、Agent 事件、RAG 证据、审批状态、Trace 链接、Evaluation 历史和 Bad Case。先建立接口契约与权限测试，再逐屏升级。

**验收：**没有硬编码运行指标；每项展示有对应 API/Artifact/Trace 来源；Customer/Service/Approver 页面按权限边界显示；主要链路手工验收并保存截图/演示步骤。

## 4. 迁移与回滚原则

1. SQLite 与 Chroma 先冻结为旧版可回退资产；不得在开发验证时 truncate/clear。
2. 先以空 PostgreSQL schema 和合成数据通过所有测试，不触碰真实持久 SQLite。
3. 数据迁移先只读盘点与 dry-run；先备份、校验行数/主外键/tenant ownership/状态汇总，再请求用户批准写入。
4. 首次新库部署并行保留旧库；应用切换必须可通过配置回退旧版本，直到用户验收。
5. pgvector 索引由规范政策文件重新构建，模型、维度、Chunk Hash 和版本可追踪；保留旧 Chroma 快照直到验收。
6. 数据库 schema 每阶段使用 Alembic migration；发布前在空库、升级库、恢复库分别验证 upgrade/downgrade 和备份还原。

## 5. 测试策略

- 单元：领域规则、Pydantic DTO、检索计分器、ID/幂等策略、状态迁移。
- 数据访问：临时 PostgreSQL/transaction rollback、复合外键、租户 SQL scope、Alembic upgrade/downgrade。
- Agent：Fake LLM/Embedding 测路由、工具选择、interrupt/resume/重试；Mock 结果明确标记为离线特征测试。
- RAG：真实 Embedding/模型仅在经用户授权后运行；评估数据与原 45 条/OOS 文件分开。
- API：FastAPI TestClient 覆盖 auth/tenant/ticket/approval/error contracts。
- CI：锁定依赖、Python 3.12、Postgres+pgvector service、pytest、Vue build、Compose config、容器 smoke。
- 数据迁移：只用隔离临时数据库；真实 D 盘/WSL 数据单独备份和批准。

## 6. 学习里程碑

遵循用户重点：LangChain → LangGraph → RAG → SQL → FastAPI。每个阶段结合实际代码解释调用链、边界、替代方案和测试；实现关键模块前先解释当前架构和设计，新知识按阶段讲，不一次堆完。

## 7. 需单独确认的动作

- 将任何现存 SQLite 业务数据导入 PostgreSQL、改写 D 盘/WSL 数据或迁移 checkpoint。
- 对 Chroma 做切换后删除、重建或清空。
- 真实客服语料下载/再分发、真实数据外发给模型或 Langfuse。
- 对现有线上/WSL Compose 进行切换或改变端口/运行行为。
- 删除旧模块、改写 RET-01/QUA-01 原始政策，或做不可逆 schema/data 操作。
- 提交/推送包含敏感内容的变更。

普通本地代码编辑、临时数据库测试、文档更新和可逆的隔离开发环境验证可按阶段执行；每阶段的验收仍由用户决定。

## 8. 当前推进点

Phase 0 已由用户验收。Phase 1 本地实现完成，GitHub Actions/推送按用户要求延后。Phase 2 正在本地构建 pgvector RAG，Chroma 保持默认；不得触碰旧 SQLite/Chroma。真实 Embedding 索引前需单独授权。随后进入 Phase 3，优先跑通电商工单/对话/订单数据链路；该链路完成并由用户验收前不推送 GitHub。
