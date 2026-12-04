# 产品前端与审批工作台审计

审计日期：2026-11-30  
范围：当前仓库源码、Vue 页面、FastAPI 路由、LangGraph/LangChain、SQLite/PostgreSQL 代码、测试与 Compose 配置。本文描述代码可核验能力，不代表当前容器部署版本。

## 当前架构

```mermaid
flowchart LR
  U[Vue 3 + Vite 工作台] -->|Bearer Demo 身份| F[FastAPI]
  F --> A[身份认证与服务端授权]
  F --> G[LangGraph SupportState]
  G --> N[确定性路由 / 节点]
  N --> DB[(SQLite 默认业务库)]
  N --> R[LangChain Retriever]
  R --> C[(Chroma 默认政策库)]
  N --> T[LangChain StructuredTools]
  T --> M[MockShop / Mock Logistics HTTP 服务]
  G --> CP[(SQLite LangGraph Checkpoint)]
  F --> LF[可选 Langfuse Callback + Graph spans]
  F --> PG[(可选 PostgreSQL / pgvector 数据路径)]
```

前端为 Vue 3、Vue Router、Vite；不是 TypeScript 项目。FastAPI `main.py` 提供工作台 API。身份由固定 Demo Bearer token 映射，角色和客户绑定从租户成员表取出；这是本地演示身份，不是生产认证。

业务库默认 SQLite。仓库含 SQLAlchemy/Alembic、PostgreSQL 租户订单和审批 Repository，以及可选 pgvector 检索实现；但 README 与配置表明默认演示路径仍是 SQLite + Chroma，LangGraph checkpoint 是独立 SQLiteSaver。不能把“有 PostgreSQL 代码”表述成所有业务默认已经迁到 PostgreSQL。

## 页面与 API 对照

| 页面 | 当前真实数据 / API | 已实现 | 缺失或边界 |
|---|---|---|---|
| 工作台 `/dashboard` | `GET /dashboard`，当前调用用户运行统计、当前审批人待办数和最近运行 | 真实 SQL 结果、用户/租户范围 | 无平均耗时、Token、RAG 汇总、最近审批列表；没有这些持久字段，不应补造图表 |
| 智能客服 `/chat` | `POST /chat`；审批决定 `POST /approvals/{thread_id}/decision`；电商资格/申请 API | 对话、订单/物流结果、证据、引用、Graph 节点事件、Thread/Run/Trace ID；完成响应后展示节点时间线 | 非流式；历史仅在前端内存按角色保留，刷新即丢；没有可恢复会话列表；节点事件不是持久审计事件 |
| 订单 `/orders` | `GET /orders?q=&status=&limit=` | 后端 SQL 做 tenant、customer ownership、service grant、approver scope 过滤 | 只含 SQLite 演示订单列表；MockShop 订单仍从聊天/售后 API 按单号读取；分页及复杂筛选未实现 |
| 审批 `/approvals` | `GET /approvals`、`GET /approvals/history`、`GET /approvals/{thread_id}`、`POST /approvals/{thread_id}/decision` | 分配给当前审批人的待办/历史；详情从 checkpoint 取请求、订单、证据；决策前后端重新校验租户、身份、任务分配和 checkpoint | 无状态/时间/风险/文本筛选；无审批意见输入或持久字段；审批 history 只返回 task 当前状态，不读取 `approval_task_events` 时间线；没有失败/恢复过程查询 API；前端在 API 返回成功后 reload，但没有明确的恢复失败状态模型 |
| RAG 知识库 `/knowledge` | `GET /knowledge/policies`、`POST /knowledge/search` | 只读政策文本、真实 Retriever 查询结果和距离 | Chunk ID 与 metadata 未经 API 返回；相似度距离不是事实支持强度；不能上传/重建索引 |
| 评估 `/evaluation` | `GET /evaluation/catalog`、`GET /evaluation/artifacts/{path}`、`GET /evaluation/public-rag` | 读取静态 JSON/Markdown 资产；公开 RAG 已审核观察集真实报告和逐题召回 | 不提供在线执行、版本历史、持久化评估 run、Bad Case 过滤；报告检索指标不代表生成准确度 |
| 可观测性 `/observability` | `GET /agent-runs`、`GET /langfuse/status` | 当前用户运行记录、Langfuse 配置状态；反馈 enum 可通过 `POST /feedback` 发送 | 没有 Langfuse Trace 查询 API/列表/详情；前端显示的 Trace ID 来自本地运行表，不是 Trace payload；Token 使用量未持久化 |

