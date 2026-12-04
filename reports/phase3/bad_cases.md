# Phase 3 OOS Bad Cases

Run: `bge_m3_oos_v1`, 2026-11-29.

- Retrieval misses among 26 evidence-labeled cases: 0/26 in both Chroma and pgvector at Top-5.
- The 4 `no_answer` cases have no relevant-document gold labels. Their nearest results are archived in `bge_m3_oos_v1.json`; those results do not show whether a generated answer would abstain correctly.
- No Chat/LLM answers were generated, so there are no generation, unsupported-claim, or abstention Bad Cases to classify.
- No human semantic adjudication was performed. “Zero retrieval misses” is a retrieval result for this approved dataset, not a claim of answer accuracy or generalization to all traffic.

## Generation-stage review

Chat generation screening and policy comparison are documented separately in `bge_m3_oos_answers_v1.md` and `bge_m3_oos_manual_triage_v1.md`. Automated checks found 2 citation/source issues; preliminary manual review identified 13 candidate answer/business failures for user adjudication. Do not interpret the retrieval-stage 0/26 as an answer-quality pass.
