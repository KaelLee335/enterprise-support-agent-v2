"""Generate and audit answers for the approved Phase 3 OOS retrieval archive."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone

from dotenv import load_dotenv
from langchain_core.callbacks import BaseCallbackHandler, UsageMetadataCallbackHandler

from support_agent.config import PROJECT_ROOT, get_settings
from support_agent.rag.answer import CITATION_PATTERN, create_siliconflow_chat_model, generate_answer_from_evidence
from support_agent.rag.policies import load_policy_documents, split_policy_documents
from support_agent.rag.retrieval import RetrievedPolicy


ABSTENTION_PHRASES = (
    "无法从当前资料", "无法确认", "没有规定", "未规定", "未明确", "没有提及",
    "当前资料未", "当前政策没有", "建议联系人工", "请联系人工", "人工核实",
)


class CallCounter(BaseCallbackHandler):
    def __init__(self) -> None:
        self.calls = 0

    def on_chat_model_start(self, serialized, messages, **kwargs):  # noqa: ANN001
        self.calls += 1


def build_evidence_maps() -> dict[str, str]:
    settings = get_settings()
    chunks = split_policy_documents(
        load_policy_documents(PROJECT_ROOT / "data" / "policies"),
        chunk_size=settings.rag_chunk_size,
        chunk_overlap=settings.rag_chunk_overlap,
    )
    grouped: dict[str, list[str]] = {}
    for chunk in chunks:
        grouped.setdefault(str(chunk.metadata["source_id"]), []).append(chunk.page_content)
    if any(len(contents) != 1 for contents in grouped.values()):
        raise RuntimeError("This OOS archive expects exactly one policy chunk per source; refusing ambiguous evidence reconstruction")
    return {source_id: contents[0] for source_id, contents in grouped.items()}


def _abstention_screen(answer: str) -> bool:
    return any(phrase in answer for phrase in ABSTENTION_PHRASES)


def build_records(retrieval: dict, policy_content: dict[str, str], chat_model, counter: CallCounter, usage: UsageMetadataCallbackHandler) -> list[dict]:
    records = []
    for retriever in ("chroma", "pgvector"):
        records_by_case = {row["case_id"]: row for row in retrieval["records"][retriever]}
        for case_id, row in records_by_case.items():
            case_sources = [item["source_id"] for item in row["retrieved_documents"]]
            evidence = [
                RetrievedPolicy(
                    source_id=item["source_id"],
                    title=item["title"],
                    content=policy_content[item["source_id"]],
                    distance=1.0 - float(item["score"]),
                )
                for item in row["retrieved_documents"]
            ]
            # The stores have identical ranked source IDs and the same policy
            # corpus, so call the paid Chat API only once per unique case.
            cached = next((item for item in records if item["case_id"] == case_id), None)
            if cached is None:
                print(f"Generating {case_id}...", flush=True)
                started = time.perf_counter()
                result = generate_answer_from_evidence(
                    row["query"], evidence=evidence, chat_model=chat_model
                )
                answer = result.answer
                answer_ms = round((time.perf_counter() - started) * 1000, 3)
                citations = list(dict.fromkeys(CITATION_PATTERN.findall(answer)))
                unsupported = [label for label in citations if label not in set(case_sources)]
                record = {
                    "case_id": case_id, "category": row["category"], "query": row["query"],
                    "expected_documents": row["expected_documents"],
                    "expected_behavior": row["expected_behavior"],
                    "retrieved_documents": row["retrieved_documents"],
                    "actual_answer": answer,
                    "citation_labels": citations,
                    "unsupported_citation_labels": unsupported,
                    "citation_source_check": bool(citations) and not unsupported,
                    "abstention_phrase_screen": _abstention_screen(answer) if not row["expected_documents"] else None,
                    "semantic_review_status": "pending_human_review",
                    "answer_latency_ms": answer_ms,
                    "graph_constraints": result.enforced_constraint_ids,
                    "evidence_conflicts": result.conflicts_detected,
                    "screening_failures": [],
                }
                if evidence and not citations:
                    record["screening_failures"].append({"category": "GENERATION", "reason": "答复没有可解析的政策引用编号"})
                if unsupported:
                    record["screening_failures"].append({"category": "GENERATION", "reason": "答复中的引用编号不在本次检索来源内"})
                if not row["expected_documents"] and not record["abstention_phrase_screen"]:
                    record["screening_failures"].append({"category": "ABSTENTION", "reason": "无相关文档标签案例未命中明确不确定/人工核验表达"})
                records.append(record)
            else:
                record = cached
            record.setdefault("store_retrievals", {})[retriever] = case_sources
            if [x["source_id"] for x in record["retrieved_documents"]] != case_sources:
                raise RuntimeError(f"Chroma/pgvector evidence order diverged for {case_id}; refusing to reuse generation")
    return records


def main() -> int:
    load_dotenv()
    settings = get_settings()
    if not settings.siliconflow_api_key:
        raise SystemExit("SILICONFLOW_API_KEY is required")
    retrieval_path = PROJECT_ROOT / "reports" / "phase3" / "bge_m3_oos_v1.json"
    retrieval = json.loads(retrieval_path.read_text(encoding="utf-8"))
    if retrieval.get("dataset_status") != "approved_for_evaluation" or not retrieval.get("same_query_vectors"):
        raise SystemExit("Expected an approved OOS run with shared query vectors")
    policy_content = build_evidence_maps()
    for row in retrieval["records"]["chroma"]:
        if any(item["source_id"] not in policy_content for item in row["retrieved_documents"]):
            raise SystemExit("Retrieved evidence missing from the reviewed policy corpus")

    counter = CallCounter()
    usage = UsageMetadataCallbackHandler()
    base_model = create_siliconflow_chat_model(settings)
    chat_model = base_model.with_config({"callbacks": [counter, usage]})
    records = build_records(retrieval, policy_content, chat_model, counter, usage)
    input_tokens = output_tokens = total_tokens = 0
    for token_data in usage.usage_metadata.values():
        input_tokens += int(token_data.get("input_tokens", 0))
        output_tokens += int(token_data.get("output_tokens", 0))
        total_tokens += int(token_data.get("total_tokens", 0))
    summary = {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "embedding_model": retrieval["embedding_model"],
        "chat_model": settings.siliconflow_chat_model,
        "dataset": retrieval["dataset"], "case_count": len(records),
        "chat_api_calls": counter.calls,
        "chat_api_calls_estimated_from_usage": total_tokens > 0,
        "input_tokens": input_tokens, "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "failed_screen_count": sum(bool(record["screening_failures"]) for record in records),
        "citation_source_pass_count": sum(record["citation_source_check"] for record in records),
        "citation_source_checked_count": len(records),
        "unanswerable_count": sum(not record["expected_documents"] for record in records),
        "unanswerable_abstention_phrase_pass_count": sum(
            record["abstention_phrase_screen"] is True for record in records if record["abstention_phrase_screen"] is not None
        ),
        "answer_semantic_accuracy": None,
        "estimated_cost": None,
        "cost_note": "Current provider usage ledger was not queried; official price listing did not resolve a rate for this configured model ID.",
        "same_generation_reused_for_both_stores": True,
        "no_business_side_effects": True,
    }
    output = {"summary": summary, "records": records,
              "method_note": "Generation uses the existing ANSWER_PROMPT and constraints; no LLM-as-a-Judge. Same ranked policy evidence was confirmed for both stores, so each case was generated once. Automated screens only verify citation-source matching and explicit abstention wording; semantic accuracy awaits manual review."}
    base = PROJECT_ROOT / "reports" / "phase3" / "bge_m3_oos_answers_v1"
    base.with_suffix(".json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    bad = [
        {"case_id": row["case_id"], "query": row["query"],
         "expected_behavior": row["expected_behavior"], "actual_answer": row["actual_answer"],
         "retrieved_documents": row["retrieved_documents"], "screening_failures": row["screening_failures"],
         "root_cause_review": {"status": "pending_human_review", "category": None}}
        for row in records if row["screening_failures"]
    ]
    bad_path = PROJECT_ROOT / "reports" / "phase3" / "bge_m3_oos_answer_bad_cases_v1.json"
    bad_path.write_text(json.dumps({"summary": summary, "bad_cases": bad}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# BGE-M3 OOS answer generation and screening", "",
        f"- Dataset: `{summary['dataset']}`; cases: {summary['case_count']}; Chat model: `{summary['chat_model']}`.",
        f"- Chat API calls observed: {counter.calls}; provider-reported token metadata: {input_tokens} input / {output_tokens} output / {total_tokens} total.",
        f"- Citation source match: {summary['citation_source_pass_count']}/{summary['citation_source_checked_count']} (valid label only; not proof the text supports the claim).",
        f"- No-answer cases with explicit uncertainty/escalation phrase: {summary['unanswerable_abstention_phrase_pass_count']}/{summary['unanswerable_count']} (wording screen, not semantic judgment).",
        f"- Automated screening failures: {summary['failed_screen_count']}; semantic answer accuracy: not scored, human review required.",
        "- Same generation was reused for Chroma and pgvector because ranked evidence matched 30/30; no duplicate Chat requests were made.",
        "- Cost: not estimated; the account ledger was not queried and the official price page did not resolve the exact configured model ID.", "",
        "## Per-case answer review", "",
        "Each answer is archived with retrieved evidence. Review whether the answer follows the expected behavior and whether each citation supports its nearby claim.", "",
    ]
    for row in records:
        lines += [f"### {row['case_id']} — {row['category']}", "",
                  f"- Query: {row['query']}", f"- Expected behavior: `{row['expected_behavior']}`",
                  f"- Retrieved: {', '.join(x['source_id'] for x in row['retrieved_documents'])}",
                  f"- Citation-source check: {'PASS' if row['citation_source_check'] else 'FAIL'}; abstention wording: {row['abstention_phrase_screen']}",
                  f"- Answer: {row['actual_answer']}", ""]
    (PROJECT_ROOT / "reports" / "phase3" / "bge_m3_oos_answers_v1.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("Answer archive, report, and screening Bad Case file written under reports/phase3.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
