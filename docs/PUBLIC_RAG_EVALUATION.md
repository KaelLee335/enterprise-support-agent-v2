# 公开资料 RAG 评测（Phase 3.9）

## 当前已验收结果

Phase 3.9 用户已验收。当前 [30 条评测问题](../data/public_eval_cases.jsonl) 均标为 `user_approved_local_only`，包括 4 项旧标签修订和 20 条新增案例。标签审核只允许它们用于本地评测；这是已观察集合，不是盲测或独立样本外成绩。

详细说明见[Phase 3.9 报告](PHASE_3_9_REPORT.md)，机器结果见[`phase3_9_public_rag_evaluation.json`](../reports/phase3/phase3_9_public_rag_evaluation.json)。

- 语料：8 篇 eBay.com 美国站帮助页中文摘要，8 个文档/Chunk。
- 检索：本机缓存 `BAAI/bge-m3`、隔离 PostgreSQL/pgvector、Top-5、平台及批次 metadata 过滤。
- 结果：Hit@5 100%；Macro Recall@5 100%；MRR 88.41%；nDCG@5 89.22%；Context Precision@5 29.57%；Context Recall@5 100%。
- 单次延迟：平均/P50/P95 为 321.0/310.9/373.5 ms；不构成性能基准。
- 外部 API、Chat 模型调用、向量写入均为 0。未评估答案正确率或拒答率。

Hit/Recall 衡量相关证据是否进入结果；Context Precision 较低，代表 Top-5 内仍有不少非必要邻近资料。高召回不等于答案事实正确。跨平台 0 泄漏仅验证 metadata 过滤；目前资料没有真实互相矛盾的政策。

Phase 3.8 的历史报告和原始数据留存在[基线报告](phase3_8_public_rag_evaluation_baseline.md)、[基线数据](../data/evaluation/public_eval_cases_phase3_8_baseline.jsonl)和[基线结果](../reports/phase3/public_rag_evaluation_zh_phase3_8_baseline.json)。两个版本标签范围不同，不能把分数变化直接解释为模型效果提升。

## 演示

评估中心展示检索指标、单次延迟和逐条案例。5 分钟讲解顺序见[`项目演示路线`](demo_talk_track.md)。页面读取本地保存的结果，不会在打开时调用模型。

