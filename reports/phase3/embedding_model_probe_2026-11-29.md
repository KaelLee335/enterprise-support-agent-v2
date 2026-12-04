# Phase 3.3 — SiliconFlow model probe

Date: 2026-11-29

## Result

The authenticated SiliconFlow model catalog listed both requested exact IDs.
One synthetic Chinese sentence was submitted to each model. Both requests
returned HTTP 200, a valid ordered vector of exactly 1024 dimensions, and API
usage metadata. No vector was persisted.

| Model ID | Dimension | Prompt tokens | Latency | Failed/retry |
|---|---:|---:|---:|---:|
| `Qwen/Qwen3-Embedding-0.6B` | 1024 | 20 | 349.961 ms | 0 / 0 |
| `Pro/BAAI/bge-m3` | 1024 | 24 | 235.653 ms | 0 / 0 |

Provider requests: one model-catalog request plus two Embedding requests. No
policies, evaluation questions, customer records, or orders were sent.

## Cost and quota

The Embedding response reports token usage, not a monetary charge. The adapter
had no configured price and correctly returned no cost estimate. SiliconFlow's
current official pricing page distinguishes the free `BAAI/bge-m3` from the
paid `Pro/BAAI/bge-m3` model (listed at CNY 0.07 per million tokens). The probe
used the **Pro** ID, so it may be billable; at the listed rate, 24 input tokens
correspond to roughly CNY 0.00000168 before rounding or account credits. The
actual account deduction/credit balance was not queried. The Qwen model's
current price was not independently confirmed here, so its monetary cost is
left unknown. See [official pricing](https://www.siliconflow.cn/pricing) and
[official Embeddings API docs](https://api-docs.siliconflow.cn/docs/api/embeddings-post).

## Decision

Both models pass the required 1024-dimension and response-shape checks; the
dimension mismatch stop condition was not triggered. The model IDs are
confirmed for this account and endpoint at probe time. This validates
connectivity and response compatibility only; it does not measure retrieval
quality, indexing behavior, or future model availability.

Machine-readable details: `embedding_model_probe_2026-11-29.json`.
