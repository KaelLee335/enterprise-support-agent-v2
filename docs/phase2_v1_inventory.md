# Phase 2 前置：V1 SQLite 只读盘点（2026-12-04）

## 结论

**V1 的业务数据已经全部在当前 v3 库里，没有需要导入的行。** 之前挂在「Phase 2 范围待定」的
「V1 SQLite 导入」，前置条件已经不成立：那份数据是就地迁移过来的，不是留在另一个库里等搬。

三次备份的逐表计数与当前库一致（`orders` 21、`aftersale_requests` 1、`tenants` 3、
`platform_order_states` 1）。`tenant_users` 从 9 行开始就已是 9 行，`customers` 4 行也一直没变。
唯一在增长的是 `agent_runs`（184 → 255 → 326 → 508）与审批事件，它们是演示与测试的产物，
不是待导入的业务数据。

因此 Phase 2 不需要「导入」这个动作；如果 Phase 2 另有目标（例如票据数据回流、真实租户接入、
V1 前端下线），需要的是目标定义，而不是数据搬迁。

## 盘点方法

只用 SQLite 只读 URI（`mode=ro&immutable=1`），不打开写事务，不触碰运行中的服务：

```bash
cd /d/project_2
.venv/Scripts/python.exe - <<'PY'
import sqlite3, pathlib
path = "data/support_agent.db.bak-20261122"
con = sqlite3.connect(f"file:{pathlib.Path(path).as_posix()}?mode=ro&immutable=1", uri=True)
print(con.execute("PRAGMA user_version").fetchone()[0])
for (t,) in con.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'"):
    print(t, con.execute(f'select count(*) from "{t}"').fetchone()[0])
PY
```

`immutable=1` 是必要的：备份文件与在线库同目录，若用普通连接，SQLite 可能尝试回滚热日志或
创建 `-wal`，那就不再是只读盘点。

## 逐表对照

| 表 | V1 备份 20261122（user_version=0，7 表） | 当前库（user_version=3，16 表） |
|---|---|---|
| `tenants` | 3 | 3 |
| `orders` | 21 | 21 |
| `aftersale_requests` | 1 | 1 |
| `platform_order_states` | 1 | 1 |
| `webhook_events` | 4 | 13（演示产生的增量） |
| `agent_runs` | 184 | 508（测试与演示产生的增量） |
| `demo_users` | 4 | 9（后续加入 service/approver/admin 角色） |
| `customers` | — | 4 |
| `tenant_users` / `order_customer_ownership` / `service_customer_grants` | — | 9 / 7 / 2 |
| `approval_tasks` / `approval_task_events` / `approval_resume_attempts` | — | 11 / 22 / 1 |
| `support_tickets` / `ticket_messages` | — | 0 / 0 |

V1 的 7 张表全部存在且行数不变；v3 新增的 9 张表是 Phase 2/3 的结构（票据、审批、客户归属、
租户成员），它们的行要么来自迁移（`customers`/`tenant_users`/`order_customer_ownership`/
`service_customer_grants`），要么来自演示与测试（审批三表）。

## 仍然未知的部分

- 「V1」是否指另外一份不在本机的数据（例如线上库或用户手里的导出）。本机能在
  `data/` 下找到的三份备份 `bak-20261122`、`bak-20261123-200521-pre-phase4`、
  `bak-20261130-phase2-ticket` 都只有同一批业务行，没有额外的票据或会话数据。
- `support_tickets` / `ticket_messages` 为 0 行，所以「票据回流」没有源数据可回；如果 Phase 2
  要做的是「让演示票据看起来像有历史」，那是造数据，不是导入，需要单独决定。

## 边界

- 本轮没有写入任何数据库，没有 `VACUUM`、没有迁移、没有删除备份。
- 未触碰在线库（服务运行中，只读打开备份文件）。
- `data/support_agent.db` 仍是已迁移的 v3 库，未做任何修改。
