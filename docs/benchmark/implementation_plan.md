# V2 分阶段改造计划（已验收，执行中）

## 执行状态（2026-11-30）

- 用户已验收总体方案并授权按阶段执行。
- Phase 1 本机源码基线：pytest 213 passed / 39.21s、Vue production build、Compose config、离线锁文件检查、隔离 PostgreSQL migration/backup-recovery 检查均通过。
- Phase 1 未完全关闭：Docker 镜像构建在下载依赖时收到 Docker API RPC EOF；当前运行的 `/opt/project2` 容器无法与这份未提交工作区关联。没有启动、重建或同步容器。
- 本地与 `origin/main` 的提交点均为 `6b1168c`；大量工作区变更仍未提交。GitHub Actions 未运行；遵守先跑通电商 Ticket/Conversation 链路再推送的既有决定。
- Phase 2 Ticket/Conversation 本地实现已完成：SQLite/PG Repository、FastAPI API、Thread/Run 消息关联、角色隔离和 Vue 队列/详情就绪；6 个新增用例通过，全量 pytest 219 passed。经用户确认，本机 SQLite 已备份并从 user_version 1 升级到 3；完整性、外键检查通过，原 13 表行数保持不变，API GET /tickets 200。
- 用户说明后续主要使用 PostgreSQL。只读检查发现 `esa25` 当前 Alembic revision `c7d4129a5ef0`，尚无 Ticket Thread/Run 新列；项目根 `.env` 的 `DATABASE_URL` 未配置，当前本机后端仍为 SQLite。PG 备份/迁移至 `e4c281a8d2f0` 与运行后端切换需单独授权。Docker build/容器验收仍受 Phase 1 RPC EOF 阻塞。
- 任何现有 SQLite / PG 数据库迁移和容器部署仍需独立验收；当前只在随机隔离 PG 库验证，没有对持久数据执行迁移。

目标是快速完成一个可信的售后业务闭环，服务于可操作演示。成熟产品的多渠道、运营和自动化能力不作为当前范围。计划基于 [`V2 审计`](current_v2_audit.md)、[`差距矩阵`](gap_matrix.md) 和 [`目标架构`](target_architecture.md)。

## 必须做、值得做、暂不做

- **必须做**：保护真实身份/租户边界；Ticket/售后状态有源记录；审批/Action 幂等、失败可重试；RAG证据来源与回答边界可审计；已有主路径的回归测试和可复现启动。
- **值得做**：客服 Ticket 队列/详情、消息时间线；RAG 搜索与 Bad Case 体验；Langfuse trace 关联；公开集/生成评估分开呈现。
- **暂时不做**：接真实支付/退款、接商业电商平台、真实客户数据、额外 Rasa、multi-agent 平台、通用工作流编辑器、多渠道渠道适配、复杂 SLA/BI、全量 Zammad/Chatwoot 式管理功能。

## Phase 1：冻结当前验收基线并修复交付一致性

1. **改造目标**：确定本地/公开仓库/部署三份状态，确保当前工作区能重建、测试结果可复现。
2. **业务价值**：任何后续演示都对应确定版本和可重现数据。
3. **修改文件**：`AGENTS.md`、`docs/project_status.md`、`docs/ARCHITECTURE.md`、README、CI workflow、Dockerfile/Compose（仅审计发现必要时）。
4. **数据库变更**：无业务数据迁移；只允许临时 DB 的 migration integration 测试。
5. **API 变更**：无。
6. **实现方案**：清点提交/dirty 状态；锁定基线报告、Docker build 与前端构建；检查 CI path filters 覆盖 migrations、data、frontend、docs。
7. **风险**：工作树已有多人/多阶段修改和 SQLite 备份，必须逐文件隔离；CI 未跑不能称已发布。
8. **测试用例**：全量 pytest、Alembic upgrade/check、Vue build、Compose config、Docker build、无外部 key smoke。
9. **验收**：本地版本/工作区/部署分支号均记录；所有报告标注数据快照及是否真实运行。
10. **回滚方案**：不做持久数据变更；代码仅通过可单独回退的提交/PR交付。

## Phase 2：Ticket 与会话业务闭环（面试演示主链）

