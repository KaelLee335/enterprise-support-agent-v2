# Enterprise Support Agent V2.5 — 架构草案

版本：Phase 0 初稿（2026-11-29）

本文件区分现状与目标；PostgreSQL 关系模型正在增量接入；pgvector Retriever、完整工单生命周期和多轮 Agent 尚未完成。

> 实施状态截至 2026-11-29：Phase 1 已为 PostgreSQL + SQLAlchemy + Alembic 建立首版数据层，并把 `/orders` 读接口做成显式可选 PG 后端；其他业务路径尚未迁移。详见 [`Phase 1 首轮实施记录`](phase1_postgres_foundation.md)。

## 1. 当前 V2.1 架构

```mermaid
flowchart TB
  B[Browser / Vue 3 + Vite] -->|HTTP + Bearer Demo Token| API[FastAPI]
  API --> ID[Demo token → fixed subject]
  ID --> MEM[(SQLite tenant_users / grants)]
  API --> G[LangGraph SupportState]
  G --> ROUTER[规则/正则单意图路由]
  ROUTER --> DB[(SQLite orders / approvals / events)]
  ROUTER --> SHOP[MockShop Adapter → MockShop HTTP]
  ROUTER --> SHIP[Typed logistics client → Mock Logistics HTTP]
  ROUTER --> RET[LangChain query expansion + Retriever]
  RET --> CH[(Chroma, 12 policy chunks)]
  RET --> EMB[SiliconFlow Embedding]
  RET --> CHAT[SiliconFlow / Qwen Chat]
  G --> CP[(SQLite LangGraph checkpoint)]
  API --> OBS[JSON logs + local node events]
  API -.optional callback.-> LF[Langfuse Cloud]
  UI -->|independent local dev server| VITE[Vite dev server]
  VITE --> API
```

现状特征：业务库和 Graph checkpoint 是 SQLite；政策向量是 Chroma；页面服务单独由 Vite 提供；项目 Docker Compose 运行 Agent、MockShop、Mock Logistics。API key 留在后端 `.env`。固定演示身份不是企业认证。

## 2. V2.5 目标运行架构

```mermaid
flowchart LR
  UI[Vue Customer/Service/Approver Workbench] --> API[FastAPI]
  API --> AUTH[Authentication + Tenant Context]
  AUTH --> SERVICE[Ticket / Order / Approval Services]
  SERVICE --> REPO[SQLAlchemy Repositories]
  REPO --> PG[(PostgreSQL 16)]
  PG --- DOMAIN[Tenants / Users / Customers / Orders / Tickets / Actions]
  PG --- VECTOR[pgvector policy_chunks]
  API --> GRAPH[LangGraph Runtime]
  GRAPH --> INTENT[Intent + Entity extraction]
  INTENT --> ROUTE[Conditional routing]
  ROUTE --> TOOLS[SQL Tools / RAG Retriever / Mock Platform Adapter]
  TOOLS --> RULES[Deterministic business rules]
  RULES --> HITL[Assigned Human Approval]
  HITL --> CHECKPOINT[Persistent Graph Checkpoint]
  CHECKPOINT --> RESUME[Authorized resume + idempotent Action]
  RESUME --> SERVICE
  API -.masked trace.-> LF[Langfuse]
  GRAPH -.evaluation events.-> EVAL[Separate Evaluation Pipeline]
```

职责边界：

- **FastAPI**：HTTP、认证上下文注入、请求/响应校验，不把请求体身份当可信身份。
- **SQLAlchemy + PostgreSQL**：结构化客户/订单/工单/审批/动作记录；租户约束由外键、唯一键和带 tenant 的 Repository 查询共同保障。
- **pgvector**：政策 Chunk embedding 的相似检索；不保存聊天历史向量，不代替订单 SQL。
- **LangChain**：模型、Embeddings、Retriever、工具协议等集成。
- **LangGraph**：有状态工作流、条件路由、工具步骤、Interrupt、Checkpoint 和 Resume。
- **规则服务**：对业务资格、权限和政策硬约束作确定性判断；LLM 不直接批准或写业务结果。
- **Langfuse**：受脱敏规则保护的执行 Trace；不要上传不必要的 PII 或原始客户数据。
- **Evaluation**：独立数据/运行/Bad Case 流程；避免将实验样本混进线上业务表。

