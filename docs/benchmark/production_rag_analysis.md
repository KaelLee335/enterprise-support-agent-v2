# Production RAG Assistant 对标研究

审查日期：2026-11-30。目标仓库：[`ictup/production-rag-assistant`](https://github.com/ictup/production-rag-assistant)。检查根目录模块、README、CI、v0.1.0 发布材料、开发范围；没有运行或独立审计 600+ 测试。

## 仓库验证与状态

仓库存在，根目录有 `backend/`、`ingestion/`、`evals/`、`monitoring/`、`docs/` 和 GitHub Actions；公开页显示 118 个提交，最近可见提交在 2026-05-28。仓库有 `v0.1.0`，发布说明日期 2026-05-20。由此可判断它比三提交小型 Agent 仓库有更完整的工程结构和发布门禁，但截至审查日最近可见提交约半年，不能只因 README 使用“production-ready”判断为持续活跃或生产运行系统。[仓库](https://github.com/ictup/production-rag-assistant) · [Release v0.1.0](https://github.com/ictup/production-rag-assistant/blob/main/docs/releases/v0.1.0.md) · [提交记录](https://github.com/ictup/production-rag-assistant/commits/main)

## RAG 设计与工程化

README 和发布说明列出 FastAPI + PostgreSQL/pgvector、Alembic、workspace 隔离、Markdown ingestion/chunking/content hash、dense + sparse retrieval、RRF、query rewrite、reranking、metadata filter、citation/refusal guard、fake/OpenAI-compatible providers、evaluation gate、Prometheus/structured logs、async export worker、导出任务状态、agent approval persistence 和 minimal UI。配置为 Fake provider 时，CI 不需要外部付费模型；CI 启用 pgvector PostgreSQL service、执行 locked dependency install 和 backend checks。这是评估/发布的合理设计：离线质量门禁先稳定运行，真模型测量则分开。

需要保留审查边界：README 自述“600+ tests”、deterministic eval 和 production readiness 是维护者声明；本轮没有跑完整测试，也没有测真实 provider 或并发性能。版本说明中的 “release gate validated” 不能推导出独立安全审计、真实数据、生产 SLA 或外部用户量。

## 借鉴建议

适合 V2 的小范围借鉴：RAG 数据源版本/哈希；hybrid dense+sparse 在真实公开语料上做对照后再决定；workspace/tenant filter 在 SQL 层执行；fake provider 让 CI 可复现；离线 evaluation gate 和可读 Bad Case；导入/导出任务显式状态和健康/metrics。当前已有 pgvector 实验，不应因此立即搬入 RRF、reranker、async export 或完整 workspace API。先用已审核公开集测清当前 dense baseline 的漏召回和错误召回。

## 证据链接

- [README、架构与实现声明](https://github.com/ictup/production-rag-assistant/blob/main/README.md)
- [CI workflow（PostgreSQL/pgvector、fake providers、locked dependencies）](https://github.com/ictup/production-rag-assistant/blob/main/.github/workflows/ci.yml)
- [v0.1.0 release 说明](https://github.com/ictup/production-rag-assistant/blob/main/docs/releases/v0.1.0.md)
- [Docker Compose 与依赖锁文件](https://github.com/ictup/production-rag-assistant)
- [提交记录](https://github.com/ictup/production-rag-assistant/commits/main)

