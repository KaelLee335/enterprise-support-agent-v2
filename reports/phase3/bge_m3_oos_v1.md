# Phase 3 OOS Retrieval Evaluation — BGE-M3

- Run: `2026-11-29T14:35:27.467971+00:00`
- Dataset: `phase3_embedding_oos_v1` (30 reviewed cases; separate from the 45-case development set)
- Model: `BAAI/bge-m3`; dimension 1024; Top-K=5
- Query embedding API: 1 request(s), 723 tokens, 1061.854 ms; cost `None` (provider free model; account ledger not queried)
- This run measures retrieval only. No Chat/LLM answer was generated; answer correctness and abstention are not measured.
- OOS outcomes are not merged with the existing 45-case development results.

| Store | Labeled | Hit@5 | Macro Recall@5 | MRR | nDCG@5 | Retrieval P50/P95 ms | Retrieval Bad Cases |
|---|---:|---:|---:|---:|---:|---:|---:|
| chroma | 26 | 100.0% | 94.2% | 0.931 | 0.912 | 3.631/13.646 | 0 |
| pgvector | 26 | 100.0% | 94.2% | 0.931 | 0.912 | 14.339/72.752 | 0 |

## Category metrics

| Store | Category | Labeled | Hit@5 | Macro Recall@5 |
|---|---|---:|---:|---:|
| chroma | colloquial_expression | 4 | 100.0% | 100.0% |
| chroma | metadata_filter | 2 | 100.0% | 100.0% |
| chroma | multi_policy | 7 | 100.0% | 90.5% |
| chroma | no_answer | 0 | N/A | N/A |
| chroma | precise_policy_id | 4 | 100.0% | 100.0% |
| chroma | semantic_search | 3 | 100.0% | 100.0% |
| chroma | similar_policy_interference | 3 | 100.0% | 72.2% |
| chroma | synonym_expression | 3 | 100.0% | 100.0% |
| pgvector | colloquial_expression | 4 | 100.0% | 100.0% |
| pgvector | metadata_filter | 2 | 100.0% | 100.0% |
| pgvector | multi_policy | 7 | 100.0% | 90.5% |
| pgvector | no_answer | 0 | N/A | N/A |
| pgvector | precise_policy_id | 4 | 100.0% | 100.0% |
| pgvector | semantic_search | 3 | 100.0% | 100.0% |
| pgvector | similar_policy_interference | 3 | 100.0% | 72.2% |
| pgvector | synonym_expression | 3 | 100.0% | 100.0% |

## Bad Cases

No labeled retrieval misses in this screening run.

## Unanswerable-case diagnostics

These cases have no relevant-document gold label; nearest retrieved results are diagnostic only and do not establish correct abstention. Answer behavior requires a separately authorized Chat-model evaluation.

- **OOS-21**: `[{'source_id': 'POL-04', 'title': 'POL-04 保修范围', 'score': 0.7770884}, {'source_id': 'POL-03', 'title': 'POL-03 质量换货', 'score': 0.82757711}, {'source_id': 'QUA-01', 'title': 'QUA-01 质量售后申请规则', 'score': 0.83423615}, {'source_id': 'POL-05', 'title': 'POL-05 退换货运费', 'score': 0.84531617}, {'source_id': 'POL-10', 'title': 'POL-10 人工协助与未知问题', 'score': 0.90413141}]` / `[{'source_id': 'POL-04', 'title': 'POL-04 保修范围', 'score': 0.6114558}, {'source_id': 'POL-03', 'title': 'POL-03 质量换货', 'score': 0.58621148}, {'source_id': 'QUA-01', 'title': 'QUA-01 质量售后申请规则', 'score': 0.58288193}, {'source_id': 'POL-05', 'title': 'POL-05 退换货运费', 'score': 0.57734201}, {'source_id': 'POL-10', 'title': 'POL-10 人工协助与未知问题', 'score': 0.54793434}]`
- **OOS-22**: `[{'source_id': 'POL-05', 'title': 'POL-05 退换货运费', 'score': 0.90314645}, {'source_id': 'POL-07', 'title': 'POL-07 发货与物流', 'score': 0.94957918}, {'source_id': 'POL-10', 'title': 'POL-10 人工协助与未知问题', 'score': 1.05241013}, {'source_id': 'POL-09', 'title': 'POL-09 发票服务', 'score': 1.05631971}, {'source_id': 'POL-06', 'title': 'POL-06 退款进度', 'score': 1.07410312}]` / `[{'source_id': 'POL-05', 'title': 'POL-05 退换货运费', 'score': 0.5484266}, {'source_id': 'POL-07', 'title': 'POL-07 发货与物流', 'score': 0.52521047}, {'source_id': 'POL-10', 'title': 'POL-10 人工协助与未知问题', 'score': 0.47379492}, {'source_id': 'POL-09', 'title': 'POL-09 发票服务', 'score': 0.47184012}, {'source_id': 'POL-06', 'title': 'POL-06 退款进度', 'score': 0.46294843}]`
- **OOS-23**: `[{'source_id': 'POL-09', 'title': 'POL-09 发票服务', 'score': 0.67698544}, {'source_id': 'POL-07', 'title': 'POL-07 发货与物流', 'score': 0.75925112}, {'source_id': 'POL-06', 'title': 'POL-06 退款进度', 'score': 0.85195947}, {'source_id': 'POL-03', 'title': 'POL-03 质量换货', 'score': 0.92967123}, {'source_id': 'POL-02', 'title': 'POL-02 无理由退货', 'score': 0.93904078}]` / `[{'source_id': 'POL-09', 'title': 'POL-09 发票服务', 'score': 0.66150717}, {'source_id': 'POL-07', 'title': 'POL-07 发货与物流', 'score': 0.62037443}, {'source_id': 'POL-06', 'title': 'POL-06 退款进度', 'score': 0.57402033}, {'source_id': 'POL-03', 'title': 'POL-03 质量换货', 'score': 0.53516441}, {'source_id': 'POL-02', 'title': 'POL-02 无理由退货', 'score': 0.53047956}]`
- **OOS-24**: `[{'source_id': 'POL-04', 'title': 'POL-04 保修范围', 'score': 0.75311333}, {'source_id': 'POL-01', 'title': 'POL-01 服务范围', 'score': 0.83177656}, {'source_id': 'POL-03', 'title': 'POL-03 质量换货', 'score': 0.92228907}, {'source_id': 'QUA-01', 'title': 'QUA-01 质量售后申请规则', 'score': 0.98516816}, {'source_id': 'POL-02', 'title': 'POL-02 无理由退货', 'score': 1.0255748}]` / `[{'source_id': 'POL-04', 'title': 'POL-04 保修范围', 'score': 0.62344325}, {'source_id': 'POL-01', 'title': 'POL-01 服务范围', 'score': 0.58411174}, {'source_id': 'POL-03', 'title': 'POL-03 质量换货', 'score': 0.53885537}, {'source_id': 'QUA-01', 'title': 'QUA-01 质量售后申请规则', 'score': 0.50741592}, {'source_id': 'POL-02', 'title': 'POL-02 无理由退货', 'score': 0.48721258}]`

## Answer generation follow-up

The approved queries were answered with the existing `Qwen/Qwen2.5-7B-Instruct` prompt/constraint chain. See `bge_m3_oos_answers_v1.md` for every answer and `bge_m3_oos_manual_triage_v1.md` for 13 preliminary policy-review candidates. This follow-up is separate from retrieval scores above; no LLM judge was used and semantic accuracy is not calculated.
