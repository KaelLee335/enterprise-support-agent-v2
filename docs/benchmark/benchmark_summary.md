# 成熟项目对标总览

审查日期：2026-11-30。调研的目的是借鉴业务边界和工程模式，不按 Star 数或 README 宣传语打分，也不把成熟产品的全部范围搬进 V2。

## 结论摘要

1. **客服工作台：Chatwoot 是最贴近前端/Conversation 的参照，Zammad 是 Ticket/SLA/权限审计的参照。** 两者把消息、客户、渠道、分配、状态、历史和运营事件建成持久对象；当前 V2 的聊天请求/Graph state 还不是完整工单工作台。
2. **Agent 执行：SupportFlow AI 的确定性 proposal → human review → execution 及锁/事务/幂等设计值得重点读。** 但它只有 3 次公开提交，属于范围较完整的演示实现，不代表生产成熟。Enterprise Agentic Support 更像早期 LangGraph 教学骨架，README 中不少能力仍是计划。
3. **RAG：Production RAG Assistant 是工程模式参考，不是已证实的生产服务。** Fake provider CI、pgvector、评测、workspace filter、版本化 ingestion 可借鉴；先做小规模对照，不应因其清单而堆叠 reranker、RRF、异步导出。
4. **对话控制：参考 Rasa/CALM 的“语言理解与业务执行分离”，使用现有 LangGraph，不再引入第二套编排框架。** Rasa OSS 已进入 maintenance mode，当前官方文档产品与开源仓库需要分开判断。
5. **真实成熟产品是适合照搬的不技术清单。** V2 当前目标应是把已有订单/售后/审批/RAG连成可审计的 Ticket/Conversation 生命周期，并清晰保持身份、业务规则、数据库事务、Agent 编排、LLM 文案各自边界。

## 对标矩阵

| 领域 | 成熟产品可核验做法 | 当前 V2 对照 | 启发 | 优先级 |
|---|---|---|---|---|
| 会话管理 | Chatwoot Conversation 关联 Account/Inbox/Contact/Assignee/Team/Message，并有状态、优先级、等待/SLA 时间 | 有 Thread/checkpoint 和前端对话；没有上线的 Ticket/Message 生命周期 API | 将 Ticket/Message 变成业务记录，Thread 作为 Agent runtime 关联对象 | P1 |
| 工单状态 | Zammad Ticket 有状态、group/owner、历史、trigger/workflow、SLA | PG ORM 已有 SupportTicket/TicketMessage 表；目前 Agent/HTTP 核心流程未全面围绕 Ticket 运作 | 定义最小状态机和明确状态事件，不加通用规则引擎 | P1 |
| 客户与身份 | Contact/Customer 与 Agent/Team 区分，授权由服务端账户/组规则执行 | Demo token 固定身份映射，角色和 customer binding 服务端解析；不是生产身份认证 | 保留演示边界；未来先接真实 IdP，再迁移授权策略 | P0（若外放） |
| 订单所有权 | 业务接口和 Repository 以可信身份/作用域过滤 | SQLite 和可选 PG Repository 有 tenant/customer/grant/assigned-task 过滤；Demo 令牌公开 | 持续保持 SQL scope，并补真实身份来源前的拒绝默认行为 | P0 |
| Agent 工具 | LLM 只提出/整理信息，业务服务决定是否允许；审批与执行分离 | 规则路由、LangGraph 节点、绑定身份的 MockShop tools；没有商业退款执行 | 保持“LLM 无 DB 写权限”，写操作只能由服务端确定性服务执行 | P0 |
| 审批恢复 | SupportFlow 提供分离审核/模拟执行、订单锁/事务/唯一约束思想 | 当前工作区有决策幂等、resume attempts 与恢复对账；Checkpoint 仍 SQLite，PG/SQLite 双实现需要一致回归 | 固化 pending→decision recorded→resume running→completed/failed；把 Attempt 与 Action/Run/Thread 可查询关联 | P0/P1 |
| 幂等和外部系统 | 支付/通知/工单流使用事务、锁、唯一约束、outbox，并承认 at-least-once | 模拟售后有 tenant-scoped 幂等键；MockShop webhook 有签名、event 唯一键/顺序处理；没有真实退款 | 外部调用坚持幂等与审计，通知用 outbox；不宣称平台真实执行 | P0 |
| RAG | Production RAG Assistant 采用文档版本、混合召回、过滤、引用/拒答、eval gates | Chroma 默认；另有 PGVector 实验路径与公开检索评估；citation ID 检查不等于语义支持 | 优先准确 metadata/scope、支持度审查、拒答和 Bad Case；之后再测试 hybrid/reranker | P1 |
| 前端工作台 | 客服队列、详情、客户/工单上下文、协作历史、筛选、状态反馈 | Vue 已有 Dashboard/Chat/Orders/Approvals/Knowledge/Evaluation/Observability 页面；业务视图仍以 Agent run/演示数据为中心 | 先补 Ticket 队列/详情、指派/历史、错误恢复状态，不做装饰性指标 | P1 |
| 评测 | 离线 fixture + 数据库集成 + 业务场景/Agent评估分层 | 有 45-case 开发集、OOS、公开语料实验和路由集；不同数据集必须分开报告 | 维持 dataset/version/来源/运行配置并报告实际失败样例 | P1 |
| 运维 | Chatwoot/Zammad 提供真实多进程部署/升级/安全发布；RAG 样例提供 fake-provider CI | 当前旧 Compose 是 Agent + Mock 服务；V2.5 PG/pgvector改动和前端工作仍在本地未提交树 | 任何默认切换前做兼容/迁移回滚和可复现 CI；此轮不部署 | P1/P2 |

