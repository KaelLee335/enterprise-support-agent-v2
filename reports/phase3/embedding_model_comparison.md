# Embedding model comparison — Phase 3 snapshot

Date: 2026-11-29

| Model ID | API probe | Corpus indexing | OOS retrieval | Cost status |
|---|---|---|---|---|
| `BAAI/bge-m3` | HTTP 200, 1024D, 19-token synthetic probe | 12 fictional policies, 2,028 tokens | 30 reviewed OOS queries, 723 tokens; Hit@5 100%, Macro Recall@5 94.2%, MRR 0.931, nDCG@5 0.912 | Chosen free model ID; account ledger not queried |
| `Qwen/Qwen3-Embedding-0.6B` | HTTP 200, 1024D, 20-token synthetic probe | Not run | Not run | Bulk usage deferred until account cost/credit decision |
| `Pro/BAAI/bge-m3` | HTTP 200, 1024D, 24-token synthetic probe | Not run | Not run | Paid variant; not used for bulk work |

These are not a model-quality comparison: only BGE-M3 has been evaluated on the reviewed OOS set. Probe latency is connectivity evidence, not a benchmark. No Chat model was called, so answer correctness, grounding, and abstention are unmeasured.

Details: `embedding_model_probe_2026-11-29.md`, `embedding_index_BAAI_bge-m3.md`, and `bge_m3_oos_v1.md`.

## Chat generation evaluation

`Qwen/Qwen2.5-7B-Instruct` generated 30 answers from the BGE-M3 retrieved evidence (23 provider calls; seven direct constraint outputs). It reported 29,217 total tokens. Automated citation-source matching passed 28/30 and an abstention-phrase screen passed 4/4 no-answer cases. These are narrow checks, not semantic answer accuracy. Thirteen provisional failures are awaiting user review. No LLM-as-a-Judge was used.
