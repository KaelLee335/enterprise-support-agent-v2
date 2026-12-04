"""Index the synthetic policy corpus in isolated, model-specific stores."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.engine import make_url

from support_agent.config import PROJECT_ROOT, get_settings
from support_agent.persistence.database import get_session_factory
from support_agent.persistence.models import KnowledgeChunk, KnowledgeDocument
from support_agent.rag.index import index_policy_documents, open_policy_store
from support_agent.rag.pgvector_store import PgVectorPolicyStore
from support_agent.rag.policies import load_policy_documents, split_policy_documents
from support_agent.rag.siliconflow_embeddings import SiliconFlowEmbeddings


DEFAULT_MODEL = "BAAI/bge-m3"
DEFAULT_EXPERIMENT = "phase3-bge-m3-free-v1"
DIMENSION = 1024


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--experiment-id", default=DEFAULT_EXPERIMENT)
    parser.add_argument("--apply", action="store_true", help="generate vectors and write experiment stores")
    parser.add_argument(
        "--confirm-external-embedding",
        action="store_true",
        help="confirm synthetic policy documents will be sent to SiliconFlow",
    )
    args = parser.parse_args()
    if args.apply and not args.confirm_external_embedding:
        parser.error("--apply requires --confirm-external-embedding")
    if not args.experiment_id.strip():
        parser.error("experiment ID must not be empty")

    load_dotenv()
    settings = get_settings()
    if args.apply and not settings.database_url:
        parser.error("DATABASE_URL must target the dedicated esa25 experiment database")
    if args.apply:
        database_url = make_url(settings.database_url or "")
        if database_url.host not in {"localhost", "127.0.0.1"} or database_url.database != "esa25":
            parser.error("--apply is restricted to the dedicated local esa25 development database")
    if args.apply and not settings.siliconflow_api_key:
        parser.error("SILICONFLOW_API_KEY is required for --apply")

    policy_dir = PROJECT_ROOT / "data" / "policies"
    sources = load_policy_documents(policy_dir)
    chunks = split_policy_documents(
        sources,
        chunk_size=settings.rag_chunk_size,
        chunk_overlap=settings.rag_chunk_overlap,
    )
    if not chunks:
        parser.error("no policy chunks found; refusing an empty index operation")
    print(f"Policy files={len(sources)} chunks={len(chunks)} model={args.model} dimension={DIMENSION}")
    print(f"experiment_id={args.experiment_id} apply={args.apply}")
    if not args.apply:
        print("Dry run: no provider request and no vector-store write.")
        return 0

    sessions = get_session_factory(settings)
    embeddings = SiliconFlowEmbeddings(
        api_key=settings.siliconflow_api_key or "",
        base_url=settings.siliconflow_base_url,
        model=args.model,
        expected_dimension=DIMENSION,
        timeout_seconds=settings.siliconflow_embedding_timeout_seconds,
        max_retries=settings.siliconflow_embedding_max_retries,
        batch_size=settings.siliconflow_embedding_batch_size,
        price_per_million_tokens=settings.siliconflow_embedding_price_per_million_tokens,
    )
    try:
        # Generate each chunk vector once, then persist the exact same vectors
        # into the isolated Chroma and pgvector namespaces.
        vectors = embeddings.embed_documents([chunk.page_content for chunk in chunks])
        if len(vectors) != len(chunks) or any(len(vector) != DIMENSION for vector in vectors):
            raise RuntimeError("provider vector count/dimension validation failed")
        vectors_by_chunk_id = {
            str(chunk.metadata["chunk_id"]): vector
            for chunk, vector in zip(chunks, vectors, strict=True)
        }

        pg_store = PgVectorPolicyStore(
            sessions,
            embeddings,
            embedding_model=args.model,
            embedding_dimension=DIMENSION,
            experiment_id=args.experiment_id,
        )
        pg_result = pg_store.index_documents(
            chunks,
            chunk_size=settings.rag_chunk_size,
            chunk_overlap=settings.rag_chunk_overlap,
            dry_run=False,
            precomputed_embeddings=vectors_by_chunk_id,
        )
        _, chroma_written = index_policy_documents(
            chunks,
            settings.vector_store_path,
            embeddings,
            embedding_model=args.model,
            experiment_id=args.experiment_id,
            embedding_dimension=DIMENSION,
            precomputed_embeddings=vectors_by_chunk_id,
        )
        chroma = open_policy_store(
            settings.vector_store_path,
            embeddings,
            embedding_model=args.model,
            experiment_id=args.experiment_id,
        )
        with sessions() as session:
            pg_doc_count = len(session.scalars(select(KnowledgeDocument.document_id).where(
                KnowledgeDocument.experiment_id == args.experiment_id,
                KnowledgeDocument.embedding_model == args.model,
            )).all())
            pg_chunk_count = len(session.scalars(select(KnowledgeChunk.chunk_id).where(
                KnowledgeChunk.experiment_id == args.experiment_id,
                KnowledgeChunk.embedding_model == args.model,
            )).all())
        metrics = embeddings.metrics_snapshot()
    finally:
        embeddings.close()

    result = {
        "phase": "3.4",
        "indexed_at": datetime.now(timezone.utc).isoformat(),
        "experiment_id": args.experiment_id,
        "embedding_model": args.model,
        "embedding_dimension": DIMENSION,
        "policy_files": len(sources),
        "chunks": len(chunks),
        "same_vectors_written_to_both_stores": True,
        "pgvector": {"result": pg_result, "documents": pg_doc_count, "chunks": pg_chunk_count},
        "chroma": {"collection": chroma._collection.name, "written": chroma_written, "count": chroma._collection.count()},
        "embedding_metrics": metrics,
        "data_scope": "fictional after-sales policy documents only",
    }
    report_path = PROJECT_ROOT / "reports" / "phase3" / f"index_{args.experiment_id}.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"Index report: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
