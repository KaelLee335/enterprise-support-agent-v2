# 前端产品改造计划

日期：2026-11-30  
基线依据：`docs/frontend_product_audit.md`。目标是把现有 Vue 工作台升级为可验证的 Agent-native 售后工作台；保留 FastAPI/LangGraph/RAG/权限边界，不制造虚假功能。

## 产品信息架构

继续保留七个一级入口，建议按工作流分组：

1. **运营**：工作台、订单。
2. **Agent**：智能客服、知识证据、评估。
3. **人工处理**：审批工作台（主入口，突出待办数量仅在 API 提供时展示）。
4. **质量与观测**：运行与 Trace、评估资产。

页面公共 Header 展示当前 Demo 身份、环境和页面上下文；身份切换仅是演示身份 selector，不能暗示真实认证。导航高亮、面包屑和窄屏菜单统一。

## 设计原则

- 桌面端采用高信息密度的浅色 SaaS 控制台，优先可读、可操作；移动端支持基本查看和审批，不追求复杂表格完整编辑。
- 建立统一颜色/字体/间距/圆角 tokens，以及 Button、Badge、DataTable、Drawer、ConfirmDialog、InlineAlert、Loading、Empty、Error、CopyId 等基础组件。
- 状态标签按业务语义统一：`pending` 待审批，`approved_demo` 演示已批准（未执行退款），`rejected` 已拒绝，`cancelled` 已取消；Agent run 的 `running/pending/completed/failed` 与审批状态分开显示。
- 只显示事实：LangGraph 事件、返回证据、业务结果、数据库审批事件。禁止模型思维链、推测风险评分、虚构工具/审计事件或虚假指标。
- 每项审批操作显示忙碌/确认/错误状态；401 引导检查本地演示身份，403 说明角色不足，404 说明任务当前不可见，409 提示已被处理并刷新服务端状态。网络失败不能乐观显示成功。

## 成熟产品交互参考

