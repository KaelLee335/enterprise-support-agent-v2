# V2 推荐目标架构

本方案保持 Python/FastAPI/LangChain/LangGraph/PostgreSQL/pgvector/Vue/Langfuse/Docker；普通业务 CRUD 与事务仍在服务层，LangGraph 只编排 Agent 工作流。以下为建议目标，不表示当前已实现。

```mermaid
flowchart TB
  subgraph UX[展示层]
    C[客户入口]
    W[客服工作台]
    A[审批工作台]
  end
  subgraph Edge[接入层]
    API[FastAPI routes / schemas]
    IDP[身份验证与 tenant context]
  end
  subgraph Business[确定性业务层]
    TS[Ticket/Conversation service]
    OS[Order/After-sale service]
    AS[Approval service]
    RULES[Policy eligibility / authorization]
    REPO[SQLAlchemy repositories]
  end
  subgraph Runtime[Agent Runtime]
    G[LangGraph runtime]
    S[Typed State: thread, ticket, actor, intent, evidence, action]
    N[Nodes / conditional edges]
    T[Identity-bound tools]
    CP[Checkpoint]
  end
  subgraph Knowledge[Knowledge]
    ING[Versioned ingestion]
    RET[Filtered Retriever]
    PGV[pgvector / dense; optional evaluated hybrid]
    CIT[Evidence source & claim checks]
  end
  subgraph Data[PostgreSQL]
    DOMAIN[(Tenant / User / Customer / Order)]
    TICKET[(Ticket / Message / status events)]
    TASK[(Approval / Action / idempotency)]
    AUDIT[(Audit events / Outbox)]
  end
  subgraph Ops[质量与观测]
    LF[Langfuse, redacted traces]
    EVAL[Versioned eval datasets / runs / bad cases]
    CI[pytest / Postgres integration / Vue build]
  end
  C --> API
  W --> API
  A --> API
  API --> IDP --> TS
  API --> G
  TS --> RULES --> REPO --> DOMAIN
  TS --> TICKET
  OS --> RULES --> REPO --> DOMAIN
  AS --> RULES --> TASK
  G --> S --> N --> T
  T --> TS
  T --> OS
  N --> RET --> PGV
  RET --> CIT --> N
  ING --> PGV
  REPO --> TICKET
  REPO --> TASK
  REPO --> AUDIT
  G --> CP
  G -.masked traces.-> LF
  CI --> EVAL
  LF --> EVAL
```

## 分层责任

1. **接入层**：OIDC/session 或受信 demo identity；构造不可由 request body 覆盖的 `ActorContext(user_id, tenant_id, role, customer_id)`；校验 DTO 和 request-id。认证决定“是谁”，授权决定“能操作哪个资源”。
2. **业务层**：Ticket/Message、订单、售后资格、审批和通知服务。写事务、行锁、幂等键、状态机/版本检查留在此处；API、Agent tool、后台任务复用同一服务。
3. **Agent Runtime**：Typed state 只放运行所需的受限上下文；节点在服务入口再次授权。Graph 管路由、澄清、查询、证据编排、interrupt/resume，不直接 SQL 写库，也不代替业务事务。
4. **知识层**：文档来源/版本/hash → approved ingestion → 既定 chunker/embedding model → pgvector。每次查询先 tenant/platform/document-type filter；必要时再经对照评估加入 sparse/RRF/reranker。Store 返回 source/chunk/metadata/rank，不返回未经验证的事实结论。
5. **控制层**：确定政策资格、可访问资源、审批对象、操作者、状态、金额、重复 action；所有副作用由业务服务验证。LLM 不拥有 DB 凭据、退款权限或“当前身份”的写入权。
6. **可观测层**：Run/Thread/Action/Approval Task IDs 有表内外键或唯一关系；结构化日志保留 request/trace ID，默认掩码客户输入；Langfuse 只收必要脱敏信息；独立 eval runs/Bad Cases 和业务事件审计。
7. **展示层**：客户查询、客服处理队列、审批待办/详情分角色呈现。审批人页面只列分配任务；按钮权限之外，API 与查询同样强制授权。状态文案来自服务端状态，不由前端推断。

## 建议数据主线

```text
Customer + Order
       │
       ├── SupportTicket ── TicketMessage / TicketEvent
       │           │
       │           ├── AgentRun (thread_id, trace_id)
       │           └── ApprovalTask ── ApprovalAttempt
       │                    │
       └──────────────── ActionRecord / Outbox ── external adapter
```

`thread_id` 是 Agent runtime checkpoint 的定位符，不替代 Ticket ID；`run_id` 每次 Agent 请求唯一；`action_id`/idempotency key 表示具体业务副作用；`approval_task_id` 表示一个待办；`trace_id` 观测关联。一个 Thread 可关联多个 Run，同一业务 Ticket 可有多条对话消息/多次 Agent Run。

## 审批与副作用恢复状态

```mermaid
stateDiagram-v2
  [*] --> pending
  pending --> decision_recorded: assigned approver decides
  decision_recorded --> resume_running: authorized claim / idempotent attempt
  resume_running --> completed: checkpoint result reconciled
  resume_running --> resume_failed: error / timeout
  resume_failed --> resume_running: same decision retry
  decision_recorded --> rejected: rejection final
  completed --> [*]
```

审批状态不等于退款状态；任何未来真实外部副作用都要经过独立 Action 状态机（requested → approved → executing → succeeded/failed/reconciling），使用同一幂等键重试。业务 DB 与 Graph checkpoint 尚不能原子提交；通过事务 outbox/持久 attempt、幂等恢复和定期对账使流程可恢复，不假装分布式事务。

## RAG 证据处理

```text
authorized document + immutable version
 → approved chunk + model/dimension metadata
 → tenant/platform filtering in SQL
 → retrieve/rank
 → evidence DTO with source/chunk/version
 → supported-claim review + conflict/abstention
 → answer with citation
```

编号存在性、来源属于本轮召回、事实主张被该证据支持、政策之间一致，是四个不同的检查。评测要分别报告检索指标、答案事实/业务规则人工标注、拒答行为，不将距离值当成概率。

