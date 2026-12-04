"""Dry-run policy indexing preview; explicit flags are required for external writes."""

from __future__ import annotations

import argparse
from pathlib import Path

from support_agent.config import get_settings
from support_agent.persistence.database import get_session_factory
from support_agent.rag.policies import load_policy_documents, split_policy_documents
from support_agent.rag.pgvector_store import PgVectorPolicyStore
from support_agent.rag.retrieval import create_siliconflow_embeddings


def main() -> int:
    parser = argparse.ArgumentParser(description="Preview or explicitly index policy documents into PostgreSQL pgvector.")
    parser.add_argument("--apply", action="store_true", help="write a new immutable policy index revision")
    parser.add_argument(
        "--confirm-external-embedding",
        action="store_true",
        help="confirm that policy text will be sent to the configured Embedding provider",
    )
    parser.add_argument("--policy-dir", type=Path, default=Path("data/policies"))
    parser.add_argument("--experiment-id", default="default")
    args = parser.parse_args()
    if args.apply and not args.confirm_external_embedding:
        parser.error("--apply also requires --confirm-external-embedding")
    settings = get_settings()
    if args.apply and not settings.database_url:
        parser.error("DATABASE_URL must target the dedicated V2.5 development PostgreSQL database")

    sources = load_policy_documents(args.policy_dir)
    chunks = split_policy_documents(
        sources,
        chunk_size=settings.rag_chunk_size,
        chunk_overlap=settings.rag_chunk_overlap,
    )
    if not chunks:
        parser.error("no policy chunks found; refusing an empty index operation")
    print(f"Policy files: {len(sources)}; chunks: {len(chunks)}")
    print(f"Embedding model: {settings.siliconflow_embedding_model}; dimension: 1024")
    print(f"Database configured: yes; apply: {args.apply}")
    if not args.apply:
        print("Dry run only: no database write and no Embedding request performed.")
        return 0
    store = PgVectorPolicyStore(
        get_session_factory(settings),
        create_siliconflow_embeddings(settings),
        embedding_model=settings.siliconflow_embedding_model,
        experiment_id=args.experiment_id,
    )
    result = store.index_documents(
        chunks,
        chunk_size=settings.rag_chunk_size,
        chunk_overlap=settings.rag_chunk_overlap,
        dry_run=False,
    )
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
