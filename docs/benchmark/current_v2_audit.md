# 当前 V2 工作区审计

审查日期：2026-11-30。范围：当前 `D:\project_2` 工作树源代码、测试/评测资产、配置、Docker Compose 和现有工程报告。**没有运行测试，没有连接数据库、Chroma、Langfuse、WSL/Docker，也没有改变任何现存文件。** 结果基于源码和报告交叉检查，不等同于当前线上/容器验收。

## 工作树与证据口径

- 当前 HEAD 是 `6b1168c`，origin 指向 `KaelLee335/enterprise-support-agent-v2`。工作树已有大量修改/未跟踪项，包括 V2.5 SQLAlchemy/PostgreSQL/pgvector 代码、前端页面、审批可靠性、报告、数据文件和 SQLite 备份。本轮只新增 `docs/benchmark/`，没有覆盖这些修改。
- 这意味着公开 `main`、HEAD 和工作区不能混为一谈。特别是 V2.5 PG/pgvector、审批恢复增强和新版工作台尚未随当前 HEAD 发布，也没有当前 Actions/WSL 证据。
- 本地文档记录过不同时间的全量测试结果：Phase 3.8 有 198 passed，公开 RAG 页面后有 202 passed，更新前端审批工作台的 2026-11-30 报告记录 206 passed。它们是不同代码快照；本审计没有重新运行，采用最新报告记录作为“报告曾通过”，不声称本次验证通过。Docker 构建在该前端报告中未能完成。

## 当前架构（代码证据）

```mermaid
flowchart LR
  V[Vue 3 + Vite] -->|Bearer demo token| API[FastAPI]
  API --> AUTH[固定 Demo subject + 数据库 membership role]
  API --> FLOW[LangGraph StateGraph]
  FLOW --> ROUTE[规则路由与节点]
  ROUTE --> DB[SQLite 默认业务库]
  ROUTE --> SHOP[MockShop HTTP Adapter]
  ROUTE --> SHIP[Mock Logistics HTTP]
  ROUTE --> RET[LangChain Retriever]
  RET --> CH[Chroma 默认]
  RET --> PG[可选 PGVector 检索路径]
  FLOW --> CK[SQLiteSaver checkpoint]
  API --> PGDATA[可选 V2.5 PostgreSQL 业务 Repository]
  API -.脱敏 Trace.-> LF[可选 Langfuse]
```

根目录 `compose.yaml` 当前启动 `support-agent`、`mock-shop`、`mock-logistics`；应用 Dockerfile 基于 Python 3.12。SQLite 是业务存储默认，Chroma 是 RAG 默认；新增 PostgreSQL/pgvector 配置可显式切换。LangGraph checkpoint 仍使用 SQLiteSaver。Vue dev server 独立运行，Vite `/api` 代理到 FastAPI。

## 数据对象与实现状态

| 子域 | 代码中的对象/入口 | 现状判断 |
|---|---|---|
| 身份/租户 | `DemoIdentity`、Tenant、User、TenantMembership、ServiceCustomerGrant | 固定演示 token → 固定 user/tenant；role/customer binding 从 DB membership 取，不信任客户端 tenant/role。是 demo selector，不是登录/真实认证/企业 IdP。 |
| 客户/订单 | Customer、Store、Order、OrderItem、OrderCustomerOwnership；SQLite 与 PG `OrderRepository` | SQLite 业务库默认；PG Repository 查询包含 tenant、customer ownership、service grant、approver task scope。管理员没有隐式所有订单访问。V2.5 PG 路径只在显式开关下。 |
| 客服工单 | `SupportTicket`、`TicketMessage` ORM 模型 | 表结构已进入本地 V2.5 ORM；本次可见 API 清单中无 Ticket CRUD/消息/状态流接口，chat 也未以 Ticket ID 为核心。应列为“数据结构有雏形、业务链路未接入”。 |
| 售后与平台 | AftersaleRequest、MockShop adapter/tools、WebhookEvent、PlatformOrderState | MockShop API 支持查询、物流、资格检查、显式确认后创建演示售后；tenant/store/customer scope；幂等键和 webhook 签名/事件去重。没有接商业平台、真实退款或真实客户数据。 |
| 审批 | ApprovalTask/Event/ResumeAttempt、ActionRecord | API 有待办、history/detail/decision/assignment。审批人、租户、task/thread/order 约束；拒绝自批；数据库决定与 Graph Resume 分开但有 resume_status、attempt、失败重试/恢复对账设计（本地报告记载）。PG 模型/代码存在。ActionRecord 有模型，不代表所有业务动作均已接入通用执行账本。 |
| Agent 运行 | AgentRun + SupportState + `thread_id`/`run_id`/`trace_id` | Thread checkpoint 用 SQLiteSaver；对话接口能读取 Thread，run 持久记录只保存有限状态/意图/错误/时间字段。不是成熟多渠道 Conversation/消息审计系统。 |
| 知识/RAG | KnowledgeDocument/Chunk ORM、Chroma、PgVectorPolicyStore | Chroma 保持默认/历史向量数据；pgvector 路径对文档版本/模型/维数/tenant filter 有实现和测试，但其部署与当前默认业务栈不同。有效引用编号检查不等于语义证据蕴含。 |
| 可观测性 | JSON logs、node events、Langfuse callback/status/feedback | 本地 run 与 trace_id 可见；Langfuse 有合成 Trace 验收历史。节点事件多数随响应返回，非完整持久业务审计事件；工作台无 Langfuse Trace 查询 API。 |

