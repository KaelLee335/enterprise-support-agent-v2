"""使用一个隔离的本地 pgvector 实验空间评测公开资料检索草案。"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import time
from pathlib import Path
from typing import Any

from support_agent.config import get_settings
from support_agent.persistence.database import get_session_factory
from support_agent.rag.local_embeddings import LocalBgeM3Embeddings
from support_agent.rag.pgvector_store import PgVectorPolicyStore


def _unique_source_hits(hits):
    """Keep the first ranked chunk for each labeled source document."""
    unique = []
    seen: set[str] = set()
    for document, score in hits:
        source_id = str(document.metadata["source_id"])
        if source_id not in seen:
            seen.add(source_id)
            unique.append((document, score))
    return unique


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = (len(ordered) - 1) * fraction
    lower = math.floor(index)
    upper = math.ceil(index)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower)


def _dcg(relevant: list[bool], k: int) -> float:
    return sum((1.0 / math.log2(index + 2)) for index, hit in enumerate(relevant[:k]) if hit)


def _metrics(rows: list[dict[str, Any]], k: int) -> dict[str, Any]:
    """Calculate retrieval metrics only where relevance evidence is annotated."""
    labeled = [row for row in rows if row["expected_documents"]]
    context_labeled = [row for row in rows if row["expected_chunks"]]
    return {
        "case_count": len(rows),
        "document_labeled_case_count": len(labeled),
        "chunk_labeled_case_count": len(context_labeled),
        "hit_at_k": statistics.mean(row["hit_at_k"] for row in labeled) if labeled else None,
        "macro_recall_at_k": statistics.mean(row["recall_at_k"] for row in labeled) if labeled else None,
        "context_precision_at_k": statistics.mean(row["context_precision_at_k"] for row in context_labeled) if context_labeled else None,
        "context_recall_at_k": statistics.mean(row["context_recall_at_k"] for row in context_labeled) if context_labeled else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=Path("data/public_eval_cases.jsonl"))
    parser.add_argument("--experiment-id", default="public-ebay-us-v1-zh-bge-m3")
    parser.add_argument("--cache-dir", type=Path, default=Path(r"D:\AI-Tools\model-cache\huggingface"))
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--output", type=Path, default=Path("reports/phase3/public_rag_evaluation.json"))
    args = parser.parse_args()
    if args.top_k < 1:
        parser.error("top-k must be positive")

    settings = get_settings()
    if not settings.database_url:
        parser.error("DATABASE_URL must point to the dedicated esa25 PostgreSQL/pgvector development database")
    cases = [json.loads(line) for line in args.cases.read_text(encoding="utf-8").splitlines() if line.strip()]
    required = {"case_id", "query", "expected_documents", "expected_chunks", "expected_answerability", "expected_platform", "expected_behavior"}
    for case in cases:
        missing = required - case.keys()
        if missing:
            parser.error(f"case {case.get('case_id', '<unknown>')} is missing fields: {sorted(missing)}")
        if case["expected_answerability"] not in {"answerable", "insufficient_evidence", "unanswerable"}:
            parser.error(f"case {case['case_id']} has invalid expected_answerability")
        if bool(case["expected_documents"]) != bool(case["expected_chunks"]):
            parser.error(f"case {case['case_id']} must label documents and chunks together")
    embeddings = LocalBgeM3Embeddings("BAAI/bge-m3", cache_dir=args.cache_dir, local_files_only=True)
    store = PgVectorPolicyStore(
        get_session_factory(settings),
        embeddings,
        embedding_model="BAAI/bge-m3",
        embedding_dimension=1024,
        experiment_id=args.experiment_id,
    )

    rows: list[dict[str, Any]] = []
    latencies: list[float] = []
    for case in cases:
        started = time.perf_counter()
        query_vector = embeddings.embed_query(case["query"])
        platform = case["expected_platform"]
        hits = store.search_vector_with_score(
            query_vector,
            k=args.top_k,
            metadata_filter={"applicable_platform": platform, "batch_id": "public-ebay-us-v1-zh"},
        )
        elapsed_ms = (time.perf_counter() - started) * 1000
        latencies.append(elapsed_ms)
        unique_hits = _unique_source_hits(hits)
        retrieved_chunks = [
            {
                "chunk_id": document.metadata["chunk_id"],
                "document_id": document.metadata["source_id"],
                "distance": round(float(score), 6),
            }
            for document, score in hits
        ]
        retrieved = [str(document.metadata["source_id"]) for document, _ in unique_hits]
        citations = [document.metadata.get("source_url") for document, _ in unique_hits]
        expected = case.get("expected_documents", [])
        expected_chunks = case.get("expected_chunks", [])
        relevant = [source_id in set(expected) for source_id in retrieved]
        matched = len(set(retrieved) & set(expected))
        reciprocal_rank = next((1 / rank for rank, hit in enumerate(relevant, 1) if hit), 0.0)
        ideal = _dcg([True] * min(len(expected), args.top_k), args.top_k)
        ndcg = _dcg(relevant, args.top_k) / ideal if ideal else None
        retrieved_chunk_ids = [item["chunk_id"] for item in retrieved_chunks]
        matched_chunks = len(set(retrieved_chunk_ids) & set(expected_chunks))
        context_precision = matched_chunks / len(retrieved_chunk_ids) if retrieved_chunk_ids else 0.0
        context_recall = matched_chunks / len(expected_chunks) if expected_chunks else None
        rows.append(
            {
                "case_id": case["case_id"],
                "category": case["category"],
                "review_status": case.get("review_status"),
                "query_platform": platform,
                "expected_documents": expected,
                "expected_chunks": expected_chunks,
                "expected_answerability": case["expected_answerability"],
                "expected_platform": platform,
                "scenario_tags": case.get("scenario_tags", []),
                "retrieved_documents": retrieved,
                "retrieved_chunks": retrieved_chunks,
                "retrieved_platforms": sorted({doc.metadata.get("applicable_platform") for doc, _ in hits}),
                "hit_at_k": bool(matched) if expected else None,
                "recall_at_k": matched / len(expected) if expected else None,
                "reciprocal_rank": reciprocal_rank if expected else None,
                "ndcg_at_k": ndcg,
                "context_precision_at_k": context_precision if expected_chunks else None,
                "context_recall_at_k": context_recall,
                "cross_platform_leakage": any(doc.metadata.get("applicable_platform") != platform for doc, _ in hits),
                "citation_source_urls": citations,
                "latency_ms": round(elapsed_ms, 3),
                "generation_answer_check": "not_run_no_chat_model_call",
                "expected_behavior": case.get("expected_behavior"),
            }
        )
        print(f"已完成 {case['case_id']}（{len(rows)}/{len(cases)}）")

    labeled = [row for row in rows if row["expected_documents"]]
    answerable_empty = [row for row in rows if row["expected_answerability"] == "unanswerable"]
    approved = [row for row in rows if row["review_status"] == "user_approved_local_only"]
    unapproved = [row for row in rows if row["review_status"] != "user_approved_local_only"]
    latencies_ms = [row["latency_ms"] for row in rows]
    summary = {
        "batch_id": "public-ebay-us-v1-zh",
        "experiment_id": args.experiment_id,
        "model": "BAAI/bge-m3",
        "model_runtime": "Transformers CPU；BGE-M3 归一化 CLS 稠密向量；未请求外部模型服务",
        "top_k": args.top_k,
        "case_count": len(rows),
        "label_review_status": "user_approved_local_only" if not unapproved else "mixed_approved_and_unreviewed",
        "benchmark_status": "user_approved_observed_not_blind" if not unapproved else "diagnostic_only_pending_review",
        "diagnostic_only": bool(unapproved),
        "approved_case_set_metrics": _metrics(approved, args.top_k),
        "phase3_8_question_set_with_current_labels_metrics": _metrics(rows[:10], args.top_k),
        "unreviewed_diagnostic_metrics": _metrics(unapproved, args.top_k),
        "approved_observed_case_set_metrics": _metrics(rows, args.top_k) if not unapproved else None,
        "labeled_case_count": len(labeled),
        "no_answer_case_count": len(answerable_empty),
        "hit_at_k": sum(row["hit_at_k"] for row in labeled) / len(labeled) if labeled else None,
        "macro_recall_at_k": statistics.mean(row["recall_at_k"] for row in labeled) if labeled else None,
        "mrr": statistics.mean(row["reciprocal_rank"] for row in labeled) if labeled else None,
        "ndcg_at_k": statistics.mean(row["ndcg_at_k"] for row in labeled) if labeled else None,
        "latency_p50_ms": round(_percentile(latencies, 0.5), 3),
        "latency_p95_ms": round(_percentile(latencies, 0.95), 3),
        "latency_mean_ms": round(statistics.mean(latencies_ms), 3) if latencies_ms else 0.0,
        "cross_platform_leakage_count": sum(row["cross_platform_leakage"] for row in rows),
        "provider_api_calls": 0,
        "vector_writes": "索引阶段已完成；本次评测只读",
        "limits": [
            "标签已由用户审核；全部案例参与开发/诊断/回归观察，不能称为盲测或独立样本外成绩。",
            "没有运行 LLM 答案生成，无法评价拒答行为。",
            "该集合仅覆盖当前收录的 eBay.com 美国站公开摘要；跨平台案例验证 metadata 过滤，不验证多平台语料竞争召回。",
            "Context Precision/Recall 只在明确标注 expected_chunks 的案例上计算；未标注/无答案案例不参与该指标。",
            "延迟来自单次本机运行，不构成性能基准。",
        ],
        "cases": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in summary.items() if key != "cases"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
