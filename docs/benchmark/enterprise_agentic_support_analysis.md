# Enterprise Agentic Support 对标研究

审查日期：2026-11-30。目标仓库：[`Byusa/Enterprise-Agentic-Support`](https://github.com/Byusa/Enterprise-Agentic-Support)。检查 README、LangGraph graph/state、工具、模型、Repository、PostgreSQL 和测试目录。没有运行项目。

## 仓库验证与当前真实范围

仓库真实存在，但当前公开页仅显示 10 个提交，最新提交在 2026-09-18；根目录主要为 `app/`、`tests/`、README、`requirements.txt` 和单份 Compose。README 列出 MCP、RAG、HITL、guardrails、evaluation 等目标，但其“Current Architecture”实际仍描述意图分类 → LangGraph State → Customer Lookup → PostgreSQL Transaction Lookup → END。目标架构图不能当成已实现功能。[仓库及目录](https://github.com/Byusa/Enterprise-Agentic-Support) · [提交记录](https://github.com/Byusa/Enterprise-Agentic-Support/commits/main)

## 源码观察

- `app/graph.py` 有 intent 分类、LLM ToolNode、`extract_data`、确定性 resolution、`await_approval` 与 finalize 节点；`await_approval_node` 只写 `status="awaiting_approval"`，未见 LangGraph `interrupt`/checkpoint 恢复或真实审批 API。因此它不是完整人工审批闭环。
- `app/tools.py` 暴露 `lookup_customer(customer_id)` 和 `lookup_transactions(customer_id)` 两个 LangChain 工具；`app/repositories.py` 按传入 customer_id 查询，没有在 Repository 中以可信认证主体约束 customer_id。作为教学骨架可说明 Tool 调用，但不能直接借用其客户权限设计。
- `app/reasoning.py` 用结构化 `ResolutionDecision` 给出下一动作，并写明退款超过 $100 需要人工审批；但是光有 Prompt/schema 约束并不能替代后端审批状态、事务、幂等和执行授权。
- `app/database.py` 使用 SQLAlchemy engine、PostgreSQL URL 和 session dependency；模型包括 Customer / Transaction。提交中有 `app/`、`tests/` 与 `docker-compose.yml`，但没有从当前已检查的源码证据看到完整的 ticket、审计、幂等退款、租户授权、MCP Server 或 RAG 检索业务。

## 借鉴价值

可以参考小型 LangGraph State/Node/conditional edge、工具描述与 Pydantic structured output 的入门结构。项目名和 README 目标不能证明其提供成熟执行保障。当前 V2 在多租户 SQL 权限、任务分配、状态持久化、恢复、售后幂等和测试边界上有更多可验证实现。不要将其声称的 MCP/RAG/HITL 架构图当成代码事实。

## 证据链接

- [README 和当前/规划架构](https://github.com/Byusa/Enterprise-Agentic-Support/blob/main/README.md)
- [LangGraph graph](https://github.com/Byusa/Enterprise-Agentic-Support/blob/main/app/graph.py)
- [State](https://github.com/Byusa/Enterprise-Agentic-Support/blob/main/app/state.py)
- [LLM 工具](https://github.com/Byusa/Enterprise-Agentic-Support/blob/main/app/tools.py)
- [Repository 查询](https://github.com/Byusa/Enterprise-Agentic-Support/blob/main/app/repositories.py)
- [Resolution 判断](https://github.com/Byusa/Enterprise-Agentic-Support/blob/main/app/reasoning.py)
- [提交记录](https://github.com/Byusa/Enterprise-Agentic-Support/commits/main)

