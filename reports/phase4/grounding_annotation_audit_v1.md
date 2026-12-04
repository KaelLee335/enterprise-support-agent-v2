# Phase 4 Grounding Annotation Audit v1

- 数据集：`rag_grounding_claim_cases_v1`（状态：`user_approved_local_only`）
- 结构与引文校验：通过；问题数 0
- 案例：15 条，其中真实政策检索案例 13 条、合成夹具 2 条
- 主张标注：30 条；真实政策引文引用 30 条

## 主张标签分布

| 标签 | 数量 |
|---|---:|
| `not_specified` | 1 |
| `supported` | 7 |
| `supported_as_estimate` | 2 |
| `supported_with_conditions` | 3 |
| `unsupported` | 7 |
| `unsupported_and_contradicted` | 8 |
| `unsupported_by_cited_source` | 1 |
| `unsupported_by_fixture_fact` | 1 |

## 范围说明

这是离线标注完整性与逐字来源核验，不运行 Retriever 或 LLM；不能解释为检索命中率、回答准确率、拒答率或语义支持率。两条 synthetic fixture 不计入真实政策指标。外部模型调用 0 次，向量库写入 0 次。
