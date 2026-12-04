# 成熟项目与当前 V2 差距矩阵

审查基线：2026-11-30 本地工作树；请参阅 [`当前 V2 审计`](current_v2_audit.md) 的工作区/发布边界。该矩阵用于排序，不意味着所有成熟产品能力都应移植。

| 业务模块 | 成熟产品做法 | 当前 V2 实现 | 差距 | 优先级 |
|---|---|---|---|---|
| 会话管理 | Conversation 与 Contact/Inbox/Message/Assignee 独立关联；状态、最后活动、等待/SLA 时间 | LangGraph Thread/State/checkpoint、API返回消息事件；没有成熟持久 Conversation entity/渠道 Inbox | 不能方便地跨请求查询一个客户的完整互动与负责人 | P1 |
| 工单管理 | Ticket 生命周期、队列、状态、优先级、Owner/Group、历史/审计 | PG ORM 有 SupportTicket/TicketMessage；核心 API/Agent 仍不是 ticket-first | 把现有表接成服务/API/页面、明确状态转移和事件 | P1 |
| 客户管理 | Customer/Contact 主档、组织/渠道绑定、客户历史 | Customer/Store/Ownership 数据结构有；身份仍是固定 demo token | 当前仅演示身份和虚构业务，不具备外部账户主档/身份整合 | P0（外放前）/P1（内部演示） |
| 订单查询 | Repo/API 按租户和客户/授权范围过滤 | SQLite + 可选 PG order repository有 scope tests，MockShop也先授权再取数据 | PG不是默认；两条后端路径长期需同一契约/集成测试 | P0 |
| RAG | 来源/版本/权限metadata、dense+sparse、过滤、引用、拒答、检索/答案分层评测 | Chroma默认；pgvector实验；版本/模型/tenant metadata；公开语料评估；ID citation检查与有限冲突保护 | 引用ID正确不等于主张被支撑；缺少经人工 adjudicate 的 groundedness 集与拒答门槛 | P1 |
| 工具调用 | 模型仅请求工具；服务层校验授权/业务规则；工具有超时、幂等和审计 | 路由确定性；身份绑定 MockShop StructuredTools；有限外部 HTTP Mock 服务 | 没有生产平台适配器；Tool/节点事件不是统一业务 Action 执行账本 | P0（真实执行前） |
| 人工审批 | 独立待办/负责人、强制授权、审计、锁定、审批与执行分离 | task scope、自审批阻止、决策幂等；resume attempts/retry/reconcile；UI有审批工作台 | 事务与 Graph checkpoint 独立；跨库恢复操作需对账；真实审批仅演示状态 | P0（真实执行） |
| 权限隔离 | 每个资源、查询、搜索、实时通知、导出与工具都做服务器授权 | Demo身份来自固定token映射，DB role；租户/客户/grant/assignee scope在部分 SQLite/PG Repo | 不能当真实身份认证；每个新增 API、ticket/history/events/RAG都需补 scope tests | P0（外放前） |
| 状态恢复 | 明确状态机、checkpoint、幂等操作、恢复队列/对账 | SQLiteSaver + approval task/resume attempt 状态、同决定重试 | PG业数与SQLite checkpoint跨存储；恢复工人和持久运维界面尚未成熟 | P0/P1 |
| 幂等处理 | 唯一键/事务/乐观锁/消息 outbox，外部请求支持重复/超时 | 售后 tenant-scoped idempotency、Webhook事件唯一与payload冲突检查、审批重复决策保护 | 外部退款未实现；未来要处理平台成功但本地超时的对账与outbox | P0 |
| 审计日志 | 状态变更按资源追加历史，有操作者、时间、旧/新值、trace | ApprovalTaskEvent、AgentRun、WebhookEvent、Langfuse；部分节点事件仅在响应 | 缺统一 ticket/order/action event timeline 和留存/脱敏策略 | P1 |
| Langfuse | Trace、span、模型/工具观察、筛选与成本指标 | 可选 Callback、历史合成 Trace；工作台仅状态与本地run，不查 Trace tree | 需要安全后端只读查询或在展示上明确跳转控制台；不应虚构 metrics | P2 |
| 前端工作台 | Inbox/queue → customer/ticket detail → messages/actions → assignment/history | 七个页面：Dashboard/Chat/Orders/Approvals/Knowledge/Evaluation/Observability | 缺客服处理队列与客户/工单统一详情；会话/业务对象导航不完整 | P1 |
| 评测体系 | 离线固定夹具、路由、retrieval、generation、业务安全分层 | 45 RAG、OOS、路由、公开数据集；历史报告/评测页 | 数据快照和观察状态要统一登记；语义正确率不能由规则屏幕替代 | P1 |
| 部署和监控 | 支持升级/回滚、迁移、health/readiness、备份、指标、告警 | Docker Compose + 3 服务；独立 PG 开发环境；CI包含 PG job 与全测配置 | 当前工作树未发布/未部署，近期 Docker 构建报告失败；无本次重验证 | P1 |

## 优先级定义

- **P0**：任何真实用户/真实副作用上线前必须满足的身份、租户、幂等和一致性要求。
- **P1**：把当前模拟业务形成可查询、可追踪、可继续处理的售后闭环；也是本项目最重要的演示提升。
- **P2**：操作效率、Trace查询与运营报表等成熟度提升。
- **P3**：当前不投入：多渠道、复杂自动化编排、通用工作流搭建器、multi-agent 自主协作、真实付款执行。

