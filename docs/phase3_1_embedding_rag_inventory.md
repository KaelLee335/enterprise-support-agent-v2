# Phase 3.1 — Embedding 与真实 RAG 实验盘点

日期：2026-11-29  
状态：盘点完成；没有调用 Embedding/Chat API，没有写 PG 向量，没有修改现有 Chroma、业务政策或评测真值。

## 1. 现有调用链

```text
FastAPI / LangGraph policy node
  -> create_siliconflow_embeddings(Settings)
  -> LangChain OpenAIEmbeddings (base_url + model + API key)
  -> open_configured_policy_store
      -> Chroma (default; collection name hashes model ID)
      -> PgVectorPolicyStore (explicit V25_RAG_STORAGE_BACKEND=pgvector)
  -> RetrievedPolicy -> existing answer constraints/citation checks
```

- 当前 Embedding 工厂位于 `src/support_agent/rag/retrieval.py`；它返回 `OpenAIEmbeddings`，超时 30 秒、最多 1 次重试。没有记录 API 请求次数、失败次数、耗时、usage/token 或费用。
- 当前配置只支持单一 `SILICONFLOW_EMBEDDING_MODEL`，值为 `BAAI/bge-large-zh-v1.5`；API Key 已配置（仅检查存在性，不读取/展示密钥）。配置 Base URL 为 `https://api.siliconflow.cn/v1`。
- 当前没有 Qwen3-Embedding 与 Pro BGE-M3 的独立模型配置、请求观测或实验清单。本阶段未请求模型列表，也未调用 `/embeddings`。
- 查询展开仍在 `retrieve_policies()` 中运行；新对照评测需要使用原始 query，并固定是否启用展开，不能让 Chroma 与 pgvector 使用不同查询文本。

## 2. 数据与现有向量

- `data/policies/*.md` 共 **12 份**：POL-01 至 POL-10、QUA-01、RET-01。政策加载器只读取项目原文；本次未改动内容。
- 当前切分参数为 **400 字符 / overlap 0**；实测得到 **12 chunks**，每份政策各一个，长度为 234、261、237、250、239、272、240、346、260、356、231、159 字符。当前文件都在 400 字符以内，无需本阶段调整切分。
- 元数据来自 `policies.py`：`source_id`、`source_file`、`title`、`source_version`、`content_sha256`、`chunk_id`、`chunk_hash`、`start_index`。没有伪造或重写政策文本。
- 现有 Chroma 持久路径中只有 `support_agent_policies_13de830c7c0d`，**12 条**；它对应模型名哈希 `BAAI/bge-large-zh-v1.5`。本次只读列举，未改写/删除。
- 专用 `esa25` PG 当前 Alembic revision 为 `a82051f36e91`，pgvector **0.8.7**；`knowledge_documents=0`、`knowledge_chunks=0`。Phase 2 迁移仅建 schema，尚无 Embedding 向量。
- `KnowledgeDocument` 保存 source/model/dimension/chunker 等；`KnowledgeChunk` 保存 chunk_id、document_id、序号、hash、原文、向量。模型/维数可经文档关联取得，但并非每条 Chunk 自带模型/维数；检索按 parent model 过滤。

## 3. 评估现状

- 原开发集 `data/evaluation/v1_eval_cases.json` 有 **45 条**，其中 **36 条**有 `required_evidence` 标签。它已参与开发与调参，不能称为盲测。
- 现有评测指标为 Hit@K、平均 Recall@K、全部证据命中率；不包括 MRR、nDCG、Latency、Token usage、cost、storage size 或无答案判定指标。
- 新增的 `scripts/compare_policy_retrievers.py` 能让 Chroma/PG 共用同一批 query vectors；但尚未完成模型隔离、请求指标记录、Metadata filter 对照和完整 Phase 3 指标。
- 当前没有经用户审核的 30–50 条 Phase 3 测试集草案。原 45 条和 OOS 集均不得被覆盖或冒称新人工评测集。

## 4. Phase 3 后续实施前必须解决

1. **模型 ID 与官方接口确认**：在少量 API 测试前，查 SiliconFlow 官方文档/模型列表，确认 `Qwen/Qwen3-Embedding-0.6B` 与 `Pro/BAAI/bge-m3` 是否为当前可调用 ID；不可通过展示名推断。若返回维数不是 1024，停止写入并报告。
2. **实验隔离**：当前 Chroma collection 只按模型名哈希；索引器会删除当前 collection 中不在目标 ID 列表的 stale IDs。不能直接复用旧 collection 建实验。应新增不可变的 experiment namespace（至少 model ID、experiment ID、chunk config），确保旧 12 条向量不受影响。
3. **PG namespace**：当前 PG 活动版本键是 scope/source/model，没有 experiment ID；同模型新试验可能切换活动版本。应在实验阶段加入 namespace/experiment ID 过滤，或使用专用实验表；不能把两个模型向量混检。
4. **Embedding Adapter**：扩展现有工厂而不是重复建架构；为少量/批量请求加有限重试、429 退避、超时、脱敏结构日志、延迟/请求/失败计数与 usage 记录。usage 不由 provider 返回时标为 unavailable，不推算成实际 token。
5. **公平对照**：同模型同 Chunk 的向量生成一次并复用写入 Chroma/PG；每个 query 向量也只生成一次并复用；固定 raw/expanded query 策略、Top-K、过滤条件和相似度定义。所有结果输出 backend/model/experiment/chunk hashes。
6. **评测集审核门**：先单独生成 30–50 条 JSON 草案，所有 `expected_documents` 由用户审核；模糊/多政策不确定项标为 `pending_review`。审核完成前不得运行正式评估，也不得借指标修改真值。

## 5. 当前阶段的结论

Phase 3.1 完成。现有 Chunk 对当前文件长度是合理的，不需要拆分政策。下一阶段先实现可测试的 SiliconFlow Embedding Adapter 与实验命名空间，然后再用极少量请求确认两个模型 ID/返回维度。测试集草案须先交用户审核；真实建库/全套四组评测须在模型试调通过且评测标签获用户审核之后执行。GitHub 推送和 Actions 继续延后，直至电商数据链路跑通。

## 6. 实测与未实测

| 项目 | 状态 |
|---|---|
| 文件、Chunk、Metadata、Chroma collection | 本机只读检查 |
| PG migration / vector extension / 空表行数 | 本机只读检查；revision 已在此前 Phase 2 增量迁移 |
| API Key 是否已配置 | 仅检查存在性；未显示值 |
| Qwen3 / BGE-M3 实际 Model ID | 未验证 |
| Embedding API 调用数 | 0 |
| 向量写入 | 0 |
| Phase 3 测试集/检索分数/成本/延迟 | 尚无数据 |