## 维护与证据可信度

| 项目 | 截止审查日信号 | 本报告的定位 |
|---|---|---|
| Chatwoot | v4.20.2 于 2026-11-28 发布；官方 API/部署/架构文档完整，Rails/Vue/PostgreSQL 与 RSpec/Compose 代码可核验 | 成熟产品，重点学客服对象和协作流程 |
| Zammad | 2026-11-30 有提交；7.2.3 安全版 2026-11-11；官方 API/管理员/部署/升级文档完整 | 成熟工单产品，重点学 lifecycle/roles/audit/SLA |
| SupportFlow AI | 3 commits，最后 2026-10-18；目录和业务实现内容完整但公共维护历史短 | 有价值的小型工作流样例；不作为长期生产成熟度证据 |
| Enterprise Agentic Support | 10 commits，最后可见 2026-09-18；实现范围仍是早期 Customer/Transaction 查询图 | 教学架构骨架；README 规划不能视为已实现功能 |
| Production RAG Assistant | 118 commits，最近可见 2026-05-28；有 v0.1.0、CI 和系统化目录；未独立执行测试 | RAG 工程化样例；声明需自行验证 |
| Rasa OSS / CALM | OSS 3.6.21 于 2025-01-13；README 标记 maintenance mode；当前 Rasa docs 已转 Mantle/Skills | 只借鉴对话控制原则，区分旧 OSS 与当前产品 |

## 适用于 V2 的最小方向

下一步不是换框架，而是沿已有 `SupportTicket`/`TicketMessage` 模型建立真实 API 和服务层，将一个已有闭环落实为：客户提出问题 → 建立/续接 Ticket → 订单/政策证据 → deterministic decision → 指派审批/客服动作 → 持久状态与事件 → 客户可见结果。所有新流程使用 tenant/user scope、数据库幂等键和可重试状态；用 LangGraph 保存运行上下文，不让 Graph 取代普通业务 CRUD。

详细审计、差距、目标架构和路线图见本目录下其他报告。所有这些是建议方案，等待用户确认后才进入大范围代码改造。

