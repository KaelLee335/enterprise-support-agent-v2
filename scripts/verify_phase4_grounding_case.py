"""Run one approved real grounding case as a targeted post-fix check."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

from dotenv import load_dotenv
from langchain_core.callbacks import BaseCallbackHandler, UsageMetadataCallbackHandler

from support_agent.config import PROJECT_ROOT, get_settings
from support_agent.rag.answer import CITATION_PATTERN, create_siliconflow_chat_model, generate_answer_from_evidence
from support_agent.rag.retrieval import create_siliconflow_embeddings, open_configured_policy_store, retrieve_policies


class ChatCallCounter(BaseCallbackHandler):
    def __init__(self) -> None:
        self.calls = 0

    def on_chat_model_start(self, serialized, messages, **kwargs):  # noqa: ANN001
        self.calls += 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_id", nargs="?", default="GND-01")
    args = parser.parse_args()
    load_dotenv(PROJECT_ROOT / ".env")
    settings = get_settings()
    dataset = json.loads((PROJECT_ROOT / "data/evaluation/grounding/rag_grounding_claim_cases_v1.json").read_text(encoding="utf-8"))
    case = next((item for item in dataset["cases"] if item["case_id"] == args.case_id), None)
    if case is None or case["execution_mode"] != "live_retrieval":
        raise SystemExit("case_id must identify an approved live_retrieval case; synthetic fixtures are excluded")

    embeddings = create_siliconflow_embeddings(settings)
    try:
        store = open_configured_policy_store(settings=settings, embeddings=embeddings)
        counter = ChatCallCounter()
        usage = UsageMetadataCallbackHandler()
        chat = create_siliconflow_chat_model(settings).with_config({"callbacks": [counter, usage]})
        evidence = retrieve_policies(case["question"], store=store, top_k=settings.rag_top_k)
        answer = generate_answer_from_evidence(case["question"], evidence=evidence, chat_model=chat)
        tokens = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
        for values in usage.usage_metadata.values():
            for key in tokens:
                tokens[key] += int(values.get(key, 0))
        result = {
            "evaluated_at": datetime.now(timezone.utc).isoformat(), "case_id": case["case_id"],
            "status": "targeted_after_fix_observation", "dataset_status": "observed_not_blind",
            "retrieval_backend": settings.v25_rag_storage_backend, "embedding_model": settings.siliconflow_embedding_model,
            "chat_model": settings.siliconflow_chat_model, "top_k": settings.rag_top_k,
            "expected_document_ids": case["relevant_document_ids"],
            "retrieved_document_ids": [item.source_id for item in evidence],
            "retrieved_documents": [
                {"source_id": item.source_id, "title": item.title, "content": item.content, "distance": item.distance}
                for item in evidence
            ],
            "answer": answer.answer, "citation_ids": list(dict.fromkeys(CITATION_PATTERN.findall(answer.answer))),
            "citation_source_check": answer.citation_check_passed,
            "constraint_ids": answer.constraint_ids, "enforced_constraint_ids": answer.enforced_constraint_ids,
            "embedding_metrics": embeddings.metrics_snapshot(), "chat_api_calls": counter.calls,
            "chat_usage": tokens, "semantic_review_status": "pending_human_review",
            "no_vector_write": True, "cost_note": "未查询账单，不估算费用。",
        }
        output_path = PROJECT_ROOT / "reports/phase4" / f"grounding_{args.case_id.lower()}_after_fix.json"
        output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "case_id": args.case_id, "expected": result["expected_document_ids"],
            "retrieved": result["retrieved_document_ids"], "citations": result["citation_ids"],
            "embedding_requests": result["embedding_metrics"]["request_count"], "chat_calls": counter.calls,
            "report": str(output_path),
        }, ensure_ascii=False))
    finally:
        embeddings.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
