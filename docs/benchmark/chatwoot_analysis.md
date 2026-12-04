# Chatwoot 对标研究

审查日期：2026-11-30。范围：GitHub 当前默认分支的仓库结构、Conversation/Message 模型、Conversation 模型测试、生产 Compose 文件、官方开发文档和发布记录。没有本地克隆或运行 Chatwoot；本报告是源码与文档审查，不是独立部署验收。

## 项目定位与维护状态

Chatwoot 是成熟的多渠道客服工作台：把网站聊天、邮件及社交渠道统一成 Inbox、Contact、Conversation、Message 和 Agent/Team 的协作流程。仓库有活跃的 Rails/Vue 代码、RSpec 与生产 Compose；开发文档列出 API、架构、测试和 Docker/Kubernetes/云部署路径。检查时最新 GitHub Release 为 v4.20.2（2026-11-28），包含持续的 API、Webhook、渠道、安全和性能更新，维护状态活跃。[仓库](https://github.com/chatwoot/chatwoot) · [Release](https://github.com/chatwoot/chatwoot/releases) · [开发文档](https://developers.chatwoot.com/introduction)

## 业务对象与核心实现

- `app/models/conversation.rb` 的 Conversation 归属于 `account`、`inbox`、`contact`、`contact_inbox`，可选关联人工 assignee、AI assignee、team、campaign；有 open/resolved/pending/snoozed 状态、priority、waiting/snooze/last-activity 时间和 SLA policy 关联。Message、participant、attachment、通知、CSAT、reporting event 都通过模型关系挂接。该模型的状态回调会清理等待状态、更新状态时间并发出事件。
- `app/models/message.rb` 将消息绑定 account/inbox/conversation 和 sender，处理消息事件、索引、附件、通知及 Webhook payload。Conversation 不只是聊天历史，而是围绕客户、渠道、指派、SLA 和运营事件的业务聚合。
- `spec/models/conversation_spec.rb` 验证关系、UUID、创建副作用和 Assignment/AutoAssignment 共享行为；测试体系是大仓库 RSpec，不是仅以演示脚本代替测试。
- `docker-compose.production.yaml` 将 Rails web、Sidekiq worker、PostgreSQL、Redis 分开运行并使用持久卷。官方文档另提供 Docker、Kubernetes、云和 Linux VM 部署说明。
- 官方开发入口按 Application/Platform/Client API 区分用途，另有架构、安全、Webhook 和集成文档。路由、授权与账户/Inbox scope 需要结合具体 API/controller 一并检查，不能只从模型关系推断访问权限。

## 可借鉴与不应照搬

值得借鉴：以 Conversation/Message/Contact 为中心的持久业务对象；客户与会话分离；团队/个人指派；明确状态、优先级、等待时间和 SLA；业务事件进入可观测/通知/自动化链路；前端围绕 Inbox 的待办与详情工作流；独立异步 worker 处理非请求内工作。

当前 V2 不应复制整个多渠道平台、复杂 Rails 单体、渠道接入、订阅/企业功能、全套 CSAT/报表或 Sidekiq 集群。先为现有售后流程补稳定的 Ticket/Message 生命周期与客服视图即可。公开仓库中 Captain、部分审计/自动化功能有不同产品版本边界，不能把全部能力都视为开源部署默认功能。

## 证据链接

- [Conversation 模型](https://github.com/chatwoot/chatwoot/blob/develop/app/models/conversation.rb)
- [Message 模型](https://github.com/chatwoot/chatwoot/blob/develop/app/models/message.rb)
- [Conversation 模型测试](https://github.com/chatwoot/chatwoot/blob/develop/spec/models/conversation_spec.rb)
- [生产 Compose](https://github.com/chatwoot/chatwoot/blob/develop/docker-compose.production.yaml)
- [开发者文档与部署/API入口](https://developers.chatwoot.com/introduction)
- [v4.20.2 发布记录](https://github.com/chatwoot/chatwoot/releases)

