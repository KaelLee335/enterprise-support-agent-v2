# Phase 1 — PostgreSQL 数据层实施记录

日期：2026-11-29

## 本轮交付

- 锁定 SQLAlchemy 2.x、Alembic、psycopg 3；建立 PostgreSQL Engine/Session、连接池设置、启动连接/版本检查。
- 18 个核心业务模型和 4 条增量 Alembic revision，覆盖租户/用户、客户/门店、订单/明细、工单/消息、审批/动作、运行记录、Webhook、售后与订单归属。
- 独立、幂等的虚构数据 seed，涵盖 MockShop 订单、外部店铺映射、客户授权和审批样本。不读取、不复制旧 SQLite/Chroma 数据。
- 保留 SQLite 默认后端；显式 `V25_ORDER_STORAGE_BACKEND=postgres` 时，数据库函数契约将成员/订单、Dashboard、审批、Agent Run、售后、Webhook 与 MockShop order authorization 分派至 PostgreSQL。LangGraph checkpoint 仍使用 SQLiteSaver。
- 新增 PostgreSQL 订单 Repository，在 SQL 查询里约束租户、客户归属、客服授权和审批分配；MockShop 外部店铺号映射到数据库内部 store ID 后才读写受 FK 约束的状态表。
- PostgreSQL CI job 覆盖迁移、schema drift、幂等 seed、授权、订单 API、审批、售后、Webhook 和 Agent Run。
- 独立 FastAPI/PostgreSQL route verifier 覆盖 Dashboard、订单/运行列表、审批列表/历史、MockShop 订单授权、售后提交/幂等重试/所有权读取、签名 Webhook/重复事件/事件读取。Adapter 使用本机合成响应替身，不依赖额外 MockShop 容器。

## 数据库迁移

实际隔离开发库：PostgreSQL 16.16，数据库 `esa25`。执行的 revision：

1. `d0f738cb2813` — 初始租户/业务模型。
2. `f88e98164e99` — membership/customer 角色绑定约束。
3. `db306614e3fe` — order ownership、售后、审批事件、日期与演示标记。
4. `f99b3eb5dc6d` — 补齐 approval task source 字段。

迁移期间 Alembic drift check 首次检出 `approval_tasks.source` 缺少 migration。没有回改已执行的 migration，而是新增 revision；再次检查结果为 `No new upgrade operations detected`。没有变更旧 SQLite/Chroma。

## 验证结果

- 两轮 seed 重复运行；PostgreSQL 验证脚本也连续运行两次通过。
- PG 权限检查：客户自有订单允许；跨租户、客户冒领他人订单、无授权客服拒绝；被授权客服允许。
- PG 售后：同幂等键返回原请求，状态更新与授权读取成功。
- PG Webhook：MockShop 外部店铺映射、事件重复幂等、不同 payload 的事件重放拒绝、外部编号读取状态成功。
- PG 审批：指定审批人可访问并作决定，其他审批人拒绝；重复决定不产生第二次状态改变。
- PG Agent Run：创建、更新、拥有者读取成功，跨租户读取拒绝，合成运行记录清理成功。
- FastAPI `/orders/1001`：拥有者 200，跨租户 404，无 token 401；额外 PG route smoke 覆盖 Dashboard、审批列表/历史、售后与 Webhook；认证和 checkpoint 使用临时 SQLite 文件，MockShop Adapter 使用合成响应替身。
- 全量 pytest：**163 passed**。`uv lock --check`、compileall、`git diff --check`、Compose config、Vue build 均通过。

## 迁移回滚演练异常与恢复

- 一次通过 `PGOPTIONS/search_path` 隔离 PostgreSQL migration cycle 的尝试没有正确隔离；开发库 `public` schema 被回滚到只剩 `alembic_version` 标记。检查确认该库此前仅含本阶段虚构演示数据，没有触碰旧 SQLite/Chroma。
- 已确认迁移标记失真后，在 `public` 重新从 `d0f738cb2813` 运行至 `f99b3eb5dc6d`，重载两轮虚构 seed，并再次通过 Alembic check、数据层 verifier、订单 API 和 FastAPI route verifier。验收脚本会清理专属售后/Webhook 临时记录。
- 随后尝试新建独立 PostgreSQL database 做回滚演练，新库连接时服务返回密码认证失败；临时数据库已在清理步骤删除。该尝试不作为 migration rollback 通过证据。
- 重新实施时改用 Docker 专用 PG 容器中的 POSTGRES 用户，在随机命名的隔离数据库运行；完整 upgrade→seed 两次→downgrade base→re-upgrade head→Alembic check→custom-format dump→删除并重建该临时库→pg_restore 全部通过。恢复后租户 seed 行数与备份前一致。
- 对配置中的 `esa25` 数据库只读比较 public 表清单与 Alembic revision，前后完全一致；临时数据库在 `finally` 清理。当前 `public` 没有被 downgrade，本次演练没有修改业务开发库、旧 SQLite 或 Chroma。之前的错误操作仍保留为事故记录。

## 尚未关闭的验收项

- FastAPI + PostgreSQL route verifier 现覆盖：Dashboard、订单/AgentRun 列表、审批列表/历史、审批决定与 LangGraph SQLite checkpoint resume、MockShop 授权、售后幂等/所有权、签名 Webhook。错误审批身份返回 404，重复决定返回 409，审批通过只产生 `approved_demo`，不执行退款。
- 隔离 PostgreSQL migration round-trip 和 custom backup restore 已通过；配置库 public schema 表清单和 Alembic revision 前后相同。
- GitHub Actions 尚未对当前未提交工作区运行，也没有 WSL 部署。需要提交/推送后才能取得远端 workflow 证据。
- SQLite→PostgreSQL 数据导入不属于此阶段；需单独只读盘点、dry-run、备份方案及用户批准。

## 保持不变的边界

- SQLite 仍是默认与现存回退数据源，Chroma 不变；不触碰本地 SQLite 备份。
- 不切换 WSL Compose 演示栈，不提交或推送。
- 不将合成演示 token 描述为真实身份认证。
