# Phase 3.5 — OOS retrieval set review record

Status: **user-approved on 2026-11-29; retrieval evaluation completed**. Expected labels are approved evaluation references, not statements of semantic answer accuracy.

Draft dataset: `data/evaluation/phase3_embedding_oos_v1.draft.json`.

- 30 newly authored candidate queries spanning exact policy IDs, semantic and
  colloquial wording, synonyms, multi-policy combinations, similar-policy
  interference, metadata filtering, and unsupported questions.
- Each case has the requested ID, query, candidate relevant documents,
  difficulty, expected behavior, category, and review state. Two metadata cases
  also have explicit filter candidates.
- Questions were checked against, but not copied from, the existing 45-case
  development set. That original file is unchanged.
- `expected_documents` are the user-approved evaluation references for this
  run. They remain specific to this synthetic corpus, not universal answers.
  Metadata filters were implemented with aligned scope/version predicates in
  both backends and exercised by this run.
- Four no-answer cases use an empty evidence list because the requested fact is
  absent from the corpus; nearest retrieved documents are retained as
  diagnostics but are not treated as answer evidence labels.
- The 30 queries were sent once to the free BGE-M3 Embedding API for Phase 3.6 retrieval evaluation. No query was sent to a Chat API.

Review was accepted by the user before the run. If later manual adjudication
finds a labeling issue, preserve this run and create a new version rather than
silently editing the evaluated dataset.

## Phase 3.7 answer follow-up

After the retrieval run, the user authorized chat evaluation. `Qwen/Qwen2.5-7B-Instruct` generated answers for the same 30 questions and retrieved evidence; 23 actual Chat API calls were observed, with seven direct rule outputs. No LLM judge was used. The full archive is `reports/phase3/bge_m3_oos_answers_v1.md`; 13 preliminary policy-review candidates are in `reports/phase3/bge_m3_oos_manual_triage_v1.md`. These candidates await user adjudication; no behavior was changed.