1. **目标**：把对话变成附着于工单的持久交互；复用现有 `SupportTicket`、`TicketMessage`，不重做客服产品。
2. **业务价值**：能演示客户问题如何进入可由客服继续处理的队列。
3. **修改文件**：新增 ticket service/repository/router/schemas/tests；`main.py` 只挂路由；Vue 新增 Tickets 队列/详情或整合 Dashboard/Chat；更新 API 文档与场景目录。
4. **数据库变更**：审阅字段与复合 tenant foreign keys；如需 status events/assignment，先给 Alembic migration 和回滚 SQL，不迁真实数据。
5. **API 变更**：认证的 Ticket create/list/detail/message/status endpoints；分页/过滤优先以 tenant/assigned role scope 实施。
6. **实现方案**：POST /chat 接受可选 Ticket ID 或创建 Ticket；每轮消息/结果与 Run/Thread关联；查询结果/模型证据分开保存；每个状态动作由服务端转移表验证。
7. **风险**：长消息的 PII/保留/脱敏；Thread 与 Ticket 生命周期不相同；不能把 graph checkpoint 暴露给客户。
8. **测试**：客户仅访问自己的 Ticket；客服按授权；跨租户/伪造 owner 拒绝；消息顺序/续接；Ticket 关闭后业务规则；API、Agent、Repository 一致。
9. **验收**：同一工单可查看消息、订单、RAG证据、运行状态与处理人；无身份参数伪造；页面刷新能从 API 重新加载工单。
10. **回滚**：新增字段 nullable/additive；旧 `/chat` 请求合约兼容；回退代码时保留新增表/列，避免丢失演示 Ticket。

阶段状态：本地代码、SQLite 与 PG schema、PG Ticket→Chat 实机流程及全量回归均已完成；报告见 [`Phase 2 Ticket 实施报告`](phase2_ticket_implementation_report.md)。容器交付仍待按 Docker 内部构建结果同步和验收。

## Phase 3：人工审批与 Action 一致性

1. **目标**：将 ApprovalTask、Graph Resume 和未来业务 Action 的状态边界统一呈现。
2. **业务价值**：审批失败/超时可查看、可安全重试，不出现 UI 状态与 Agent checkpoint 不一致。
3. **修改文件**：现有 `main.py` 审批路由、SQLite/PG backend、`persistence/models.py`、Vue ApprovalsPage、审批 verifier/tests、`docs/hitl_design.md`。
4. **数据库变更**：只在本阶段决定前做 schema review；新增列/表必须 migration、临时库 round-trip 和明确回滚；持久 PG/SQLite 迁移单独批准。
5. **API 变更**：恢复状态/attempt timeline、同决定幂等重试、审批意见、Action read-only状态查询；不开放 approver_id 由客户端指定。
6. **实现方案**：决策事务保存决定与 event；claim attempt 后 resume；失败持久记录；同一决策重试；checkpoint 已完成则 reconcile；不重复真实副作用。
7. **风险**：DB与SQLiteSaver不可原子化；租户身份重查、进程崩溃窗口、并发恢复。
8. **测试**：决策重复/冲突、异审批人、requester自批、事务写成功resume失败、resume已成功客户端超时、服务重启重试、并发 claim、tenant scope。
9. **验收**：状态图每一状态由真实持久行支撑；重试不重复副作用；Trace/Run/Thread/Task/Action可以关联。
10. **回滚**：迁移先 additive；API兼容旧字段；新流程关闭时仍保留待办只读能力。

阶段状态：原有审批恢复状态机、审计事件和 attempt 持久化已实现；2026-11-30 在 PG `esa25` 完成实机链路验收：申请进入 pending、审批人批准后 LangGraph 恢复为 completed、重复提交幂等、一个 resume attempt、resume_started/completed 各一条，验收 Ticket/Run 数据已清理。Phase 3 实机验收通过。

## Phase 4：RAG 证据可信度与公开语料质量