- ServiceNow 的 My Approvals 将“待本人审批”作为独立列表入口，并允许从列表或单条详情做决定；本项目采用待办队列 + 独立详情，不增加当前后端不支持的批量审批。[ServiceNow My Approvals](https://www.servicenow.com/docs/r/security-management/data-loss-prevention/working-with-my-approvals-module.html)
- Jira 审批围绕工作项状态流转，审批人可以留下评论/反馈，审批后工作项才按 workflow 进入下一状态；因此本项目必须区分“决定已记录”“Graph 已恢复”“演示流程完成”，并把意见持久化后才能在 UI 开放评论输入。[Jira approvals](https://support.atlassian.com/jira-software-cloud/docs/what-are-approvals/)
- Langfuse 把 Trace 和 Observation 组织为可查询的观测数据模型；本项目的本地运行记录和 checkpoint 不能替代 Langfuse Trace 详情，应用内 Trace 浏览需要真正的查询 API。[Langfuse observability data model](https://langfuse.com/docs/observability/data-model)

## 分阶段实施建议

### Phase 2 — 设计系统与导航

- 盘点现有 CSS tokens 和共享页面，增量统一 Layout、Sidebar/Header、响应式断点。
- 抽取通用状态 Badge、Loading/Empty/Error、数据表格、详情 Drawer、复制 ID 控件。
- 保留所有七个页面、现有 API contract 和已验收权限行为。
- 验收：`npm run build`、页面 smoke；检查常见桌面尺寸与窄屏布局；不得改后端业务。

### Phase 3 — Agent Chat 业务流程呈现

- 分成请求/答复、执行事件、工具结果、RAG 证据和审批等待区。
- 事件时间线消费 `ChatResponse.events`，保留真实节点、状态、耗时与证据 ID；不渲染模型隐藏思维链。
- 明确区分本地 `run_id`、Graph `thread_id` 与 Langfuse `trace_id`；复制功能只复制已返回的 ID。
- 在可行范围内增加刷新后的状态核对入口；持久会话列表若需 API/表结构则先另行提出。
- 验收：订单、政策、MockShop、退款待审、拒绝、批准路径；loading/error/retry 不假成功。

### Phase 4 — Approval Workbench（核心）

**前端目标：**主/详情分栏；真实待审批与历史列表；搜索与现有字段筛选；详情中展示 requester/actor、订单、问题、当前 Agent 答复、RAG 证据、任务状态及 task/thread/run/trace 标识；操作栏含批准/拒绝和可选意见输入。

**必须先补充的后端设计（不在审计阶段实施）：**

| 需求 | 当前缺口 | 最小扩展候选 |
|---|---|---|
| 审批意见 | `ApprovalDecision` 只有 `approved`；数据库无 comment 列 | 新增受限长度 `comment`，在 decision event `details_json` 或 additive migration 字段持久化；定义留存和列表是否暴露 |
| 真实审批时间线 | `approval_task_events` 已存 assigned/approved/rejected，但无读取 API；未记录 resume 状态 | `GET /approvals/{thread_id}/events` 或合并详情响应；恢复阶段须记录 started/completed/failed 并确保事件幂等 |
| 重试恢复 | task 更新与 Graph resume 不同事务；resume 错误后没有状态/API 重试机制 | 先明确状态机与恢复所有权/幂等键，再加 additive 字段/事件和恢复端点；批准状态不回滚为 pending |
| Action ID | `task_id` 唯一代表审批任务，但公开 response 不一致 | 明确定义 Task/Action 映射并在 API schemas统一返回；不创建重复 ID 概念 |
| task 与原 Run 关联 | task 表没有 run_id；thread 可从 checkpoint 关联 state.run_id | 决定是否在创建 task 时持久化 `run_id`，用于 checkpoint 不可用时显示与关联 |
| 列表筛选/分页 | 只返回全部 assigned pending 和最近 100 项历史 | 使用 `status, q, cursor/limit` 服务端筛选；访问仍由 `tenant_id + approver_id` 限定 |

必须先在隔离测试数据库验证 SQLite/Postgres schema 一致、迁移可逆与权限/重复提交/恢复失败测试，再考虑影响持久 demo DB 的迁移。生产化外部执行不在本次 UI 计划内。

### Phase 5 — Langfuse 与评估

- 评估页保留离线已保存资产和清晰的数据集标记。
- Langfuse 当前仅显示配置状态；如要 Trace 浏览，需要后端使用服务端凭据代理查询并限制项目/租户数据，审查输出脱敏，禁止在浏览器暴露密钥。
- 如果 Langfuse API 当前配置不含 project id 或查询权限接口不可验证，就先展示有明确外链（若安全可构造）和本地运行关联，不承诺 Trace detail。
- Token、延迟、异常率按真实 API 返回字段展示；缺失数据写明未采集。

### Phase 6 — Dashboard 与体验收口

- 聚焦有数据支撑的当前用户运行、完成/失败、待审批数、最近运行/审批。
- 不添加没有真实 source 的平均耗时、风险评分、满意度或 Token 图表。
- 对筛选、分页、错误重试、身份切换及不同屏宽做统一处理。

### Phase 7 — 验收和报告

- Python：全量 pytest；新增 API、Repository、Graph 恢复与权限测试。
- 前端：生产构建；若仓库已有 lint/typecheck 才运行，不为本次增加无必要大依赖。
- Compose：静态配置检查；实际运行只走既有授权部署流程，不从 Windows checkout 抢占 WSL 端口。
- 手动/API 测试：普通问答；待审批→分配人决策→状态回读；重复决策；拒绝；恢复失败；刷新后重读；非审批人和跨租户。
- 交付报告标明本机/Mock/真实外部 Trace/容器证据来源和日期，不把历史 WSL 通过结果当当前版本验收。

## 实施范围和顺序

建议顺序：Phase 2 基础组件 → Phase 3 Chat → 先完成 Phase 4 后端/API 增量设计与测试，再做审批 UI → Phase 5 可观测性/评估 → Phase 6 Dashboard → Phase 7 验收。Phase 4 的意见持久化和恢复状态属于数据/API 变化，必须先单独确认迁移方案与状态模型；其他前端样式和只读页面可在现有合同内增量实施。

## 当前执行状态

- Phase 1–4 和 6 已按本地实现完成；Phase 7 本机验收通过。具体证据在 `docs/frontend_redesign_report.md`。
- Phase 2–3 沿用 Vue 3/Vite，没有增加前端依赖；Chat 明示会话暂存于当前页面，刷新不保留。
- Phase 4 增加审批意见审计、任务事件 API、恢复状态/重试/检查点对账，以及 SQLite schema v2 与 PostgreSQL Alembic 增量迁移。只在隔离测试库验证；没有迁移持久库。
- Phase 5 展示本地 Run 详情和 Langfuse 配置状态。应用当前没有 Langfuse Trace 查询 API；页面明确区分 Langfuse Trace 与本地 Run，不伪造 Trace 树、Token 或延迟。
- Phase 6 Dashboard 展示真实运行统计、当前审批人待办和近期审批；未采集的时延、Token 继续标示为未接入。
- 全量 pytest、前端 production build 与 diff 检查已通过。Docker 镜像构建因本地构建上下文受保护临时目录和容器内镜像源网络 EOF 未完成；没有启动容器或 Compose。
- 无持久数据库/向量库改动、无外部 API 调用、无 WSL/Compose 部署、无 Git 提交或推送。
