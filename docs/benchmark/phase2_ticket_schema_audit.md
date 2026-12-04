# Phase 2：Ticket / Conversation Schema 审计

日期：2026-11-30。现状与权限审计本身为只读；文末另列本阶段已完成的本地 schema 实施。没有对持久数据库执行迁移。

## 现状

- PostgreSQL ORM/Alembic 已有 `support_tickets` 与 `ticket_messages`。Ticket 按 tenant/customer 限定，可关联店铺订单；Message 使用 `(tenant_id, ticket_id)` 复合外键。模型有主题、状态、优先级和时间，但缺少 Graph Thread/Run 关联。`postgres_db.py` 尚无 Ticket repository，FastAPI 也没有 Ticket CRUD、消息或状态 API。
- 当前默认 SQLite `SCHEMA_VERSION=2`，包含订单、用户/租户授权、审批、Run、Webhook 和售后表，但没有 `support_tickets` / `ticket_messages`。SQLite 仍是默认业务存储；不能只实现 PG 页面，否则默认演示无法使用。
- `/chat` 支持可选 `thread_id` 并在 Graph checkpoint 中保存会话；恢复时校验 `tenant_id` 和 `user_id`。`AgentRun` 有 run/trace 元数据，但与 Ticket 无关系。
- 审批任务已按 `thread_id` 关联 Graph；PostgreSQL 的 ApprovalTask 还有可空 `ticket_id`，SQLite 没有。两者现阶段都可通过 Ticket.thread_id 关联审批，不必重建 SQLite 的 `approval_tasks`。
- 身份来自服务器端 Demo Bearer → membership。Customer 有绑定 customer_id；Service 仅通过有效 `service_customer_grants` 获权；Approver 按被分配任务访问；Admin 管理同租户身份，但不自动获得所有订单/工单读取权。公开 Demo token 仍不是生产认证。

## 推荐最小增量

保留现有 PG Ticket 表，补齐本地默认 SQLite，并明确关联：

1. **SupportTicket**：`tenant_id`、`customer_id`、`ticket_id` 及其复合唯一键；可选 `store_id/order_id/source`；`subject/status/priority`；可空 `thread_id` 并建立 tenant 范围唯一索引；创建/更新时间。状态先使用 `open`、`in_progress`、`waiting_customer`、`waiting_approval`、`resolved`、`closed`。
2. **TicketMessage**：`tenant_id`、`ticket_id`、`message_id`、`sender_id/sender_role/content/created_at`；可空 `run_id`。消息对 Ticket 使用 tenant 复合外键；Thread 由父 Ticket 的 `thread_id` 承载，审批仍按已有 Thread ID 关联。
3. **SQLite**：schema version 从 2 增至 3；新增空表、索引与 tenant/customer 外键，不改写现存订单、审批或消息数据。旧版本数据保留原样。
4. **PostgreSQL**：新增 Alembic revision，为既有 Ticket 加 nullable `thread_id`、唯一索引，为 Message 加 nullable `run_id`；不填充旧数据。迁移测试只用随机隔离库。
5. **授权与状态**：Customer 只看/发本人 Ticket；Service 的 SQL 必须与有效 customer grant 联查；Approver 只通过分配给自己的 ApprovalTask.thread_id 读取所需上下文；Admin 不默认取得业务记录范围。只有 Service 可更新处理状态，调用服务校验明确的状态转移。

### 迁移 SQL 轮廓（PostgreSQL）

```sql
ALTER TABLE support_tickets ADD COLUMN order_source varchar(40) NOT NULL DEFAULT 'internal';
ALTER TABLE support_tickets ADD COLUMN thread_id varchar(160);
CREATE UNIQUE INDEX uq_ticket_tenant_thread
  ON support_tickets (tenant_id, thread_id) WHERE thread_id IS NOT NULL;
ALTER TABLE ticket_messages ADD COLUMN run_id varchar(100);
```

Alembic 降级轮廓：先删除 `uq_ticket_tenant_thread`，再删除新增的 `ticket_messages.run_id` 与 `support_tickets.thread_id`。执行完整降级前必须确认没有 Ticket/Message 依赖这两个关联值；更安全的应用回滚是回退代码但保留 nullable 列和索引。

### SQLite 迁移与回滚

升级只新增 `support_tickets`、`ticket_messages` 和对应索引，之后更新 `PRAGMA user_version=3`。没有既有 Ticket 行要转换。代码回滚时建议保留新表；如果确实要把 user_version 恢复为 2，只在确认版本 2 代码能读取其既有表结构后执行，且保留新增表/行以免丢失演示记录。只有新表仍为空时才可执行 `DROP TABLE ticket_messages; DROP TABLE support_tickets;` 的物理回滚。

## 风险与验证门

- 当前 PG Ticket 的订单外键约束到 `orders(tenant_id, store_id, order_id)`；SQLite 订单与 MockShop 订单分表/外部化。Repository 必须先用现有授权路径验证订单归属，不能仅凭客户端传来的 order_id 建 Ticket。插入时保留 source/store 信息，避免跨租户拼接。
- Ticket 内容会持久保存客户消息；新 API 要限制消息长度、阻止请求体覆盖 tenant/customer/user/role，并遵循现有脱敏日志规则。
- 本轮仅检查了现有配置，未读取业务 Ticket/客户消息，也未触碰数据库。任何对现有 SQLite 或专用 PostgreSQL schema 的迁移、演示容器重建仍需单独验收；代码和隔离测试可先继续。

## 实施进度（2026-11-30）

- 已新增 SQLite schema version 3：`support_tickets`、`ticket_messages`、租户/客户外键、租户/Thread 唯一索引和消息 Run 关联字段。没有向现有业务库执行初始化或迁移。
- 已新增 PostgreSQL Alembic revision `e4c281a8d2f0`：为既有 Ticket 增加 `order_source` / `thread_id`，为 Message 增加可空 `run_id`。字段均为兼容性增量，不回填现有业务行。
- 定向数据库测试 **19 passed**。PostgreSQL 隔离迁移/降级/重升级、重复种子、备份恢复、drift check 全通过；校验器确认配置 `esa25` 的 schema/revision 前后未变。
- 首轮隔离测试发现 SQLite 不支持该路径下直接添加 CHECK 约束；已将本 migration 收窄为 nullable 关联列/索引，不做 SQLite 表重建。状态转移和来源校验由后续 Repository 服务执行。
- 随后的 Phase 2 实施已补齐 Repository/API/Chat/Thread/Run/审批状态关联与 Vue 工单页；实施和限制见 [`Phase 2 Ticket 实施报告`](phase2_ticket_implementation_report.md)。当前仍没有持久数据库迁移、WSL/Compose、API Key 或外部模型操作。
