# V2.5 Phase 2 — pgvector 政策检索实施计划

日期：2026-11-29  
状态：本地代码和离线验证完成；等待真实 Embedding 外发授权与真实 PG 索引验证。GitHub 推送/Actions 按用户要求延后至电商数据链路跑通。

## 当前基线

- 权威政策来源：`data/policies/*.md`，共 12 份；其中 `RET-01`、`QUA-01` 是 V2 规则来源，保持原文不变。
- 当前 Chroma：collection `support_agent_policies_13de830c7c0d`，12 个政策 chunk。本阶段只读使用，不复制内部文件、不修改、不清除。
- 开发评估集：`data/evaluation/v1_eval_cases.json`，45 条。只作既有开发集对照，不称为盲测；OOS 数据保持隔离。
- 现有切块：`RAG_CHUNK_SIZE=400`、`RAG_CHUNK_OVERLAP=0`；保留当前规则。
- 当前模型：`BAAI/bge-large-zh-v1.5`，目标 1024 维。该模型和维度读取项目 `.env`，本阶段不擅自切换到另一个 1024 维模型。
- 专用 PG：当前已启用 pgvector 0.8.7。本阶段只对 `esa25` 增量新增知识表，不触碰 SQLite/Chroma。

## 架构

```text
data/policies/*.md (权威来源)
        │
        ├─加载元数据、版本与 SHA-256
        ├─使用当前 400/0 splitter
        ├─Embedding(1024) ── 外部调用前单独确认
        ▼
PostgreSQL
  knowledge_documents (来源、版本、范围、内容哈希、模型)
  knowledge_chunks (chunk 原文、序号、hash、vector(1024))
        │ SQL filter: public OR 当前 tenant
        │ 精确 cosine Top-K；暂不建 HNSW/IVFFlat
        ▼
PgVectorPolicyStore ──┐
                      ├─ RetrievedPolicy ── 现有答案约束/引用校验/拒答
ChromaPolicyStore ────┘
```

## 数据与切换边界

- PG 中的文件版本不可变；修改政策时新建 content hash 版本并只切换 active 标记，保留旧版本。
- 公共政策使用 `tenant_id IS NULL`；租户专属资料只在 SQL 过滤 `(tenant_id IS NULL OR tenant_id = caller_tenant)` 后返回。
- 每个文档版本记录 source id、版本、来源路径、标题、content hash、chunker 配置、Embedding 模型和维数。每个 Chunk 保存原文与 chunk hash。
- 使用现有 `RetrievedPolicy` 作为两种后端的共同接口；`distance` 明确是后端距离值，不解释为概率。pgvector 初期用精确 Top-K，等对照报告完成再考虑 ANN。
- 新增 `V25_RAG_STORAGE_BACKEND=chroma|pgvector`，默认 `chroma`。本阶段对照通过并经用户验收后，才考虑在本地演示切到 PG；旧 Chroma 保留回退。
- SQL 订单/MockShop/审批数据不迁到知识表；不把 SQLite 客户数据、聊天数据写入向量库。

## 实施任务

1. 锁定 `pgvector` Python 依赖；新增知识文档/Chunk 模型与 Alembic 增量迁移，迁移只新增表与 `vector` extension check。
2. 建立幂等政策索引器：默认 dry-run；验证输入非空、chunk 数量/维度、模型名和来源哈希；只新增或更新版本，不硬删除历史版本。
3. 建立 PG Retriever，按模型、active 状态、公共/当前租户 scope 过滤；复用现有 evidence DTO、Top-K、查询改写和答案保护。
4. 在 `tests/` 增加 mock Embedding 的 schema、维度、幂等、历史版本、租户过滤、排序和错误降级测试。
5. 对既有 45-case 开发集分别运行 Chroma 与 pgvector；对比 Hit@4、Macro Recall@4、MRR、过滤正确性及来源/正文。保留原始结果与新结果，分别报告，不与 OOS 合并。
6. 真实索引会把 12 份 `data/policies/*.md` 文本发送到 `.env` 配置的 SiliconFlow Embedding API，随后评估会发送 45 条开发问题。发送前先向用户说明并取得授权；未获授权时只跑 Mock/离线测试，不冒充真实结果。
7. 真实索引和对照完成后，汇报 Bad Case、恢复方式与建议；等待用户验收，验收前保持 Chroma 默认和回退。

