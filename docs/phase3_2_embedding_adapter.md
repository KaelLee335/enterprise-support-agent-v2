# Phase 3.2 — SiliconFlow Embedding Adapter and experiment isolation

Date: 2026-11-29  
Status: implemented and locally verified; no live Embedding API calls.

## Design

The project now uses a small direct `httpx` adapter implementing LangChain's
`Embeddings` interface. It sends OpenAI-compatible requests to the configured
SiliconFlow `/embeddings` endpoint, batches input, validates response ordering
and the configured vector dimension, and applies bounded retries only to
transient transport failures and HTTP 429/5xx responses. It records local
request/failure/retry counts, response token usage, and latency. Estimated cost
is reported only if a price per million tokens is explicitly configured.
Logs contain model and request metadata, not prompts or credentials.

Configured endpoint default: `https://api.siliconflow.cn/v1/embeddings`.
This matches SiliconFlow's official China-site API examples; Phase 3.3 must
still verify the exact model IDs and actual response dimensions before any
vectors are generated.

Separate experiment namespaces are supported in both stores:

- Chroma collection names include a stable hash of model ID and experiment ID.
  The legacy collection name remains unchanged when no experiment ID is given.
- PostgreSQL knowledge documents and chunks now store `experiment_id`,
  `embedding_model`, and `embedding_dimension`; retrieval filters by all three.
- Alembic revision `c7d4129a5ef0` adds these fields and includes experiment ID
  in document uniqueness. Existing rows are assigned `default`; vectors are
  not copied, re-embedded, or changed by the migration.

No agent answer behavior or public API was changed. The current BGE Chroma
collection was not opened for writes. No sample policies or evaluation queries
were sent to SiliconFlow.

## Verification evidence

- Adapter, PG isolation, Chroma namespace, and persistence tests: **21 passed**.
- Full local pytest: **178 passed**.
- Temporary SQLite migration cycle: upgrade, `alembic check`, downgrade, and
  re-upgrade passed.
- Dedicated `esa25` PostgreSQL migration: revision `c7d4129a5ef0`,
  `alembic check` reports no drift; knowledge document/chunk counts remain 0.
- `compileall`, `uv lock --check --offline`, and `git diff --check` passed.
- External Embedding API requests: **0**; estimated spend: **0**.

## Next gated step

Phase 3.3 is the minimal real API probe. First confirm the official model IDs
for `Qwen/Qwen3-Embedding-0.6B` and `Pro/BAAI/bge-m3`, then send a small
synthetic probe (no customer data and no full policy/evaluation corpus), record
the response shape, dimension, latency, token usage, and request count, and stop
if either model's actual dimension differs from the configured 1024. Do not
index documents until the reviewed test set and later experiment stage.
