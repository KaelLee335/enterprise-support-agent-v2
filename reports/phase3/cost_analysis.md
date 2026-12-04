# Phase 3 API usage and cost record

Date: 2026-11-29.

| Work | Model | Requests | Tokens | Cost handling |
|---|---|---:|---:|---|
| Synthetic connectivity probe | `BAAI/bge-m3` | 1 | 19 | Free model ID selected; account ledger not queried |
| Policy indexing | `BAAI/bge-m3` | 1 batch | 2,028 | Adapter estimate unavailable because no explicit price rate was configured; no account ledger check |
| OOS query vectorization | `BAAI/bge-m3` | 1 batch | 723 | Same caveat; no Chat API call |
| Synthetic connectivity probe | `Qwen/Qwen3-Embedding-0.6B` | 1 | 20 | Account charge/credit status not verified; no bulk indexing |
| Synthetic connectivity probe | `Pro/BAAI/bge-m3` | 1 | 24 | Paid variant; not used for corpus or query evaluation |

The experiment records actual provider-reported token counts and request latency. They do not reveal the account's remaining credits or ledger deductions. Bulk Qwen/paid-BGE calls remain deferred. No full key or credential was written to reports.

## Chat completion usage

- Model: `Qwen/Qwen2.5-7B-Instruct`.
- Observed chat requests: 23 for 30 test cases; direct answer constraints bypassed the model for seven cases. The same answer/evidence was reused for both vector stores because their ranked sources matched.
- Provider-reported usage: 27,863 input + 1,354 output = 29,217 tokens.
- Estimated cost: **unknown**. The account usage ledger was not queried; a lookup on the [official SiliconFlow pricing page](https://www.siliconflow.cn/pricing) did not resolve a price for the exact configured model ID. Do not infer that the calls were free.
- No other external service was called during answer generation; all records are synthetic policy questions/evidence.
