# Phase 2 范围定义：票据运营闭环（2026-12-04）

## 一句话

Phase 2 不是「把 V1 数据搬过来」——`docs/phase2_v1_inventory.md` 已经证明没有可搬的行。Phase 2 是让票据这条业务线在 V2 里真正跑起来：**有数据、能回流、有指标**。三个悬着的决策下面各自给定论，并写明为什么。

## 决策 1：票据数据来源 —— 合成语料 + 幂等导入，不接外部平台

**现状**：`support_tickets` 0 行、`ticket_messages` 0 行。Phase 1 做的票据队列、详情页、Thread/Run 关联没有任何一行数据验证过，工作台永远是空态。

**定论**：仓库内维护一份虚构语料 `data/tickets/demo_tickets.jsonl`，从既有虚构租户/客户/订单派生，配 `scripts/import_tickets.py` 导入：

- 默认 **dry-run**，只有 `--apply` 才写库。
- 幂等键 `(tenant_id, ticket_id)`：已存在且字段一致 → 计入 `skipped_present`；已存在但内容不同 → 计入 `conflicts`，**不覆盖**（覆盖等于让导入悄悄改历史）。
- 逐条校验：租户存在、客户存在且属同一租户且 `is_active`、订单号若给出必须在同一租户、状态与优先级在枚举内、消息 `sender_role` 合法、语料内 `ticket_id` 不重复。
- 退出码：有 `rejected` 或 `conflicts` 时非 0，便于脚本判断。

**不接真实平台的理由**：淘宝/京东/Shopify/Zendesk 接入需要真实凭据、店铺与租户映射、数据合规评审，全部是对外动作，超出本机演示边界。语料因此必须一眼看出是虚构（名称、商品、金额都带 Fictional/演示 字样）。

**验收标准**：空库 apply 导入 N 条 → 再 apply 一次 `inserted=0 / skipped=N` → dry-run 不改库 → 坏行（跨租户客户、未知订单、非法状态、重复 id）逐条进 `rejected` 且退出码非 0。

## 决策 2：真实租户接入 —— 不做，写成 Phase 3 的入口条件

现在只有 4 个固定 demo token 映射的身份，租户由 token 派生，没有租户创建、成员管理、SSO。

接真实租户 = 身份源（OIDC/SAML，或至少邀请制账号）+ 租户 provisioning + 跨租户隔离回归 + 合规（PII 存储位置、留存期、审计出口）。这是独立的一大块能力，不是 Phase 2 的增量；硬塞进来会让「票据闭环」这条主线停摆。

**定论**：Phase 2 继续用固定演示身份。Phase 3 的入口条件写死两条：身份源选谁（决定 token 校验怎么写）、谁有权创建租户（决定 provisioning 是 API 还是运维脚本）。这两条不定，接了也是假的多租户。

## 决策 3：V1 前端 —— 冻结为只读参考，V2 工作台是唯一开发目标

V1 的业务数据已经就地迁移进 v3 库，V1 前端没有独立数据源；继续双线维护只会产生两套 UI 口径与两套验收标准。

**定论**：V1 前端不再做功能开发，文档标注 legacy；若仍需保留演示能力，只允许只读。V2 工作台（`frontend/`）是唯一开发目标，新增页面与指标都只在这里落地。

## 交付项

| 项 | 内容 | 状态 |
|---|---|---|
| P2.1 | 票据语料 + 幂等导入 CLI（`data/tickets/demo_tickets.jsonl`、`scripts/import_tickets.py`） | **完成**（2026-12-04，8 条语料已导入演示库） |
| P2.2 | 票据运营指标（只读聚合：按状态分布、未结时长、首响时长）+ 工作台卡片 | **完成**（2026-12-04，`GET /tickets/metrics` + 工单页四张卡片，11 项测试） |
| P2.3 | 票据与 Agent Run 的关联可见性（`ticket_messages.run_id` 已有，缺的是展示与核对口径） | **完成**（2026-12-04，`GET /tickets/{ticket_id}/runs` 四态判定 + 三个核对布尔，15 项测试，工作台按消息显示徽标） |

### P2.1 操作说明（给下一次动这个库的人）

```bash
# 校验（默认 dry-run，不写库）
.venv/Scripts/python.exe scripts/import_tickets.py --database D:/project_2/data/support_agent.db

# 写入
.venv/Scripts/python.exe scripts/import_tickets.py --database D:/project_2/data/support_agent.db --apply
```

两个容易踩的点：

- **宿主 `.env` 指向 PostgreSQL**（本机 V2.5 验证用），所以省略 `--database` 时 CLI 会拒绝执行——它没有 SQLite 文件可写。容器内的 support-agent 是 SQLite（`compose.yaml` 固定 `V25_ORDER_STORAGE_BACKEND=sqlite`），与 `data/support_agent.db` 是同一个文件（bind mount），所以导入后工作台立即可见。
- **宿主进程里的 `db.list_support_tickets` 会跟着 `.env` 走 PG**，核对 SQLite 数据时要显式 `V25_ORDER_STORAGE_BACKEND=sqlite DATABASE_URL=`，否则查到的是 PG 库里的另一批行——本地核对时踩过一次，看到 11 条无关票据。
- 导入前的备份：`data/support_agent.db.pre-tickets-20261204`（8 条票据是新追加的，回滚只需删这 8 个 `ticket_id`）。

P2.2 的指标口径先说清楚，避免实现时各算各的：

- **状态分布**：按 `support_tickets.status` 计数，只统计当前身份可见范围。
- **未结时长**：`now - created_at`，只对 `open` / `in_progress` / `waiting_customer` / `waiting_approval` 计算；`resolved` / `closed` 不计。
- **首响时长**：客户首条消息 → 该票据上第一条 `sender_role in ('service','agent')` 消息；没有回应的票据不计入均值，单独计数。

## 明确不做

- 真实平台接入、真实退款/工单写操作（仍走人工审批）。
- 多租户自助注册、SSO。
- 票据全文检索（等有真实语料再谈，虚构语料的检索指标没有意义）。
- 修改 `data/support_agent.db` 的历史行（导入只追加）。

## 与 Phase 1 的关系

Phase 1 = 数据层 + 工作台骨架（已验收，见 `docs/phase1_acceptance.md`）。Phase 2 = 让骨架里有业务流量，并把「这条业务线健康吗」变成可算的数字。