统一导航有七项，风格和状态样式主要由 `style.css` / `workbench.css` 提供。主要页面已有加载、空数据、错误状态，但用户反馈输入、审批意见、复制关联 ID、键盘/移动端专项体验不完整。

## Agent / RAG / HITL 实际链路

1. `POST /chat` 认证 Demo 身份，创建独立 `thread_id`、`run_id` 和 `trace_id`，写入 `agent_runs` 初始记录。
2. FastAPI 把服务端身份与问题放入 `SupportState`，调用 `support_graph.invoke()`；Graph 中确定性 `route_request` 选择订单、物流、政策、售后资格、澄清、拒答或退款审批节点。
3. MockShop 节点使用请求身份绑定的 LangChain `StructuredTool`。政策路径使用 LangChain Retriever、Chroma 默认 collection（另有 PG 可选 experiment 路径），把 `source_id/title/content/distance` 放进 state；引用编号检查只核对输出引用 ID 是否存在于本轮证据集合，不等于语义蕴含验证。
4. `traced_node` 捕获节点开始/结束/暂停/失败、耗时与证据 ID，作为本次 `/chat` 响应的 `events` 返回；事件并没有逐条持久化到业务库。
5. Langfuse 可选接收请求父 Span、Graph node spans 和 LangChain model observation。导出有脱敏；状态接口仅报告配置可用性。已存在合成问题生成真实 Trace 的验收记录，但工作台不能查询 Langfuse trace。
6. 退款请求先在 Graph `wait_for_refund_approval` 执行 `interrupt`。Graph checkpoint 写入 SQLiteSaver；FastAPI 再创建独立 `approval_tasks` 行，关联 `thread_id`、tenant、order、requester、actor、approver。Task `task_id` 是审批动作标识，但当前 Chat/Approval API 没有清晰返回/展示 Action ID。
7. 决策 API 先验证当前用户是分配的审批人、未自批、task pending、checkpoint 与任务/租户/订单一致；事务将 task 更新为 `approved_demo`/`rejected` 并写 `approval_task_events`，随后 `graph.invoke(Command(resume=...))` 恢复 Graph。批准仅代表演示批准，不会真实退款。

### 审批数据一致性与风险

- Task 决策写库与 Graph resume 是两个顺序操作，不在同一事务中。若决策提交后 resume 失败，任务已不再 pending；当前 API 会报错，但没有持久化的 `resume_failed`/重试状态、恢复 worker 或 reconciliation API。已有 `approval_task_events` 记录分配与决定，不记录 resume 开始/完成/失败。
- 持久化状态仅 `pending / approved_demo / rejected / cancelled`，没有单独 `decision_recorded / resumed / completed / failed` 阶段。`approved_demo` 不是业务退款完成。
- `thread_id` 把 task 与 checkpoint 关联；`run_id` 属于最初 `/chat` run；审批恢复不会新建单独的 agent_run，Trace ID 在 HTTP 请求与 Graph 原 trace 之间存在关联能力，但前端未形成统一关系视图。
- 审批意见没有 `comment/note` 列和请求字段；拒绝原因也无法持久记录。审批详情只展示当前 checkpoint 快照，不是完整审计事件列表。
- 前端点击后会等决策 API 成功才刷新，不会因本地按钮操作直接“成功”；但失败只能显示通用错误，不能区分“决策写入失败”与“已记决策、Graph 恢复失败”。

## 认证、数据库、迁移与部署核查

- `require_demo_identity` 将允许的 Bearer Demo token 映射到身份，再从 `tenant_users` 读取角色/customer binding；不信任客户端传入的 role/tenant/user。当前是公开固定 demo selector，不能当作真实身份认证。
- SQLite schema 有 `tenants`、`customers`、`tenant_users`、`service_customer_grants`、订单归属、`approval_tasks`、`approval_task_events`、`agent_runs`、售后和 webhook 表。Approval Task 有 requester/actor/approver/tenant/order/thread/status/decision/time；没有审批意见或风险级别字段。
- SQLite Repository 和 Postgres Repository 都有租户/所有权与审批任务授权实现；本地当前默认业务库仍为 SQLite。PG schema 有 Alembic migrations；Checkpoint 独立 SQLite，没有证据表明其已迁入 PostgreSQL。
- Compose 定义 `support-agent`、`mock-shop`、`mock-logistics` 三容器，数据 bind mount 可配置。当前审计未运行 Compose、未触碰部署。

