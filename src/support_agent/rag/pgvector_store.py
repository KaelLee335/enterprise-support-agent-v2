"""PostgreSQL/pgvector policy store, kept opt-in beside the Chroma backend."""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from sqlalchemy import cast, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session, sessionmaker

from support_agent.persistence.models import KnowledgeChunk, KnowledgeDocument

EMBEDDING_DIMENSION = 1024
CHUNKER_VERSION = "recursive-character-400-0-v1"


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class PgVectorPolicyStore:
    """Small adapter with the same evidence contract as the existing Chroma path."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        embeddings: Embeddings,
        *,
        embedding_model: str,
        embedding_dimension: int = EMBEDDING_DIMENSION,
        experiment_id: str = "default",
    ) -> None:
        if not embedding_model.strip():
            raise ValueError("embedding_model must not be empty")
        if embedding_dimension != EMBEDDING_DIMENSION:
            raise ValueError(f"policy vectors must be {EMBEDDING_DIMENSION}-dimensional")
        self.sessions = sessions
        self.embeddings = embeddings
        self.embedding_model = embedding_model
        self.embedding_dimension = embedding_dimension
        if not experiment_id.strip():
            raise ValueError("experiment_id must not be empty")
        self.experiment_id = experiment_id

    def index_documents(
        self,
        chunks: list[Document],
        *,
        tenant_id: str | None = None,
        chunk_size: int = 400,
        chunk_overlap: int = 0,
        dry_run: bool = True,
        precomputed_embeddings: dict[str, list[float]] | None = None,
    ) -> dict[str, int | bool]:
        """Embed and version chunks only when explicitly called with dry_run=False.

        Existing revisions are immutable. Repeating the same revision is a no-op;
        a new revision deactivates the previous active revision for that source.
        """
        if not chunks:
            raise ValueError("No policy chunks found; refusing an empty index operation")
        if chunk_size < 1 or chunk_overlap < 0 or chunk_overlap >= chunk_size:
            raise ValueError("invalid chunker settings")
        for item in chunks:
            if not item.page_content.strip():
                raise ValueError("policy chunks must not be empty")
            for key in ("source_id", "source_file", "title", "source_version", "chunk_id", "chunk_hash"):
                if not item.metadata.get(key):
                    raise ValueError(f"policy chunk is missing metadata: {key}")
            if _sha256(item.page_content) != item.metadata["chunk_hash"]:
                raise ValueError(f"chunk hash mismatch for {item.metadata['chunk_id']}")
        if dry_run:
            return {"dry_run": True, "documents": len({item.metadata['source_id'] for item in chunks}), "chunks": len(chunks), "embedded": 0}

        grouped: dict[str, list[Document]] = defaultdict(list)
        for item in chunks:
            grouped[str(item.metadata["source_id"])].append(item)
        scope_key = f"tenant:{tenant_id}" if tenant_id else "public"
        chunker_version = f"recursive-character-{chunk_size}-{chunk_overlap}-v1"
        plans: list[tuple[str, list[Document], Document, str, str]] = []
        reactivations: list[tuple[str, str]] = []
        unchanged = 0
        # Read-only preflight avoids sending unchanged policy text to the provider.
        with self.sessions() as session:
            for source_id, source_chunks in grouped.items():
                first = source_chunks[0]
                content_hash = str(first.metadata.get("content_sha256") or _sha256("\n".join(item.page_content for item in source_chunks)))
                document_id = _sha256("|".join((scope_key, self.experiment_id, source_id, content_hash, self.embedding_model, chunker_version)))[:40]
                existing = session.get(KnowledgeDocument, document_id)
                if existing:
                    stored_hashes = set(session.scalars(
                        select(KnowledgeChunk.chunk_sha256).where(KnowledgeChunk.document_id == document_id)
                    ).all())
                    if stored_hashes != {str(item.metadata["chunk_hash"]) for item in source_chunks}:
                        raise RuntimeError(f"stored chunks are incomplete for {source_id}; refusing overwrite")
                    if existing.is_active:
                        unchanged += 1
                    else:
                        reactivations.append((source_id, document_id))
                    continue
                plans.append((source_id, source_chunks, first, content_hash, document_id))

        pending_chunks = [item for _, source_chunks, _, _, _ in plans for item in source_chunks]
        if precomputed_embeddings is None:
            vectors = self.embeddings.embed_documents([item.page_content for item in pending_chunks]) if pending_chunks else []
        else:
            missing = [
                str(item.metadata["chunk_id"])
                for item in pending_chunks
                if str(item.metadata["chunk_id"]) not in precomputed_embeddings
            ]
            if missing:
                raise ValueError(f"missing precomputed embeddings for chunk IDs: {missing}")
            vectors = [
                precomputed_embeddings[str(item.metadata["chunk_id"])]
                for item in pending_chunks
            ]
        if len(vectors) != len(pending_chunks):
            raise ValueError("embedding response count does not match chunk count")
        for vector in vectors:
            if len(vector) != self.embedding_dimension:
                raise ValueError(
                    f"embedding dimension mismatch: expected {self.embedding_dimension}, got {len(vector)}"
                )
        vector_cursor = 0
        vectors_by_source: dict[str, list[list[float]]] = {}
        for source_id, source_chunks, _, _, _ in plans:
            stop = vector_cursor + len(source_chunks)
            vectors_by_source[source_id] = [
                [float(x) for x in vector] for vector in vectors[vector_cursor:stop]
            ]
            vector_cursor = stop
        created_documents = created_chunks = 0
        reactivated = 0
        with self.sessions.begin() as session:
            for source_id, document_id in reactivations:
                active = session.scalars(
                    select(KnowledgeDocument).where(
                        KnowledgeDocument.scope_key == scope_key,
                        KnowledgeDocument.experiment_id == self.experiment_id,
                        KnowledgeDocument.source_id == source_id,
                        KnowledgeDocument.embedding_model == self.embedding_model,
                        KnowledgeDocument.is_active.is_(True),
                    )
                ).all()
                for previous in active:
                    previous.is_active = False
                if active:
                    session.flush()
                revision = session.get(KnowledgeDocument, document_id)
                if revision is None:
                    raise RuntimeError(f"stored revision disappeared for {source_id}")
                revision.is_active = True
                reactivated += 1
            for source_id, source_chunks, first, content_hash, document_id in plans:
                # Recheck after embedding to avoid replacing a revision created concurrently.
                if session.get(KnowledgeDocument, document_id):
                    continue
                active = session.scalars(
                    select(KnowledgeDocument).where(
                        KnowledgeDocument.scope_key == scope_key,
                        KnowledgeDocument.experiment_id == self.experiment_id,
                        KnowledgeDocument.source_id == source_id,
                        KnowledgeDocument.embedding_model == self.embedding_model,
                        KnowledgeDocument.is_active.is_(True),
                    )
                ).all()
                for previous in active:
                    previous.is_active = False
                if active:
                    session.flush()
                record = KnowledgeDocument(
                    document_id=document_id,
                    tenant_id=tenant_id,
                    scope_key=scope_key,
                    experiment_id=self.experiment_id,
                    source_id=source_id,
                    source_version=str(first.metadata["source_version"]),
                    source_file=str(first.metadata["source_file"]),
                    title=str(first.metadata["title"]),
                    content_sha256=content_hash,
                    embedding_model=self.embedding_model,
                    embedding_dimension=self.embedding_dimension,
                    chunker_version=chunker_version,
                    chunk_size=chunk_size,
                    chunk_overlap=chunk_overlap,
                    is_active=True,
                    metadata_json=json.dumps(
                        {key: value for key, value in first.metadata.items() if key not in {"chunk_id", "chunk_hash", "start_index", "content_sha256"}},
                        ensure_ascii=False,
                        sort_keys=True,
                    ),
                )
                session.add(record)
                session.flush()
                for index, (item, vector) in enumerate(zip(source_chunks, vectors_by_source[source_id], strict=True)):
                    session.add(
                        KnowledgeChunk(
                            chunk_id=f"{document_id}:{index}",
                            document_id=document_id,
                            chunk_index=index,
                            experiment_id=self.experiment_id,
                            embedding_model=self.embedding_model,
                            embedding_dimension=self.embedding_dimension,
                            chunk_sha256=str(item.metadata["chunk_hash"]),
                            content=item.page_content,
                            embedding=vector,
                        )
                    )
                    created_chunks += 1
                created_documents += 1
        return {
            "dry_run": False,
            "documents": created_documents,
            "chunks": created_chunks,
            "embedded": len(pending_chunks),
            "unchanged": unchanged,
            "reactivated": reactivated,
        }

    def search_with_score(
        self, query: str, *, k: int = 4, tenant_id: str | None = None
    ) -> list[tuple[Document, float]]:
        if not query.strip():
            raise ValueError("query must not be empty")
        if k < 1:
            raise ValueError("k must be at least 1")
        vector = self.embeddings.embed_query(query)
        if len(vector) != self.embedding_dimension:
            raise ValueError(
                f"query embedding dimension mismatch: expected {self.embedding_dimension}, got {len(vector)}"
            )
        return self.search_vector_with_score(vector, k=k, tenant_id=tenant_id)

    def search_vector_with_score(
        self,
        vector: list[float],
        *,
        k: int = 4,
        tenant_id: str | None = None,
        metadata_filter: dict[str, str] | None = None,
    ) -> list[tuple[Document, float]]:
        if k < 1:
            raise ValueError("k must be at least 1")
        if len(vector) != self.embedding_dimension:
            raise ValueError(
                f"query embedding dimension mismatch: expected {self.embedding_dimension}, got {len(vector)}"
            )
        distance = KnowledgeChunk.embedding.cosine_distance(vector)
        scope_filter = KnowledgeDocument.tenant_id.is_(None)
        if tenant_id:
            scope_filter = scope_filter | (KnowledgeDocument.tenant_id == tenant_id)
        filters = metadata_filter or {}
        allowed_filters = {
            "scope_key", "source_version", "tenant_id", "applicable_platform",
            "document_type", "batch_id", "jurisdiction",
        }
        unknown_filters = set(filters) - allowed_filters
        if unknown_filters:
            raise ValueError(f"unsupported metadata filters: {sorted(unknown_filters)}")
        if filters.get("scope_key"):
            scope_filter = scope_filter & (KnowledgeDocument.scope_key == filters["scope_key"])
        if filters.get("tenant_id"):
            scope_filter = scope_filter & (
                KnowledgeDocument.tenant_id.is_(None)
                | (KnowledgeDocument.tenant_id == filters["tenant_id"])
            )
        conditions = [
            KnowledgeDocument.is_active.is_(True),
            KnowledgeDocument.experiment_id == self.experiment_id,
            KnowledgeDocument.embedding_model == self.embedding_model,
            KnowledgeDocument.embedding_dimension == self.embedding_dimension,
            KnowledgeChunk.experiment_id == self.experiment_id,
            KnowledgeChunk.embedding_model == self.embedding_model,
            KnowledgeChunk.embedding_dimension == self.embedding_dimension,
            scope_filter,
        ]
        with self.sessions() as session:
            dialect = session.bind.dialect.name if session.bind is not None else ""
            for key in ("applicable_platform", "document_type", "batch_id", "jurisdiction"):
                if not filters.get(key):
                    continue
                if dialect == "postgresql":
                    conditions.append(cast(KnowledgeDocument.metadata_json, JSONB)[key].astext == filters[key])
                elif dialect == "sqlite":
                    conditions.append(func.json_extract(KnowledgeDocument.metadata_json, f"$.{key}") == filters[key])
                else:
                    raise ValueError(f"metadata JSON filters are unsupported for dialect: {dialect}")
            if filters.get("source_version"):
                conditions.append(KnowledgeDocument.source_version == filters["source_version"])
            base_statement = (
                select(KnowledgeChunk, KnowledgeDocument)
                .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.document_id)
                .where(*conditions)
            )
            if dialect == "sqlite":
                # SQLite is only a deterministic unit-test adapter; production
                # PostgreSQL always executes cosine distance inside SQL.
                candidates = session.execute(base_statement).all()
                rows = sorted(
                    ((chunk, source, _cosine_distance(chunk.embedding, vector)) for chunk, source in candidates),
                    key=lambda row: (row[2], row[0].chunk_id),
                )[:k]
            else:
                statement = (
                    select(KnowledgeChunk, KnowledgeDocument, distance.label("distance"))
                    .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.document_id)
                    .where(*conditions)
                    .order_by(distance.asc(), KnowledgeChunk.chunk_id.asc())
                    .limit(k)
                )
                rows = session.execute(statement).all()
        results: list[tuple[Document, float]] = []
        for chunk, source, score in rows:
            metadata: dict[str, Any] = json.loads(source.metadata_json or "{}")
            metadata.update(
                {
                    "source_id": source.source_id,
                    "source_file": source.source_file,
                    "source_version": source.source_version,
                    "title": source.title,
                    "experiment_id": source.experiment_id,
                    "embedding_model": chunk.embedding_model,
                    "embedding_dimension": chunk.embedding_dimension,
                    "document_id": source.document_id,
                    "chunk_id": chunk.chunk_id,
                    "chunk_hash": chunk.chunk_sha256,
                    "tenant_id": source.tenant_id,
                }
            )
            results.append((Document(page_content=chunk.content, metadata=metadata), float(score)))
        return results

    def similarity_search_by_vector_with_relevance_scores(
        self, embedding: list[float], *, k: int = 4, tenant_id: str | None = None
    ) -> list[tuple[Document, float]]:
        """LangChain-shaped compatibility for the existing retrieval evaluator."""
        return [
            (document, 1.0 - distance)
            for document, distance in self.search_vector_with_score(
                embedding, k=k, tenant_id=tenant_id
            )
        ]


def _cosine_distance(left: list[float], right: list[float]) -> float:
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 1.0
    similarity = sum(a * b for a, b in zip(left, right, strict=True)) / (left_norm * right_norm)
    return 1.0 - max(-1.0, min(1.0, similarity))