## 路由和业务边界

`src/support_agent/agent/nodes.py` 通过规则/正则路由订单、物流、政策、售后资格、退款审批、隐私/写操作拒绝与澄清。LangGraph 连接这些节点并以 interrupt 暂停待审批操作。政策回答通过检索证据、answer constraints 和显式证据冲突保护；政策 RAG 和订单读取是确定工具。模型负责政策答案措辞，不直接持有数据库写权限。当前流程是单个业务工作流图，并非开放式 multi-agent planner。

退款请求在演示中只生成审批任务并让 Graph 等待，审批通过是 `approved_demo`，不代表向支付平台退款。真实的 MockShop after-sale API 是独立的演示外部服务，和退款审批不能混称。外部电商/物流均为 Mock 服务，没有商业 API 凭证或客户连接。

## 主要差距与风险

1. **身份级别**：公开 Demo tokens 可预测且默认可读，不能作为外部可访问服务的认证控制。未来对外必须替换 IdP/会话与密钥策略。
2. **业务模型落地**：PG 模型里已有 Ticket/Message/ActionRecord，但 API/服务/前端链路尚未完整以 Ticket 为主轴；目前普通对话 Thread 与业务案件未建立统一查询工作台。
3. **存储双轨**：SQLite/Chroma 默认演示仍在用；PG 业务 Repository/pgvector 为可选路径。不能说“全项目已迁 PostgreSQL”。数据导入与一致性策略另需规划。
4. **HITL**：当前本地实现比早期单状态中断更完整（持久决定、attempt、resume status/retry/reconcile），但决策 SQL 事务与 LangGraph checkpoint 不是分布式原子事务；恢复 attempts 需保持可查询/可重试。checkpoint SQLite 与 PG 业务记录同时运行。
5. **RAG groundedness**：citation/source ID 验证、检索 Recall 和规则型边界测试都有价值，但不能证明每个自然语言主张被证据蕴含。无关非空证据和政策冲突仍是独立评测风险；未有通用校准阈值证明安全拒答。
6. **工作台完整性**：当前有 Dashboard、Chat、Orders、Approvals、Knowledge、Evaluation、Observability 页面；没有成熟产品的渠道 Inbox、常驻客户时间线、Ticket 队列/SLA/组分配和完整事件审计。
7. **运行/发布证据**：当前源码与多项历史报告未提交；Docker build 当前报告有失败证据；无当前工作区 Actions 或 WSL 部署验收。运行中的旧容器不可被当作这棵工作树已部署。

## 测试与评测资产

已有 API/Agent/DB/MockShop/Webhook/pgvector/Embedding/RAG/HITL/Frontend 构建等测试。评测资产包括 45-case RAG 开发集、OOS 回归集、路由样本、外部公开 RAG 中文样本。每个集合都必须独立展示，不能把 OOS/公开样本和训练/调优案例合并宣称盲测。公开 Ebay 本地检索试点 10 题只评检索，8 条有标签案例、2 条无答案；一次已观察结果 Hit@5 100%、Macro Recall@5 93.75%，不包含生成/拒答准确率且不是盲测。测试结果为既有报告，不是本审计重跑。

## 审计证据

- API/主流程：`src/support_agent/main.py`、`auth.py`、`schemas.py`、`config.py`
- SQLite 与 PG：`db.py`、`postgres_db.py`、`persistence/models.py`、`persistence/repositories.py`
- Agent：`agent/state.py`、`agent/nodes.py`、`agent/graph.py`
- 集成：`integrations/permissions.py`、`integrations/tools.py`、`integrations/webhooks.py`、`mock_shop_api.py`、`mock_logistics.py`
- RAG：`rag/retrieval.py`、`rag/answer.py`、`rag/answer_constraints.py`、`rag/evidence_conflicts.py`、`rag/pgvector_store.py`
- 前端：`frontend/src/router.js`、`App.vue`、`ChatWorkspace.vue` 与 `pages/*.vue`
- 部署/质量：`compose.yaml`、`Dockerfile`、`.github/workflows/tests.yml`、`docs/phase1_postgres_foundation.md`、`docs/phase2_pgvector_rag_plan.md`、`docs/frontend_redesign_report.md`

