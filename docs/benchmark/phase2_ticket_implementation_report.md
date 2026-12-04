# Phase 2：Ticket / Conversation 本地实施报告

日期：2026-11-30

## 目标与架构

把原先只存在于 LangGraph checkpoint 的对话，关联到可持久读取的 Support Ticket。保留现有 FastAPI、LangGraph、SQLiteSaver、SQLite 默认业务库和可选 PostgreSQL 后端；旧 `/chat` 请求仍可不带 `ticket_id` 使用。

```text
Bearer identity
   ├─ Customer → tenant + own customer_id
   ├─ Service  → tenant + active service_customer_grants
   ├─ Approver → tenant + assigned ApprovalTask.thread_id
   └─ Admin    → no automatic business-ticket access
         ↓ SQL-scoped Ticket Repository
SupportTicket ── unique tenant/thread ── LangGraph checkpoint
      └── TicketMessage (actor role + run_id + timestamp)
```

## 实施范围

- SQLite schema version 3 新增 `support_tickets`、`ticket_messages` 和租户/客户/Thread 约束；只在临时测试库升级，没有初始化或迁移本机持久业务库。
- PostgreSQL Alembic revision `e4c281a8d2f0` 为 Ticket 增加 `order_source`、`thread_id`，为消息增加可空 `run_id`。持久 `esa25` 已先生成 custom-format 备份 `data/esa25_pre_phase2_ticket_20261130_v2.dump`，再从 `c7d4129a5ef0` 升级到 `e4c281a8d2f0`；`pg_restore -l` 可读，`alembic check` 无 schema drift。
- SQLite 和 PostgreSQL Repository 都在查询阶段按角色加 tenant/owner/grant/assigned-thread 条件。管理员没有自动 Ticket 读取范围。客服代办每条消息记录 `service` sender，实际客户保留在 Ticket.customer_id。
- 新增 FastAPI Ticket 列表、创建、详情、消息写入、客服状态转移 API。状态由服务端验证合法转移，关闭 Ticket 后拒绝追加客户/客服消息。
- `/chat` 可接收已授权 `ticket_id`；首次运行将 Ticket 绑定到新 Thread，后续消息与答复记录在 `ticket_messages` 并关联 Run ID。一个获授权客户与客服可按 Ticket ACL 继续同一线程；普通无 Ticket Thread 仍需原始 tenant/user 身份。
- Refund 审批任务沿用现有 Thread 关联。等待审批后 Ticket 状态转为 `waiting_approval`；审批 Resume 完成后恢复为 `in_progress`。审批人只可查看分配线程相关 Ticket，不可写消息或更新 Ticket 状态。
- Vue 新增 `/tickets` 队列/详情视图，角色切换使用服务端映射身份；详情可跳转到 Ticket 绑定的 Agent 对话。没有前端自造租户或授权状态。

## 新增测试

覆盖客户本人/跨租户、客服有授权/无授权客户、管理员无默认业务访问、审批人已分配/未分配线程、客服与客户跨角色继续同 Ticket Thread、消息角色与 Run ID 时间线、审批等待状态联动，以及 SQLAlchemy PostgreSQL Repository（以临时 SQLite ORM fixture 验证查询语义）。

Phase 2 新增 6 个验收用例：**6 passed**。完整本机 pytest：**219 passed / 43.88s**。Vue production build 通过；`docker compose config --quiet` 通过；`git diff --check` 通过（仅既有 LF/CRLF 提示）。

## 用户确认后的 SQLite 运行验收（2026-11-30）

- 用户确认先备份并迁移本机 SQLite。执行前 `PRAGMA integrity_check=ok`，原 `user_version=1`。
- 通过 SQLite Online Backup API 创建新文件 `data/support_agent.db.bak-20261130-phase2-ticket`；备份完整性 `ok`、版本仍为 1。未覆盖旧备份。
- 本机数据库迁移到 `user_version=3`；Integrity 和 `foreign_key_check` 通过。迁移前已存在的 13 张表行数保持一致；两个新 Ticket 表为空。
- FastAPI 生命周期启动后，真实库 `GET /tickets` 返回 200；当前身份可见工单数为 0。启动初始化后对照迁移前备份，原有表行数没有变化（固定演示种子为幂等写入）。
- 基于该数据库的临时副本完成完整 API smoke：创建 Ticket=201、`/chat`=200、Thread 已绑定、消息回读为 customer + agent。检查数据未发往外部服务。
- 临时副本位于 `%TEMP%\esa25-phase2-api-zpbau9nj`，含本地演示库副本和仅在副本中生成的测试工单。运行进程关闭 SQLite checkpoint 前曾锁定文件；系统拒绝删除该临时目录，故目前仍留在本机 Temp，未上传/提交。

## 用户确认后的 SQLite 与 PostgreSQL 运行验收（2026-11-30）

- SQLite 与 PostgreSQL 均已完成本阶段 schema 验收；未将 SQLite 数据导入 PostgreSQL。
- 本机 `.env` 已将 `V25_ORDER_STORAGE_BACKEND=postgres` 并配置 `esa25` 连接；`V25_RAG_STORAGE_BACKEND` 仍为 `chroma`，LangGraph checkpoint 仍独立使用 SQLite。
- PostgreSQL HTTP/API smoke：`/health` 200、创建 Ticket 201、`/chat` 查询订单 1001 返回 200；消息时间线为 customer + agent，Agent 消息正确关联 Run ID。本次测试创建的 PG Ticket/Run 已按精确 ID 清理。
- 实测发现 SQLAlchemy datetime 未转字符串导致 Ticket 响应 500，已在 PostgreSQL `_row` 序列化层修复。全量 pytest 在临时进程环境覆盖为 SQLite 兼容后端运行，**219 passed / 40.69s**；覆盖仅作用于测试进程，没有改写 `.env`。PG HTTP smoke 与本地回归分别记录。
- 没有重建或重启 Docker/WSL 容器。Phase 1 的 Docker image build 仍在依赖下载时发生 Docker API RPC EOF；现有 `/opt/project2` 容器不能证明对应当前工作区。
- 没有发送外部模型请求、访问真实客户数据、提交、推送或运行 GitHub Actions。

## 当前状态与下一道验收门

Phase 2 本机实现、SQLite/PG schema、PostgreSQL Ticket→Agent Chat→消息回读链路与全量 pytest 均已验收。未重建容器、未同步 WSL、未部署、未提交或推送。若要交付到容器环境，仍需先解决 Phase 1 Docker build 的 Docker API RPC EOF，再按项目既定工作流同步并运行容器验收；当前不将本机验收称为部署验收。
