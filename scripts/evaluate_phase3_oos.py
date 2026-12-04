"""Run the reviewed Phase 3 OOS retrieval set on one BGE experiment."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from langchain_chroma import Chroma

from support_agent.config import PROJECT_ROOT, get_settings
from support_agent.persistence.database import get_session_factory
from support_agent.rag.index import open_policy_store
from support_agent.rag.pgvector_store import PgVectorPolicyStore
from support_agent.rag.siliconflow_embeddings import SiliconFlowEmbeddings


def ranking_metrics(expected: list[str], retrieved: list[str], k: int) -> dict[str, float | bool | None]:
    if not expected:
        return {"hit": None, "recall": None, "mrr": None, "ndcg": None}
    expected_set = set(expected)
    top = retrieved[:k]
    relevant_ranks = [rank for rank, source in enumerate(top, start=1) if source in expected_set]
    dcg = sum(1.0 / math.log2(rank + 1) for rank in relevant_ranks)
    ideal_count = min(len(expected_set), k)
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_count + 1))
    return {
        "hit": bool(relevant_ranks),
        "recall": len(set(top) & expected_set) / len(expected_set),
        "mrr": 1.0 / relevant_ranks[0] if relevant_ranks else 0.0,
        "ndcg": dcg / idcg if idcg else 0.0,
    }


def percentile(values: list[float], percent: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(percent / 100 * len(ordered)) - 1)
    return round(ordered[index], 3)


def _chroma_where(filters: dict[str, str] | None) -> dict | None:
    if not filters:
        return None
    clauses = [{key: value} for key, value in filters.items() if key in {"scope_key", "source_version"}]
    # tenant_id is an access context; the corpus contains public policies and
    # any tenant-owned policy with that exact tenant ID.
    if filters.get("tenant_id"):
        clauses.append({"$or": [{"scope_key": "public"}, {"tenant_id": filters["tenant_id"]}]})
    if not clauses:
        raise ValueError(f"unsupported metadata filters: {sorted(filters)}")
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


def retrieve_chroma(store: Chroma, vector: list[float], k: int, filters: dict[str, str] | None):
    return store.similarity_search_by_vector_with_relevance_scores(
        vector, k=k, filter=_chroma_where(filters)
    )


def retrieve_pgvector(store: PgVectorPolicyStore, vector: list[float], k: int, filters: dict[str, str] | None):
    tenant_id = filters.get("tenant_id") if filters else None
    return [
        (doc, 1.0 - distance)
        for doc, distance in store.search_vector_with_score(
            vector, k=k, tenant_id=tenant_id, metadata_filter=filters
        )
    ]


def evaluate_store(name: str, cases: list[dict], vectors: list[list[float]], store, k: int):
    records = []
    latencies = []
    for case, vector in zip(cases, vectors, strict=True):
        filters = case.get("metadata_filter")
        started = time.perf_counter()
        matches = (
            retrieve_chroma(store, vector, k, filters)
            if name == "chroma"
            else retrieve_pgvector(store, vector, k, filters)
        )
        latency = (time.perf_counter() - started) * 1000
        latencies.append(latency)
        ids = [str(doc.metadata.get("source_id", "unknown")) for doc, _score in matches]
        metrics = ranking_metrics(case["expected_documents"], ids, k)
        records.append({
            "case_id": case["case_id"], "category": case["category"],
            "query": case["query"], "expected_documents": case["expected_documents"],
            "expected_behavior": case["expected_behavior"], "metadata_filter": filters,
            "retrieved_documents": [
                {"source_id": str(doc.metadata.get("source_id", "unknown")),
                 "title": str(doc.metadata.get("title", "")), "score": round(float(score), 8)}
                for doc, score in matches
            ],
            "metrics": metrics, "retrieval_latency_ms": round(latency, 3),
            "failure_type": "RETRIEVAL" if metrics["hit"] is False else None,
            "answer_evaluated": False,
        })
    labeled = [row for row in records if row["metrics"]["hit"] is not None]
    by_category = {}
    for category in sorted({row["category"] for row in records}):
        group = [row for row in records if row["category"] == category]
        group_labeled = [row for row in group if row["metrics"]["hit"] is not None]
        by_category[category] = {
            "cases": len(group),
            "labeled_cases": len(group_labeled),
            "hit_at_k": sum(row["metrics"]["hit"] for row in group_labeled) / len(group_labeled) if group_labeled else None,
            "macro_recall_at_k": statistics.mean(row["metrics"]["recall"] for row in group_labeled) if group_labeled else None,
        }
    summary = {
        "labeled_cases": len(labeled),
        "unanswerable_diagnostic_cases": len(records) - len(labeled),
        "hit_at_k": sum(row["metrics"]["hit"] for row in labeled) / len(labeled) if labeled else None,
        "macro_recall_at_k": statistics.mean(row["metrics"]["recall"] for row in labeled) if labeled else None,
        "mrr": statistics.mean(row["metrics"]["mrr"] for row in labeled) if labeled else None,
        "ndcg_at_k": statistics.mean(row["metrics"]["ndcg"] for row in labeled) if labeled else None,
        "retrieval_latency_ms": {"p50": percentile(latencies, 50), "p95": percentile(latencies, 95)},
        "bad_case_count": sum(row["failure_type"] is not None for row in records),
        "by_category": by_category,
    }
    return records, summary


def render_markdown(payload: dict) -> str:
    lines = [
        "# Phase 3 OOS Retrieval Evaluation — BGE-M3",
        "",
        f"- Run: `{payload['evaluated_at']}`",
        f"- Dataset: `{payload['dataset']}` ({payload['case_count']} reviewed cases; separate from the 45-case development set)",
        f"- Model: `{payload['embedding_model']}`; dimension {payload['embedding_dimension']}; Top-K={payload['top_k']}",
        f"- Query embedding API: {payload['embedding_metrics']['request_count']} request(s), {payload['embedding_metrics']['total_tokens']} tokens, {payload['embedding_metrics']['total_latency_ms']} ms; cost `{payload['embedding_metrics']['estimated_cost']}` (provider free model; account ledger not queried)",
        "- This run measures retrieval only. No Chat/LLM answer was generated; answer correctness and abstention are not measured.",
        "- OOS outcomes are not merged with the existing 45-case development results.",
        "",
        "| Store | Labeled | Hit@5 | Macro Recall@5 | MRR | nDCG@5 | Retrieval P50/P95 ms | Retrieval Bad Cases |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, summary in payload["stores"].items():
        lines.append(
            f"| {name} | {summary['labeled_cases']} | {summary['hit_at_k']:.1%} | "
            f"{summary['macro_recall_at_k']:.1%} | {summary['mrr']:.3f} | {summary['ndcg_at_k']:.3f} | "
            f"{summary['retrieval_latency_ms']['p50']}/{summary['retrieval_latency_ms']['p95']} | {summary['bad_case_count']} |"
        )
    lines += ["", "## Category metrics", "", "| Store | Category | Labeled | Hit@5 | Macro Recall@5 |", "|---|---|---:|---:|---:|"]
    for name, summary in payload["stores"].items():
        for category, metrics in summary["by_category"].items():
            hit = "N/A" if metrics["hit_at_k"] is None else f"{metrics['hit_at_k']:.1%}"
            recall = "N/A" if metrics["macro_recall_at_k"] is None else f"{metrics['macro_recall_at_k']:.1%}"
            lines.append(f"| {name} | {category} | {metrics['labeled_cases']} | {hit} | {recall} |")
    lines += ["", "## Bad Cases", ""]
    bad = [row for store_rows in payload["records"].values() for row in store_rows if row["failure_type"]]
    if not bad:
        lines.append("No labeled retrieval misses in this screening run.")
    else:
        for row in bad:
            ids = ", ".join(item["source_id"] for item in row["retrieved_documents"]) or "(none)"
            lines.append(f"- **{row['case_id']}** ({row['failure_type']}): {row['query']} — expected {row['expected_documents']}; retrieved {ids}. Root cause is unreviewed; likely retrieval/label issue requires human triage.")
    lines += ["", "## Unanswerable-case diagnostics", "", "These cases have no relevant-document gold label; nearest retrieved results are diagnostic only and do not establish correct abstention. Answer behavior requires a separately authorized Chat-model evaluation.", ""]
    for case in payload["unanswerable_cases"]:
        lines.append(f"- **{case['case_id']}**: `{case['chroma']}` / `{case['pgvector']}`")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--dataset", type=Path, default=PROJECT_ROOT / "data/evaluation/phase3_embedding_oos_v1.draft.json")
    parser.add_argument("--experiment-id", default="phase3-bge-m3-free-v1")
    parser.add_argument("--output-stem", default="bge_m3_oos_v1")
    args = parser.parse_args()
    if args.top_k < 1:
        parser.error("--top-k must be positive")
    load_dotenv()
    settings = get_settings()
    if not settings.database_url or not settings.siliconflow_api_key:
        parser.error("DATABASE_URL and SILICONFLOW_API_KEY are required")
    data = json.loads(args.dataset.read_text(encoding="utf-8"))
    if data.get("status") != "approved_for_evaluation":
        parser.error("dataset must be explicitly marked approved_for_evaluation")
    cases = data["cases"]
    model = "BAAI/bge-m3"
    embeddings = SiliconFlowEmbeddings(
        api_key=settings.siliconflow_api_key, base_url=settings.siliconflow_base_url,
        model=model, expected_dimension=1024,
        timeout_seconds=settings.siliconflow_embedding_timeout_seconds,
        max_retries=settings.siliconflow_embedding_max_retries,
        batch_size=settings.siliconflow_embedding_batch_size,
        price_per_million_tokens=settings.siliconflow_embedding_price_per_million_tokens,
    )
    try:
        vectors = embeddings.embed_documents([case["query"] for case in cases])
        chroma = open_policy_store(settings.vector_store_path, embeddings, embedding_model=model, experiment_id=args.experiment_id)
        pg = PgVectorPolicyStore(get_session_factory(settings), embeddings, embedding_model=model, experiment_id=args.experiment_id)
        chroma_records, chroma_summary = evaluate_store("chroma", cases, vectors, chroma, args.top_k)
        pg_records, pg_summary = evaluate_store("pgvector", cases, vectors, pg, args.top_k)
        metrics = embeddings.metrics_snapshot()
    finally:
        embeddings.close()
    chroma_by_id = {r["case_id"]: r for r in chroma_records}
    pg_by_id = {r["case_id"]: r for r in pg_records}
    payload = {
        "phase": "3.6", "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "dataset": data["dataset_id"], "dataset_status": data["status"],
        "dataset_role": "approved OOS set; not merged with development set",
        "case_count": len(cases), "embedding_model": model, "embedding_dimension": 1024,
        "top_k": args.top_k, "same_query_vectors": True, "retrieval_only": True,
        "embedding_metrics": metrics,
        "stores": {"chroma": chroma_summary, "pgvector": pg_summary},
        "records": {"chroma": chroma_records, "pgvector": pg_records},
        "backend_agreement": {
            "case_count_same_ranked_source_ids": sum(
                [item["source_id"] for item in chroma_by_id[case["case_id"]]["retrieved_documents"]]
                == [item["source_id"] for item in pg_by_id[case["case_id"]]["retrieved_documents"]]
                for case in cases
            ),
            "case_count": len(cases),
            "note": "Scores are backend-specific; agreement compares ranked source IDs only.",
        },
        "unanswerable_cases": [
            {"case_id": case["case_id"],
             "chroma": chroma_by_id[case["case_id"]]["retrieved_documents"],
             "pgvector": pg_by_id[case["case_id"]]["retrieved_documents"]}
            for case in cases if not case["expected_documents"]
        ],
        "note": "No chat generation was called. Unanswerable-case abstention and answer accuracy are unmeasured.",
    }
    out_dir = PROJECT_ROOT / "reports" / "phase3"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{args.output_stem}.json"
    md_path = out_dir / f"{args.output_stem}.md"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(payload), encoding="utf-8")
    print(f"OOS {len(cases)} cases; BGE-M3; same vectors; Top-K={args.top_k}")
    print(json.dumps(payload["stores"], ensure_ascii=False, indent=2))
    print(f"Report: {md_path}\nDetails: {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
