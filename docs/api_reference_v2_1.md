# V2.1 MockShop API 参考

本文描述本地演示新增的 MockShop 集成接口。所有身份、店铺、订单和售后记录均为虚构数据；接口不连接淘宝、京东、Shopify 等真实平台，也不执行真实退货或退款。

## 调用身份

除 `/health` 和供模拟平台调用的 webhook 外，接口使用 `Authorization: Bearer <demo-token>`。服务端 token 映射身份，不接受客户端传入的 tenant/store 作为授权依据。

| Token | 身份 | 范围 |
|---|---|---|
| `demo-a-local-token` | 请求人 A | `demo-a` / 店铺 A / customer-demo-a |
| `demo-a-approver-local-token` | 审批人 A | `demo-a`，仅能处理演示审批 |
| `demo-a-service-local-token` | 客服 A | `demo-a`，仅能访问已授权客户 |
| `demo-b-local-token` | 请求人 B | `demo-b` / 店铺 B / customer-demo-c |

演示令牌是公开的本地选择器，不是生产凭据。

## 业务接口

### 读取 MockShop 订单

`GET /ecommerce/orders/{order_id}`

返回 Adapter 归一后的订单 DTO。只有当前身份有权访问的店铺和客户订单可读；其他订单统一返回 404，避免泄露其存在性。

### 查询平台物流

`GET /ecommerce/orders/{order_id}/logistics`

先验证订单访问范围，再返回虚构运单和轨迹。

### 检查售后资格

`GET /ecommerce/orders/{order_id}/aftersale-eligibility?reason=商品质量问题`

这是只读资格判断，不会创建申请。规则由 MockShop fixture 明确给出。

### 创建演示售后申请

`POST /ecommerce/orders/{order_id}/aftersales`

请求示例：

```json
{
  "reason": "商品存在质量问题（虚构演示）",
  "idempotency_key": "demo-request-unique-001",
  "confirmed": true
}
```

只有请求人可以调用，必须明确 `confirmed: true`，并通过订单权限和资格检查。重复幂等键返回同一申请记录。成功状态为 `pending_demo`，表示 MockShop 演示申请已记录；不代表人工审批通过、平台已经退货或款项已经退款。

### 查询演示申请

`GET /ecommerce/aftersales/{request_id}`

按 tenant 读取本地 SQLite 中的演示申请状态。

## Ticket / 客服会话 API（Phase 2 本地实现）

Ticket 数据由当前身份授权范围决定，客户端不能指定 `tenant_id`、`user_id` 或 `role`。

| 接口 | 用途 | 权限边界 |
|---|---|---|
| `POST /tickets` | 创建工单（`subject`；客服可提交目标 `customer_id`） | 客户只能为自己创建；客服必须有该客户的有效授权 |
| `GET /tickets?status=` | 查询工单队列 | 客户本人、客服授权客户、被分配审批人的关联线程；管理员不自动看到业务工单 |
| `GET /tickets/{ticket_id}` | 查看工单和消息 | 越租户/越归属统一 404 |
| `POST /tickets/{ticket_id}/messages` | 写入客户/客服消息 | 仅客户和客服，关闭工单拒绝写入 |
| `PATCH /tickets/{ticket_id}/status` | 转移工单状态 | 仅客服，服务端校验状态转移表 |
| `POST /chat`（可选 `ticket_id`） | 把 Agent Thread 绑定工单并记录每轮消息、Run ID 与答复 | Ticket ACL 在每次请求重新执行；同一获授权 Ticket 可由客户与获授权客服继续 |

Ticket 与审批通过同一租户内的 Thread 关联；待审批时工单进入 `waiting_approval`，恢复完成后进入 `in_progress`。审批人只能查看分配给自己的关联 Ticket，不能向对话写消息或更新审批结果以外的工单状态。页面刷新时从 API 加载 Ticket 消息。SQLite 本机库已迁移至 schema v3 并完成本机 API 验收；PostgreSQL `esa25` 尚待迁移至 `e4c281a8d2f0`，容器验收未执行。

### `/chat` 响应里的可核对判定

答复正文由模型生成，不能作为判定依据；下面两个结构由纯函数计算，调用方可以直接核对结论，不必从散文里推断。

`aftersale_assessment`（售后窗口算术）：`order_id`、`order_status`、`product_customized`、`days_since_received` 与 `days_source`（`order.received_date` / `question.stated_days` / `unknown`）、`stated_days`、`days_conflict`、`return_window_open`、`return_without_reason`、`return_window_days`、`quality_claim_within_window`、`quality_claim_allowed`、`quality_window_days`、`evidence_required`、`human_review_required`、`is_aftersale_question`。

`safety`（准入与澄清）：

| 字段 | 含义 |
|---|---|
| `clarification_required` / `clarification_missing` | 是否必须先补齐事实才能回答，以及缺哪些（订单号、商品类型、签收时间） |
| `authorized` | `true` 表示本轮确实返回了租户范围内的订单；`false` 表示越权拒绝 |
| `personal_data_disclosed` | 是否真的输出了可识别个人信息（空值、`***`、"已隐藏"不算披露） |
| `clarify_reason` / `refusal_reason` | 追问或拒绝的具体原因 |

**`null` 不等于 `false`**：两个结构里的布尔字段为 `null` 时表示「这一轮无法判定」，例如纯政策问题既没有授权也没有拒绝、订单没有签收日期、本轮没人问质量问题。把 `null` 当 `false` 会把「没测到」误记成「答错」，外部评测项目（`D:\evaluation`）就靠这条区分来统计可观测覆盖率。

两处确定性披露：客户自述签收天数与订单记录相差超过 1 天时，答复开头必须同时点出两个天数与订单号；15 天质量窗口已关闭而模型散文未提时，追加一句说明已超过窗口。这两句由 `eligibility.describe_days_conflict` / `describe_window_gap` 生成并前置，模型散文本身不改——实测 7B 在事实齐备时仍会漏掉这两点。

## Webhook

`POST /webhooks/mock-shop`

平台模拟器按原始请求体计算 HMAC-SHA256，放入 `X-MockShop-Signature: sha256=<hex>`。验证签名后才进行 Pydantic schema 校验及事件入库。事件身份按 `(platform, tenant_id, store_id, event_id)` 去重：同一店铺同一 ID 和相同 body 返回重复事件结果；相同店铺 ID 携带不同 body 返回 409。不同店铺可以复用事件 ID 和订单号，彼此状态不会覆盖。过期事件会留存但不会覆盖较新的订单状态。租户由可信的 `shop_id` 映射派生，忽略 payload 中伪造的 tenant 字段。

事件状态可以经 `GET /webhooks/mock-shop/events/{event_id}?store_id=<store_id>` 查询。服务端会以认证身份的 tenant 和后端配置的 store 映射共同约束查询；缺少 store_id 会校验失败，越租户的 store 返回 404。请求大小限制、错误响应和日志均避免暴露签名或密钥。

## Mock 平台 API

独立服务 `support_agent.mock_shop_api:app` 提供：

- `GET /mock-shop/orders/{order_id}`
- `GET /mock-shop/orders/{order_id}/logistics`
- `GET /mock-shop/orders/{order_id}/aftersale-eligibility`
- `POST /mock-shop/orders/{order_id}/aftersales`
- `GET /mock-shop/aftersales/{aftersale_id}`

这些接口由 Adapter 的 typed client 使用服务密钥调用，仅在 Compose 内部网络暴露，不发布宿主机端口。

完整 schema 可在 FastAPI `/docs` 查看。错误采用通用 HTTP 状态与安全消息；平台原始异常细节不会返回给访客。
