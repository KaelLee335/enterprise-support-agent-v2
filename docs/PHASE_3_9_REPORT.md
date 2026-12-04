# Phase 3.9 — RAG 证据质量修复报告

**状态：**用户已验收；30 条标签均获准用于本地评测。  
**日期：**2026-11-30  
**范围：**公开资料评测标签审计、评测集扩展、本地检索评估和可展示报告；不调用外部模型、不改业务检索架构、不部署。

## 1. 基线保护与数据集

Phase 3.8 的报告、10 条原始问题和机器结果分别保存在 `docs/phase3_8_public_rag_evaluation_baseline.md`、`data/evaluation/public_eval_cases_phase3_8_baseline.jsonl`、`reports/phase3/public_rag_evaluation_zh_phase3_8_baseline.json`，本阶段未覆盖这些历史快照。

当前 `data/public_eval_cases.jsonl` 共 30 条。用户已验收 4 项旧标签修订和 20 条新增案例，全部标记 `user_approved_local_only`。这表示允许在本地评测中使用，不代表盲测，也不意味着它们从未参与开发讨论。

四项已验收修订：PUB-EBAY-02 直接证据收窄为 SHIP-06；PUB-EBAY-03 收窄为 REF-04；PUB-EBAY-06 标为证据不足并参考 RET-03/SHIP-06；PUB-EBAY-09 收窄为 MBG-02。旧问题文本保持原样。

测试覆盖政策查询、退货资格、换货资料缺口、退款、取消、破损、未收货、争议升级、证据不足、多文档组合、平台错配、法律/关税无答案和政策边界并存。

## 2. 语料与边界

语料是 8 篇 eBay.com 美国站官方帮助页的中文摘要；没有 Amazon/Shopify 资料。跨平台问题用于验证 metadata filter 不把 eBay 文档带给其他平台，不代表已测试多平台语料竞争召回。PUB-EBAY-07 的换货问题没有直接依据，近邻文档不能当成支持证据。本语料没有两条彼此冲突的正式政策；政策边界案例测试的是刊登退货条款与买家保障的适用边界并存。

## 3. 检索设置与结果

本次使用本机缓存 `BAAI/bge-m3`（Transformers CPU）、隔离 PostgreSQL/pgvector 实验空间、Top-5，以及 eBay 平台和数据批次 metadata 过滤。使用相同本地索引只读检索；外部 API 调用 0、向量写入 0、Chat/LLM 调用 0。

| 指标 | Phase 3.8 已验收基线 | Phase 3.9 已验收观察集 |
|---|---:|---:|
| 案例数 / 有证据标签 | 10 / 8 | 30 / 23 |
| Hit@5 | 100% | 100% |
| Macro Recall@5 | 93.75% | 100% |
| MRR | 91.67% | 88.41% |
| nDCG@5 | 86.96% | 89.22% |
| Context Precision@5 | 40.00%* | 29.57% |
| Context Recall@5 | 93.75%* | 100% |
| 平均 / P50 / P95 延迟 | 306.5 / 292.1 / 438.0 ms | 321.0 / 310.9 / 373.5 ms |
| 跨平台错误召回 | 0 | 0 |

`*` Phase 3.8 没有原生 Context Precision/Recall 字段；由于每份摘要对应一个 Chunk，按历史检索结果回算。两轮相关证据标签范围不同，Recall 变化不能直接解释为系统性能提升。Context Precision 约 30% 说明 Top-5 带回不少相邻但非必要资料。延迟是单次串行本机测量，不是性能基准。

无答案/证据不足问题不参与有证据召回率；此处没有测量模型是否正确拒答。检索分数也不代表生成答复正确。

机器结果：[`phase3_9_public_rag_evaluation.json`](../reports/phase3/phase3_9_public_rag_evaluation.json)。

## 4. 演示界面与验证

评估中心新增“公开政策检索评估”卡片，可查看指标、限制说明及 30 条逐条预期/召回来源。数据通过需身份认证的只读接口提供；页面打开不会触发模型调用。容器镜像需包含保存的本地评估 JSON 文件。

验证：全量 pytest **202 passed / 31.08s**；Vue `npm run build` 通过；`git diff --check` 通过（仅有工作区 LF/CRLF 提示）。`docs/demo_talk_track.md` 提供 5 分钟讲解路线。没有运行外部 API、WSL/Compose、GitHub Actions，也没有推送。

## 5. 后续建议

1. 优先改善 Top-5 Context Precision：挑选错误/多余召回案例，考虑在单独实验中对比 chunk 与排序方案，保留当前数据和报告作基线。
2. 另建答案证据支持与无答案拒答评估；需要真实 LLM 时先明确发送内容和范围。
3. 若新增其他平台资料，保持来源登记、平台 metadata 和评估标签各自隔离。