## 本地实施记录（2026-11-29）

- 新增 `KnowledgeDocument` 与 `KnowledgeChunk` SQLAlchemy 模型；PG 向量列固定 1024 维，SQLite 仅为测试编译为 JSON。
- 新增 Alembic revision `a82051f36e91`，在 PostgreSQL 中 `CREATE EXTENSION IF NOT EXISTS vector` 并只新增两张知识表及索引；临时 SQLite 完整 upgrade/check/downgrade/re-upgrade 通过。
- 新增 `PgVectorPolicyStore`，PG 使用 SQL cosine distance、活动版本与 public/tenant 范围过滤；检索结果适配原 `RetrievedPolicy`。Chroma 默认完全不变，可通过 `V25_RAG_STORAGE_BACKEND=pgvector` 显式切换。
- 新增 `scripts/index_pgvector_policies.py`。默认 dry-run；写入要求 `--apply --confirm-external-embedding`，会将政策文本发送到配置的 Embedding 服务。
- 新增 `scripts/compare_policy_retrievers.py`：只评估原 45 条开发集里有 evidence 标签的 36 条问题，先生成一次查询向量并让 Chroma/PG 共用，避免对比不公平；结果明确标记为已观察开发集，不是盲测。
- 新增 7 项 pgvector store 单测；与既有 persistence 定向测试合计 13 passed。最终全量 pytest **170 passed / 31.40s**，compileall、`uv lock --check --offline`、`git diff --check` 通过。
- 专用开发库 `esa25` 原版本为 `f99b3eb5dc6d`；使用 `D:\AI-Tools\esa25-env\README.md` 中的本机开发连接信息，仅对该库执行增量 `alembic upgrade head`。PG 16 上 revision 到 `a82051f36e91`，`alembic check` 无 drift；向量列类型确认为 `vector`，两张知识表已建立。
- 用 Fake Embedding 在 PG 空知识库上运行只读 Top-K 查询，SQL 成功且返回空结果。迁移只新增表/索引，没有写政策文档或向量，也没有触及 SQLite/Chroma。实际 Embedding 和检索质量评估仍未执行。
- 幂等回归另覆盖“旧版本→新版本→重新激活已有旧版本”；旧 Chunk 保留，只切换 active，不重复 Embedding。
- `.github/workflows/tests.yml` 已将 Postgres CI 镜像改为 `pgvector/pgvector:pg16`，但该工作流尚未运行；按用户要求等待电商链路完成后统一推送。

## 验收口径

- 空开发库 migration 可升级；重复索引同一 source/model 不重复产生 chunk；旧版本可追溯。
- 1024 维校验失败时拒绝写入；检索向量模型必须匹配存储模型。
- public + 当前租户资料可召回；其他租户资料不可被查询。
- PG 检索返回来源、标题、正文、Top-K 排名与 cosine distance；空召回、连接错误与维度错安全降级。
- Chroma 与 pgvector 使用同一政策原文、同一分块参数、同一模型、同一 45 问题，生成可复现对照报告。
- 不修改原 45 条、不刷新 OOS 指标、不改变政策约束/答案生成流程、不删除 Chroma/SQLite。

## 顺序与外部依赖

先完成模型/迁移/检索适配/Mock 测试与 CI 配置；然后申请真实 Embedding 与 45 条检索评估授权；真实数据写入 PG 后检查模式、计数和过滤；最后交用户验收。之后 Phase 3 再实现 ticket/message 与电商客服生命周期；GitHub 推送按用户要求延后至电商数据链路跑通。