## 测试资产与当前证据

测试目录覆盖 API、SQLite Repository、Agent、MockShop、Webhook、Langfuse、RAG、Embedding、公开语料评测和预检器。项目交接记录的最近全量 pytest 为 **202 passed**，公开 RAG 指标为观察集检索指标，不是生成准确率。此前与当前审批身份 UI 相关的改动已通过一次 Vite production build；本次审计阶段将再次运行前端 build 和后端全量 pytest，作为不改业务逻辑的基线，不运行 Compose 或外部模型调用。

## 主要 UX 问题

1. 导航能找到七个模块，但入口之间缺少明确的“从请求到审批再到观测”工作流引导。
2. Chat 把答复、订单、证据、事件 timeline 都放在消息卡片的折叠区，操作信息密度高但分组不够清楚；当前没有持久对话历史和流式阶段状态。
3. 审批页以卡片展示待办，再以内嵌展开上下文，缺少成熟审批工作台的列表/详情分栏、筛选、任务风险/业务类型、固定操作栏和审计时间线。
4. 详情只显示请求人、订单状态/商品和部分证据；不展示规则判断、审批意见、事件链、恢复状态及明确的 Thread/Action/Run 关联。
5. Pending/approved_demo/rejected 等标签未形成完整的统一业务状态词典；UI 文案容易把“演示批准”误解为“退款执行成功”。
6. Dashboard 仅有当前数据支持的 4 个计数和最近运行，比较克制但没有把审批与 Agent 生命周期串起来。
7. 知识页暴露原始距离数值但缺少“排序信号而非支持度”的邻近说明；chunk metadata 未提供。
8. 可观测性名称像 Trace 浏览器，但真实功能是本地运行记录和 Langfuse 配置状态，Trace 详情尚不存在。
9. 评估页能够说明集合不是盲测，但报告/数据内容较密，缺少“检索/生成/业务”层级的快速阅读路线。
10. 错误处理大多是通用 banner；缺少错误类型、是否可安全重试、刷新后状态复核等审批专用提示。

## 推荐改造方向

- 保留现有 FastAPI、Vue Router、LangGraph、Repository、权限逻辑及当前状态，不推翻技术栈。
- 先统一 Design Tokens、表格/状态/加载/空/错误组件与侧边导航；保持当前七个路由，逐步加深信息架构。
- 将 Chat 变为“业务工作台”：请求摘要、真实执行事件、数据/证据、最终答复分区；只呈现可验证事件，不展示隐藏推理。
- 将审批工作台改成待办列表 + 详情面板。实现搜索/状态筛选时要有明确后端分页策略；界面必须反映当前 `pending/approved_demo/rejected/cancelled` 事实状态。
- 核心审批增强先补 API/数据模型提案：审批 comment 持久化、查询 `approval_task_events`、Thread/Task/Run 关联，以及 resume 失败后显式可恢复状态；先补测试和兼容性/迁移方案，再扩展 UI。不能将状态文案美化当成可靠性修复。
- Langfuse Trace List/Detail 需要安全的后端代理/API 与项目配置、访问控制和脱敏审查；在实现前页面保持“状态 + 本地运行”，不假装可浏览 Trace。
- Dashboard 与评估页面只使用真实现有指标。未采集的平均延迟/Token/在线评估标记为未接入。

## 证据文件

- `README.md`、`ARCHITECTURE.md`、`docs/enterprise_workbench_guide.md`
- 前端：`frontend/src/App.vue`、`ChatWorkspace.vue`、`pages/*.vue`、`api.js`
- 后端：`src/support_agent/main.py`、`schemas.py`、`auth.py`、`db.py`、`postgres_db.py`
- Agent：`src/support_agent/agent/{state,nodes,graph}.py`、`integrations/tools.py`
- RAG/Tracing：`src/support_agent/rag/`、`observability.py`、`langfuse_observability.py`
- 测试：`tests/test_api.py`、`test_db.py`、`test_agent.py`、`test_langfuse_observability.py`、RAG / integration tests
- 部署：`docker-compose.yml`、`Dockerfile`、`.github/workflows/tests.yml`
