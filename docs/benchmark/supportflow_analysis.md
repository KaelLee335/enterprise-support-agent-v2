# SupportFlow AI 对标研究

审查日期：2026-11-30。目标仓库：[`12kaddy/supportflow-ai`](https://github.com/12kaddy/supportflow-ai)。只检查公开源码、项目自述、架构指南与工作流文档；没有安装运行，也没有把项目文档中的测试命令当作已通过的结果。

## 验证与成熟度判断

仓库真实存在，公开默认分支有 3 个提交，集中在 2026-10-18（最后提交为 `doc`）；仓库页列有 `app/`、`tests/`、Alembic、前端、Docker Compose、CI 及多个选配 Compose 文件。项目有细致的自述与实现边界，但公开提交历史很短，不能等同长期维护或经过生产规模验证。它适合作为可读的业务闭环样例，不能仅凭“Agentic/production”类介绍评为成熟产品。[提交记录](https://github.com/12kaddy/supportflow-ai/commits/main) · [README](https://github.com/12kaddy/supportflow-ai/blob/main/README.md)

## 架构和业务执行

项目自述架构是 FastAPI + Pydantic、LangGraph、LangChain、SQLAlchemy async、PostgreSQL、Alembic、PG checkpointer、Chroma + Sentence Transformers + BM25、Streamlit、pytest 和 Docker Compose。主业务是“客户报告订单已送达但未收到”：身份验证和订单所有权 → 采集订单/物流证据 → 确定性规则形成 proposal → 管理员审核 → 单独执行模拟退款 → 邮件状态通知。文档明确区分 Proposal、Approval、Execution；退款是模拟记录，不移动真实资金。

项目边界值得重点学习：LLM 可查询客户拥有的数据、查政策和开/读本人案件；不允许 LLM 审批或执行退款。确定性服务重新检查订单状态、证据、政策版本和退款金额；交易、订单锁、唯一约束保护并发/重复执行；审核决策与执行分开；通知通过可重试 outbox，但文档诚实说明至少一次投递可能重复。

## 测试、部署及不足

仓库包含离线 pytest、可选 `pytest --postgres`、Ruff、政策/Agent/retrieval evaluation 命令；文档称部分 live-model 评估使用内存工具与新 graph，不写真实案件或转账。Docker Compose 配置数据库和可选邮件、身份、观察服务。该报告没有执行这些命令，故不报告通过率。

可借鉴：事务边界、订单锁、幂等约束、proposal-review-execute 分离、带版本的证据快照、审计历史、授权工具；尤其是“模型提出建议，应用层校验与执行”。不应直接照搬未经本机审计的复杂语音、Keycloak、Phoenix、MCP 集成或全套邮箱基础设施；项目自己的文档说明这仍是 modular monolith/demo，不是完整生产客服系统。

## 证据链接

- [完整架构与边界说明](https://github.com/12kaddy/supportflow-ai/blob/main/SUPPORTFLOW_COMPLETE_GUIDE.md)
- [业务决策记录](https://github.com/12kaddy/supportflow-ai/blob/main/DECISIONS.md)
- [案件审核与执行工作流](https://github.com/12kaddy/supportflow-ai/blob/main/docs/workflows.md)
- [README、Docker 和本地启动说明](https://github.com/12kaddy/supportflow-ai/blob/main/README.md)
- [公开提交记录](https://github.com/12kaddy/supportflow-ai/commits/main)