1. **目标**：为公开资料试点建立可复核的来源→chunk→引用→claim链，并处理错召回/证据不足。
2. **业务价值**：演示回答能展示“哪些结论基于哪一份来源”，不能用相似度暗示真实准确率。
3. **修改文件**：`rag/retrieval.py`、`answer.py`、pgvector store（仅证据确认所需最小修改）、评测 case/report、测试。
4. **DB变更**：优先只读与实验表；政策版本/模型/维度必须隔离，禁止覆盖原 Chroma。
5. **API变更**：只扩充证据 DTO 元数据，不改变现有 `/chat` 基本字段。
6. **方案**：保留已有30条公开评测及45条开发集独立；人工审查 gold；按 platform/source filter；增加 relevant-but-unsupported、conflict、no evidence、out-of-scope cases；先离线/mock验证后才申请外部模型调用。
7. **风险**：小样本不能统计显著；eBay政策仅适用平台/司法范围；外发语料需额外授权。
8. **测试**：过滤隔离、source版本、chunk hash、正确/无效/不支持引用、冲突政策、无答案和非空无关召回。
9. **验收**：检索、生成、拒答指标分开；Bad Case包含原问题/证据/错误标签/人工结论；不以调低阈值掩盖失败。
10. **回滚**：默认 Retriever/提示词保留，实验功能使用隔离开关。

阶段状态：15 条案例与 claim-level 标签已获用户审核。Phase 4.1 来源引文审计通过；Phase 4.2 真实运行和 Phase 4.3 GND-01 双 facet/RRF 修复均已用户验收。Phase 4.4 离线夹具审计证明合法引用编号仍可能不支持主张。Phase 4.5 已实施 POL-06 退款时效来源要求；缺失时拒答并隐藏无关证据。Phase 4.6 修复 GND-11 否定条件误路由；Phase 4.7 修复 GND-06 复合回答被单项约束截断；Phase 4.8 修复 GND-12 延迟同义问法漏触发状态保护；Phase 4.9 修复 GND-09 开票时效承诺漏触发隐私约束；Phase 4.10 修复 GND-13 将时效窗口误说成订单实时阶段。最新全量 pytest **239 passed / 64.46s**；GND-13 实检索与引用检查通过。详细报告在 `reports/phase4/`。

## Phase 5：客服与审批前端完成演示主线

1. **目标**：让客服一屏查看队列、Ticket/customer/order、消息、证据和下一步；审批人只看分配任务。
2. **业务价值**：5分钟演示可从客户问题走到支持处理和审批，不切多个孤立的调试页。
3. **文件**：Vue Router、TicketsPage/详情组件、ChatWorkspace、ApprovalsPage、API client、CSS、前端/API测试、演示脚本。
4. **DB/API**：依赖 Phase2/3 contract，不让 UI 自造状态/身份权限。
5. **实现**：队列过滤、详情侧栏、真实loading/empty/error/retry、事件时间线；仅展示API返回字段。
6. **风险**：宽屏/移动适配、切角色遗留客户端缓存、旧页面向后兼容。
7. **测试**：角色切换隔离、刷新加载、API失败、无待办、无证据、无审批权限；Vue build。
8. **验收**：客户、客服、审批人各有可说明的工作区；审批人在待办处理且请求人看不到其队列/决策控制。
9. **回滚**：保留现有页面路由，新增路由可直接退回。

## Phase 6：可观测性与评估门禁

目标：让 Run/Thread/Action/Trace IDs明确关联；将固定数据集按 intent、retrieval、grounding、policy/safety、business outcome分层。CI用Mock/fixture，无需外部 API；真实模型评测作为人工批准的单独动作。输出版本化 Bad Case 及修复回归，不能把单一 100% screen作为语义准确率。改动限评测/日志、Langfuse边界、CI/文档。验收至少包含全量 pytest、PG integration、Vue build、lock/migration检查、报告样例；不启动生产部署。

## Phase 7：演示复现和交付

目标：一条通用 Docker Compose 路径在 Windows/Linux/macOS 的 Docker 引擎上启动（WSL作为本机特殊路径而不是唯一方案），初始化虚构样本，运行 health/demo smoke。文档写清 env、数据持久化、依赖版本、备份/恢复、停止/清理边界。只有阶段验收通过且用户同意后才同步运行环境、提交、推送或触发 CI。任何持久库迁移前先备份、dry-run和批准。

## 阶段边界

总体路线已获用户验收，可以按阶段实施。每阶段先保持小范围、离线可验证；涉及持久数据迁移、外部模型数据发送、部署、提交或推送时，遵循相应的独立授权边界，不把本地测试结果称为线上验收。

