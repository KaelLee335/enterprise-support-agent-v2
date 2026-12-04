"""Compare current Chroma and pgvector on the labeled V1 development queries."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from support_agent.config import PROJECT_ROOT, get_settings
from support_agent.persistence.database import get_session_factory
from support_agent.rag.evaluation import evaluate_cases
from support_agent.rag.index import open_policy_store
from support_agent.rag.pgvector_store import PgVectorPolicyStore
from support_agent.rag.retrieval import create_siliconflow_embeddings


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top-k", type=int, default=settings.rag_top_k)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    if not settings.database_url:
        parser.error("DATABASE_URL must target the dedicated V2.5 development PostgreSQL database")
    cases_path = PROJECT_ROOT / "data" / "evaluation" / "v1_eval_cases.json"
    cases = json.loads(cases_path.read_text(encoding="utf-8"))["cases"]
    scored = [case for case in cases if case.get("required_evidence")]
    if not scored:
        parser.error("the development set has no evidence-labeled cases")

    embeddings = create_siliconflow_embeddings(settings)
    # Embed the exact same labeled queries once; both stores receive identical vectors.
    vectors = embeddings.embed_documents([case["query"] for case in scored])
    if len(vectors) != len(scored):
        raise RuntimeError("Embedding response count does not match labeled query count")
    chroma = open_policy_store(
        settings.vector_store_path,
        embeddings,
        embedding_model=settings.siliconflow_embedding_model,
    )
    pgvector = PgVectorPolicyStore(
        get_session_factory(settings),
        embeddings,
        embedding_model=settings.siliconflow_embedding_model,
    )
    chroma_records, chroma_summary = evaluate_cases(
        scored, store=chroma, embeddings=embeddings, top_k=args.top_k, query_vectors=vectors
    )
    pg_records, pg_summary = evaluate_cases(
        scored, store=pgvector, embeddings=embeddings, top_k=args.top_k, query_vectors=vectors
    )
    output = {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "dataset": "v1_eval_cases.json",
        "dataset_role": "observed development set; not blind holdout",
        "total_cases": len(cases),
        "scored_cases": len(scored),
        "embedding_model": settings.siliconflow_embedding_model,
        "top_k": args.top_k,
        "same_query_vectors": True,
        "retrievers": {
            "chroma": {"summary": chroma_summary, "cases": chroma_records},
            "pgvector": {"summary": pg_summary, "cases": pg_records},
        },
        "metric_note": "Hit/Recall compare source IDs; cosine distances/scores are backend-specific evidence metadata, not probabilities.",
    }
    output_path = args.output or (
        PROJECT_ROOT / "data" / "evaluation" /
        f"v2_chroma_pgvector_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Compared {len(scored)}/{len(cases)} labeled development cases at k={args.top_k}.")
    for name, summary in (("Chroma", chroma_summary), ("pgvector", pg_summary)):
        print(f"{name}: Hit@k={summary['hit_at_k']:.1%}; Macro Recall@k={summary['mean_recall_at_k']:.1%}")
    print(f"Detailed results: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
