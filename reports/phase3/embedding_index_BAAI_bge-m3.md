# Phase 3.4 — Free BGE-M3 policy indexing

Date: 2026-11-29

## What was indexed

- 12 fictional policy Markdown files were split using the existing 400-character,
  zero-overlap splitter, yielding 12 chunks.
- Model ID: `BAAI/bge-m3`; returned dimension: 1024.
- Experiment namespace: `phase3-bge-m3-free-v1`.
- Chroma collection: `support_agent_policies_0479c2f5d4c1`, 12 chunks.
- PostgreSQL `esa25`: 12 knowledge documents and 12 chunks.
- One provider batch request embedded all 12 chunks: 2,028 prompt tokens,
  690.409 ms, 0 failures and no retries. The provider's current official model
  page lists the unprefixed BAAI model as free; account ledger was not queried.

The same in-memory vector batch was passed to both stores. A read-back comparison
matched all 12 chunk contents and dimensions; the maximum stored float difference
was `6.7843e-9`, consistent with numeric serialization/precision. The previous
Chroma collection still has its original 12 vectors.

This indexes synthetic project policies only. No order/customer data, evaluation
queries, or generated answers were sent. No production Chroma collection or
business table was modified. Machine-readable index details are in
`index_phase3-bge-m3-free-v1.json`.

## Verification

- BGE free-ID smoke probe: 1024 dimensions, 19 prompt tokens, HTTP 200.
- Focused adapter/PG/Chroma tests: 19 passed.
- Full local pytest after shared-vector support: **182 passed / 35.39s**.
- Index script dry-run, `compileall`, `git diff --check` passed.

## Remaining experiment boundary

The Qwen model was only minimally probed earlier (20 tokens). Qwen policy
vectors have not been generated because the current account cost/credit status
is not observable from the Embedding API response. Keep that model isolated and
do not run its bulk indexing until the pricing/usage choice is confirmed.
Formal retrieval comparisons also wait for review of the OOS test-set draft.