## 3. PostgreSQL 初步 ERD

以下为 Phase 0 的概念模型，字段需在 Phase 1 结合现有 Repository/API 校准。所有业务实体带 `tenant_id` 或通过带 tenant 的复合外键继承隔离边界。

```mermaid
erDiagram
  TENANTS ||--o{ TENANT_MEMBERSHIPS : has
  USERS ||--o{ TENANT_MEMBERSHIPS : joins
  TENANTS ||--o{ CUSTOMERS : owns
  CUSTOMERS ||--o{ ORDERS : places
  TENANTS ||--o{ STORES : operates
  STORES ||--o{ ORDERS : receives
  ORDERS ||--|{ ORDER_ITEMS : contains
  TENANTS ||--o{ SERVICE_CUSTOMER_GRANTS : authorizes
  USERS ||--o{ SERVICE_CUSTOMER_GRANTS : serves
  CUSTOMERS ||--o{ SERVICE_CUSTOMER_GRANTS : grants
  CUSTOMERS ||--o{ SUPPORT_TICKETS : opens
  ORDERS o|--o{ SUPPORT_TICKETS : relates
  SUPPORT_TICKETS ||--o{ TICKET_MESSAGES : contains
  SUPPORT_TICKETS ||--o{ APPROVAL_TASKS : may_require
  USERS ||--o{ APPROVAL_TASKS : requests
  USERS ||--o{ APPROVAL_TASKS : assigned_to
  APPROVAL_TASKS ||--o{ ACTION_RECORDS : authorizes
  SUPPORT_TICKETS ||--o{ ACTION_RECORDS : records
  TENANTS ||--o{ KNOWLEDGE_DOCUMENTS : scopes
  KNOWLEDGE_DOCUMENTS ||--|{ KNOWLEDGE_CHUNKS : splits
  TENANTS ||--o{ AUDIT_LOGS : scopes
  USERS ||--o{ AUDIT_LOGS : acts

  TENANTS {
    uuid tenant_id PK
    text name
    timestamptz created_at
  }
  USERS {
    uuid user_id PK
    text external_subject UK
    text display_name
    boolean is_active
  }
  TENANT_MEMBERSHIPS {
    uuid tenant_id PK,FK
    uuid user_id PK,FK
    text role
    uuid customer_id FK
    boolean is_active
  }
  CUSTOMERS {
    uuid tenant_id PK,FK
    uuid customer_id PK
    text external_customer_id
    text display_name
  }
  STORES {
    uuid tenant_id PK,FK
    uuid store_id PK
    text platform
    text external_store_id
  }
  ORDERS {
    uuid tenant_id PK,FK
    uuid order_id PK
    uuid store_id FK
    uuid customer_id FK
    text external_order_id
    text status
    timestamptz ordered_at
  }
  ORDER_ITEMS {
    uuid tenant_id PK,FK
    uuid order_id PK,FK
    integer item_no PK
    text product_type
    text product_name
    integer quantity
    bigint amount_cents
  }
  SERVICE_CUSTOMER_GRANTS {
    uuid tenant_id PK,FK
    uuid service_user_id PK,FK
    uuid customer_id PK,FK
    uuid granted_by FK
    timestamptz created_at
  }
  SUPPORT_TICKETS {
    uuid tenant_id PK,FK
    uuid ticket_id PK
    uuid customer_id FK
    uuid order_id FK
    text status
    text priority
    text resolution_code
    timestamptz created_at
    timestamptz closed_at
  }
  TICKET_MESSAGES {
    uuid tenant_id PK,FK
    uuid ticket_id PK,FK
    bigint message_id PK
    text actor_type
    uuid actor_user_id FK
    text content
    timestamptz created_at
  }
  APPROVAL_TASKS {
    uuid tenant_id PK,FK
    uuid task_id PK
    uuid ticket_id FK
    uuid requester_id FK
    uuid actor_id FK
    uuid approver_id FK
    text status
    text decision
    timestamptz decided_at
  }
  ACTION_RECORDS {
    uuid tenant_id PK,FK
    uuid action_id PK
    uuid task_id FK
    uuid ticket_id FK
    text action_type
    text idempotency_key
    text payload_hash
    text status
    text thread_id
    text run_id
    timestamptz created_at
  }
  KNOWLEDGE_DOCUMENTS {
    uuid document_id PK
    uuid tenant_id FK
    text source_id
    text version
    text status
  }
  KNOWLEDGE_CHUNKS {
    uuid chunk_id PK
    uuid document_id FK
    integer chunk_index
    text content
    jsonb metadata
    vector embedding
    text embedding_model
    text content_hash
  }
  AUDIT_LOGS {
    uuid audit_id PK
    uuid tenant_id FK
    uuid actor_id FK
    text action
    text resource_type
    text resource_id
    text trace_id
    timestamptz created_at
  }
```

