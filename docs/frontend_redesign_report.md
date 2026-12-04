# Enterprise Support Agent 前端与审批工作台升级报告

日期：2026-11-30  
范围：本地源码、隔离测试数据库与前端构建；未部署、未迁移持久业务库。

## 结果概览

已完成产品审计、导航与状态组件、Agent Chat 流程呈现、审批工作台闭环、可观测性与评估页收口、Dashboard 增强和本机回归。页面使用现有 FastAPI 数据；无对应数据的指标保持未接入。

## 架构与功能变化

```text
Vue Chat → POST /chat → LangGraph → 真实节点事件 / 业务结果 / RAG 证据
                                      ↓ 需要审批
Vue 审批台 → 决策事务 + 意见审计 → LangGraph Command(resume)
                    ↓                         ↓
              审批事件/恢复尝试       SQLite Checkpoint 状态
```

- Chat 按用户请求、执行节点、业务结果、RAG 证据和审批状态分区展示。只渲染服务端返回的事件，不渲染隐藏思维链；刷新不保留的会话状态会明确提示。
- 审批台提供本人待办、审批历史、搜索、历史状态筛选、上下文/证据、任务标识、意见输入、恢复状态与真实时间线。证据距离只标作排序参考，不作为事实支持证明。
- Action ID 明确映射到既有唯一 `task_id`，Thread ID 关联 Graph checkpoint，Run ID 和 Trace ID 从该 checkpoint 返回；不新增重复的 ID 概念。
- Dashboard 只展示已有运行/审批数据。评估页展示已保存的实际数据集和报告，并区分检索指标、生成检查与已观察回归集。
- 可观测性页展示认证范围内的本地 Run 详情和 Langfuse 配置状态。项目没有 Langfuse Trace 查询 API，因此没有伪造 Trace 树、Token、模型调用次数或延迟。

## 审批状态和恢复设计

1. 初次决定时，数据库事务原子写入决定、审批意见和 `resume_status=recorded`。
2. 恢复前由被分配的审批人认领恢复尝试，状态变为 `running`。
3. LangGraph 恢复成功后，恢复记录和任务状态写成 `completed`；Graph 抛错时写成 `failed`，保留已记录决定并允许同一决定重试。
4. 若 Graph checkpoint 已完成，但客户端响应或恢复状态写入丢失，重试会读取 checkpoint 最终状态并补齐数据库状态，不会再次运行已消费的中断步骤。
5. 同一决定重放幂等；更改为相反决定返回冲突。并发决策仍通过条件更新保证只有一个决定写入。

SQLite schema 升至版本 2，新增恢复状态列和尝试表。PostgreSQL 新增 Alembic migration `d91f34b8c2a1` 及对应 ORM/backend 实现。意见复用 `approval_task_events.details_json`，没有增加审批意见明文列。

## 代码变化

- 前端：`App.vue`、`ChatWorkspace.vue`、`ApprovalsPage.vue`、`DashboardPage.vue`、`ObservabilityPage.vue`、`StatusBadge.vue`、`PageState.vue`、`workbench.css`。
- 后端：`main.py`、`schemas.py`、`db.py`、`postgres_db.py`、SQLAlchemy `models.py`。
- 数据结构：SQLite schema v2；新增 PostgreSQL migration；仅在测试库运行。
- 验收：`tests/test_api.py`、`tests/test_db.py`、`tests/test_persistence.py`。
- 计划和证据：`docs/frontend_product_audit.md`、`docs/frontend_redesign_plan.md`、本报告及 `task_plan.md`、`findings.md`、`progress.md`、`docs/project_status.md`。

## 本机验证

- Python compileall：通过。
- 全量 pytest：**206 passed / 35.56s**。
- Vue production build：通过（Vite 6.4.6）。项目未配置独立 lint/typecheck 命令。
- Alembic SQLite 隔离迁移：upgrade head → downgrade base 通过；没有连接或迁移用户持久 PostgreSQL。
- `git diff --check`：通过；仅有工作区既有 LF/CRLF 行尾提示。
- 审批异常路径覆盖：正常批准/拒绝、相同决定幂等、相反决定冲突、请求人拒绝访问、非分配审批人拒绝访问、Graph resume 抛错后重试、checkpoint 已完成但状态确认丢失后的重试对账、服务重启后审批任务读取，以及现有并发决策用例。
- Docker：本机 Docker daemon 可访问，但标准 Windows 上下文扫描被受保护的 `.pytest-tmp-v21` 阻止；改用只含 Dockerfile 必需文件的隔离 tar 上下文后，镜像构建进入依赖安装阶段，但容器访问阿里云 Python 镜像时收到 `unexpected EOF`。因此镜像构建未通过。未运行 Compose、未启动容器。

## 未完成项与风险

- Langfuse Trace 查询/Observation 执行树需要服务端只读代理、项目范围校验和敏感内容审核；目前留在 Langfuse 控制台查看。本地页面不会暴露服务端密钥。
- Chat 对话历史尚无持久化 API；刷新页面会丢失对话视图，但已创建的审批任务及 Graph checkpoint 仍可由审批人工作台读取。
- 审批时间线仅包含数据库真实记录的任务分配、决定意见和恢复尝试；“用户查看”“每个 Graph 节点”“人工审批后最终业务结果”等事件尚未全部持久化，不会由前端补造。
- 当前演示批准只允许 Agent 流程继续，不会执行退款。
- Docker 镜像尚未在当前源码上成功构建；运行中的 WSL/Compose 项目未同步，因此不能声称部署已验收。
- PostgreSQL migration 与 backend 在本机迁移/ORM 测试覆盖，但没有对用户持久 `esa25` 数据库执行迁移或真实服务验收。需要后续单独安排隔离 PostgreSQL 验证，再由用户确认任何持久库迁移。

## 建议掌握的核心调用链

1. 先看 `src/support_agent/main.py` 的 `/chat`、`GET /approvals/{thread_id}` 和 decision 路由，理解 API 如何使用已认证身份和 Thread ID。
2. 再看 `src/support_agent/db.py` 的 `decide_approval_task`、`begin_approval_resume`、`finish_approval_resume`，理解决定事务与恢复状态为什么分开。
3. 最后看 `frontend/src/pages/ApprovalsPage.vue`，将待办、审批意见、时间线、恢复失败重试逐项对应到 API 响应。

