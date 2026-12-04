# Phase 1 收尾状态（待业务审核）

日期：2026-12-03

## 已核实

- 当前分支回归：使用 SQLite + Chroma，并关闭 Langfuse 与外部模型调用后，243 项 pytest 通过；前端 build 和 Compose 配置解析通过。Phase 4.10 GND-13 在当前工作树中有规则与回归覆盖。
- GND-01 到 GND-13 的 13 条回答属于已观察集合，参与过规则修改，不能称作盲测。已有来源检查和回归结果，但均不等价于语义正确率。
- 已整理 13 条问题、最新可用答复、检索文档和证据片段，供负责人逐条判断：[`GND_MANUAL_REVIEW_2026-12-03.md`](GND_MANUAL_REVIEW_2026-12-03.md)。10 条使用对应 after-fix 单例快照；GND-04/07/08 暂用 v2 已存档答复。
- 本次未调用 SiliconFlow 或 Qwen，未更改政策、Prompt、Ground Truth、业务代码或向量索引。

## Docker restart loop 根因

只读检查发现 `project2-support-agent-1` 已重启 234 次，容器创建于 2026-11-23。异常类型是 `RuntimeError`，调用栈到 `db.py::initialize_database`；容器自身的错误报告显示 Schema 3 高于它支持的版本 1。当前本地 `src/support_agent/db.py` 支持 Schema 3，持久 SQLite 只读检查为版本 3 且完整性正常。

从 Windows Docker CLI 构建当前工作区镜像时，再次在依赖安装阶段遇到 Docker RPC EOF，构建退出码 1。没有替换容器、重建数据库或执行迁移。修复方向是用当前兼容 Schema 3 的代码重建本地演示容器；执行方式需沿用用户指定且可用的 Docker 构建入口。

## 需要业务负责人完成

在审核清单中逐条标记 `通过`、`需要修改` 或 `需补充业务规则`。重点检查：政策主张是否有证据、有没有把通用时限说成实时状态、是否超出政策授权作承诺、遇到缺资料是否正确澄清/转人工。

Phase 0 首次未隔离的 pytest 曾连接 PG。疑似新增记录数量及未清理状态详见 [`V3_PHASE_0_AUDIT_2026-12-03.md`](../V3_PHASE_0_AUDIT_2026-12-03.md)。本报告不执行清理，也不自动进入后续 Phase。