### ERD 设计说明

- 实际认证用户与租户 membership 分离：用户可加入多个 tenant；角色属于 membership，而不是全局 user 字段。
- 建议所有跨实体关联使用 `(tenant_id, id)` 复合唯一键/外键，避免只凭 `order_id`/`ticket_id` 跨租户连接。
- `orders` 与 `order_items` 分离，以支持一个订单多商品和按商品售后规则判断。
- `support_tickets`/`ticket_messages` 支持多轮客服上下文；消息内容保存、访问、留存和脱敏策略须在 Phase 1/3 单独定义。
- `approval_tasks` 是人工作业状态；`action_records` 是可幂等的业务动作和恢复/outbox 状态。决定审批不应自动等同于退款完成。
- `knowledge_documents`/`knowledge_chunks` 存放政策版本、来源、chunk hash 和 embedding。当前 BGE 模型预期 1024 维；迁移时需实际校验向量维度、模型名和版本，不允许混用不同 embedding 空间。
- HNSW/IVFFlat 索引不是默认前置，先用查询实测和 EXPLAIN 决定索引类型及参数。
- `evaluation_cases`、`evaluation_runs`、`bad_cases` 暂放独立 evaluation schema/库或版本化文件，Phase 5/6 再决定是否结构化入 PostgreSQL。
- LangGraph checkpointer 的内部表由所用 checkpoint package 管理，不与业务表混合手工维护。

## 4. 部署环境分层

| 环境/文件 | 作用 | 状态 |
|---|---|---|
| 项目根 `compose.yaml` | 当前 V2.1：Agent + MockShop + Mock Logistics，应用持久数据挂载本机目录 | 在用；没有 PostgreSQL |
| `D:\AI-Tools\esa25-env\docker-compose.yml` | V2.5 独立 PostgreSQL/pgvector 开发环境；Langfuse 自托管为可选 profile | PostgreSQL healthy；本轮只读验证；自托管 Langfuse 未运行 |
| Langfuse Cloud | 项目现有可选遥测目标 | 仓库 handoff 记录有合成 Trace 实测；本轮不发送数据 |

不要从 Windows 项目 checkout 启动新的项目 Compose；现有 Agent 已占用主机 8000 端口。Phase 1 应先验证 V2.5 PostgreSQL，不必重启旧容器。

## 5. 数据迁移方向

```text
旧 SQLite / Chroma（保留并只读备份）
           │
           ├── SQLite → 经审核的迁移脚本 / 行数与约束校验 → PostgreSQL 业务表
           │
           └── policy Markdown → 按锁定模型重新 embedding → pgvector chunks
                                      │
                         Top-K 对照 / API 回归 / 用户验收
                                      │
                             可配置切回旧读取路径
```

在用户另行确认真实数据导入前，仅使用新 PostgreSQL 空库和明确的 synthetic fixtures。具体 ERD 字段、数据保留、外部平台 ID、消息 PII、embedding 版本和迁移策略均为待 Phase 1/5 评审项。

## 6. 关键决策待 Phase 0 验收后确认

1. 首阶段 PostgreSQL 只建空 schema + synthetic fixtures，真实 SQLite 导入独立设门。
2. Checkpoint 是否 Phase 1 暂留 SQLite、Phase 4 再评估 PostgreSQL saver。
3. 外部身份系统暂留接口边界，不在 Demo 阶段接真实 IdP。
4. 评估数据是否保持 repo files + separate evaluation schema，而非混入业务表。
5. `vector(1024)` 作为当前 embedding 的初始维度方案，需在首批实际 embedding 入库时验证。
