# Zammad 对标研究

审查日期：2026-11-30。范围：Ticket 模型、模型规格测试、官方 API/系统文档、仓库版本记录。没有安装或运行 Zammad。

## 项目定位与维护状态

Zammad 是成熟的开源 Helpdesk / 工单系统。它以 Ticket 为主轴组织客户、客服组、Owner、状态、优先级、Article、历史、标签、通知、SLA 升级和知识库。仓库采用 Ruby on Rails 与 Vue 客户端，附带大量 RSpec 测试和包/Docker/Kubernetes 安装文档。2026-11-30 仓库仍有当天的依赖与 workflow 修复提交；7.2.3 安全版于 2026-11-11 发布，容器包也持续更新。GitHub Releases 页面为空不等于没有产品版本：其版本通过 tag、官方发布公告和容器包发布。[仓库](https://github.com/zammad/zammad) · [官方系统文档](https://docs.zammad.org/en/latest/) · [7.2.3 官方发布说明](https://zammad.com/en/product/releases/7-2-3)

## 业务对象与流程

- `app/models/ticket.rb` 混入活动流、历史、标签、搜索、通知、任务栏、重开、升级、关闭时间和 Core Workflow 等行为。创建/更新有回调，工作流检查先于 transaction dispatcher；Ticket 强制要求 `group_id`。
- `spec/models/ticket_spec.rb` 组合共享规格验证历史、标签、Core Workflow、导入、升级、关闭、近期查看/关闭、XSS 清理等行为，表现出跨领域回归测试策略。
- 官方 REST API 文档包含 Ticket、User、Organization、Group 等对象；对象字段权限按上下文区分 `ticket.customer` 与 `ticket.agent`。Group API 用来管理客服处理池，文档还描述知识库权限、审计日志和 Lifecycle。
- 官方系统文档同时提供管理员手册、客服手册、安装/升级、API、审计和知识库章节；部署支持 Package、Docker、Kubernetes、源码，并明确 Elasticsearch、数据库、websocket 等依赖与容量规划。
- 7.2.3 安全公告列出访问控制、实时更新、AI 字段、邮件头和知识库权限等修复。这说明成熟工单系统的权限边界分布在 API、实时通知、搜索、导出和工作流，不会只靠页面按钮。

## 可借鉴与边界

值得借鉴：Ticket 有状态机与可检索历史；Group/Owner/Customer 分离；业务规则放在工作流/服务端；每一次状态变化都能审计；SLA/超时是 Ticket 的业务字段而非聊天文案；客户和 Agent 对字段/内容有不同权限；知识库权限与工单权限独立验证。

当前 V2 可先把模拟售后请求关联到 `SupportTicket`，补 Ticket 消息、负责人/组、状态历史和可查询 API。不要直接复制 Zammad 的动态对象系统、全量自动化规则、邮件/电话/WhatsApp 接入、Elasticsearch 搜索和庞大的管理员配置面板。

## 证据链接

- [Ticket 模型](https://github.com/zammad/zammad/blob/develop/app/models/ticket.rb)
- [Ticket 模型测试](https://github.com/zammad/zammad/blob/develop/spec/models/ticket_spec.rb)
- [Ticket API 与对象字段权限](https://docs.zammad.org/en/latest/api/object.html)
- [Group API](https://docs.zammad.org/en/latest/api/group.html)
- [系统文档目录：安装、API、审计、知识库与工作流](https://docs.zammad.org/en/latest/)
- [官方 7.2.3 安全发布](https://zammad.com/en/product/releases/7-2-3)

