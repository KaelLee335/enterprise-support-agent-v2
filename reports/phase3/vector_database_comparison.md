# Vector database comparison — reviewed OOS retrieval

Date: 2026-11-29. Model: `BAAI/bge-m3`, 1024 dimensions, Top-K=5. The same 30 precomputed query vectors were sent to both stores, with equivalent public/tenant and source-version filters.

| Backend | Labeled cases | Hit@5 | Macro Recall@5 | MRR | nDCG@5 | P50/P95 local retrieval ms | Retrieval misses |
|---|---:|---:|---:|---:|---:|---:|---:|
| Chroma | 26 | 100.0% | 94.2% | 0.931 | 0.912 | 3.631/13.646 | 0 |
| PostgreSQL + pgvector | 26 | 100.0% | 94.2% | 0.931 | 0.912 | 14.339/72.752 | 0 |

Ranked source-ID lists matched for 30/30 queries, including the two metadata-filter cases. Backend similarity scores are not directly comparable. Latency is one local run over 30 cases, without repeated warm-up/load testing; it is an observation only, not a production benchmark. Four no-answer cases are diagnostic and excluded from retrieval ranking metrics.
