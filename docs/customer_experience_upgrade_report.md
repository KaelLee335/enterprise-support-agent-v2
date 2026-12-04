# 客服对话体验升级报告

日期：2026-11-30  
范围：当前本地源码、pytest 和 Vue 构建；未部署、未运行外部模型或外部 API。

## 业务能力审计

完整场景：授权范围内演示订单只读查询、模拟物流查询、政策 RAG 问答、MockShop 订单/物流读取。  
部分场景：退款转人工演示审批、售后资格检查、用户明确确认后的 MockShop `pending_demo` 申请、同一身份的有限多轮澄清。  
尚未支持：聊天内查询历史售后申请、真实退款/退换货执行、地址修改/取消、真实电商或承运商接入、可浏览的最近会话目录。

细分入口、表达样本、工具路径、证据来源和异常结果见 [`customer_scenario_catalog.md`](customer_scenario_catalog.md)。样本是产品/路由回归素材，不是 RAG Ground Truth，也未加入 OOS 集。

## 架构变化

```mermaid
sequenceDiagram
  participant UI as Vue 对话页
  participant API as FastAPI /chat
  participant CP as LangGraph Checkpoint
  participant Agent as 路由 / 查询 / RAG / 审批节点
  UI->>API: 首轮问题（可无 thread_id）
  API->>CP: 创建随机 Thread，保存用户与租户身份
  API->>Agent: 路由本轮原始问题
  Agent-->>API: 答复、业务数据、证据与节点事件
  API->>CP: 保存最多 20 轮的聊天 transcript
  API-->>UI: thread_id + 本轮真实结果
  UI->>API: 后续问题 + thread_id
  API->>CP: 读取 checkpoint 并校验 tenant_id/user_id
  API->>Agent: 清除上一轮结果字段，只续接已识别的澄清上下文
  API-->>UI: 续聊结果；刷新后 GET /chat/{thread_id} 恢复 transcript
```

- `/chat` 可选接受已存在 Thread；服务端只允许原 tenant/user 继续，未知或他人 Thread 统一返回 404。
- 每轮重新执行确定性路由；续接仅包括“上一轮要求补充、下一轮补上订单号”及政策回答明确询问补充信息的情况。普通新问题仍按当前文本重新识别。
- 每轮将上一轮的订单、政策证据、错误、审批字段显式清空，避免 LangGraph checkpoint 合并时把旧结果误带到新答复。
- 审批 pending Thread 拒绝继续聊天（409），必须走分配审批流程。
- Transcript 复用现有 LangGraph checkpoint，不新增数据库表/迁移；最多保留最近 20 个 user/assistant 消息对。每种 Demo 身份在浏览器保留一个最近 Thread ID，不提供会话列表。
- 这不是完整对话记忆：不会将全部历史塞给 LLM，也不做向量记忆或自动推断用户事实。只用必要上下文完成有限澄清。

## 前端与答复变化

- 首页快捷入口按订单与物流、退款与退货、商品质量、售后进度、复杂问题分组；样例采用口语表达，入口直接调用现有能力。
- 历史售后进度分类为说明态，按钮禁用，不伪装为已支持查询。
- 增加“新对话”，支持当前 Demo 身份会话恢复；其他身份访问同一 Thread 不会取到 transcript。
- 订单和物流答复调整为更自然的简短客服表达，同时保留只读/虚构数据边界。RAG Prompt 和已验证政策约束未改。
- 工具执行时间线、订单结果、证据原文、引用编号与检索距离继续来自服务端实际返回。Retriever 目前没有把政策 Metadata 返回给 Chat API，界面不造 Metadata；距离仍标为排序参考。

## 新增验证

- 普通口语订单、物流、质量问题路由。
- 明确澄清后补订单号，续接为正确订单查询。
- 同一身份恢复 transcript；异租户身份读取返回 404。
- 审批 pending Thread 不能通过 Chat 接口继续。
- 补充政策信息时沿用原问题；带“另外”等新主题提示时不拼接旧问题。
- 新增场景回归只在 `tests/test_agent.py` 与 `tests/test_api.py`，未改 OOS/45 条 RAG 评测文件。

## 验证记录

- 目标测试：69 passed。
- Vue production build：通过（Vite 6.4.6，40 modules）。
- Python compileall：通过。
- 全量 pytest：213 passed / 36.47s；相对前端改造基线 206 项增加 7 项对话与身份隔离测试。
- `git diff --check`：通过；仅有既存 CRLF 转换提示。
- 外部模型/API 调用：0；业务库、向量库、部署和 Git 历史未触碰。

## 限制与下一步

- 浏览器只恢复当前身份最后一个 Thread；没有最近会话列表、删除/命名/搜索、服务端 transcript 分页或多设备会话同步。
- 当前 Demo 认证映射不等于生产认证。业务写操作、真实退款、历史售后查询仍不支持。
- 多轮问题变更以确定性文本路由为准；复杂的订单+政策联合推理仍需专项设计和新的评估样本。
- 后续可由用户验收首页表达、会话恢复和多轮边界；如需要同步运行容器，再单独走既有部署流程。
