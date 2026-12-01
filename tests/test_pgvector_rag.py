from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from support_agent.persistence.models import Base, KnowledgeChunk, KnowledgeDocument, Tenant
from support_agent.rag.pgvector_store import PgVectorPolicyStore
from support_agent.rag.evaluation import evaluate_cases
from support_agent.rag.index import index_policy_documents, policy_collection_name
from support_agent.rag.policies import load_policy_documents, split_policy_documents
from support_agent.config import PROJECT_ROOT
from langchain_core.embeddings import Embeddings


class FixedEmbeddings(Embeddings):
    def __init__(self, *, bad_dimension: bool = False) -> None:
        self.bad_dimension = bad_dimension
        self.calls = 0

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * (3 if self.bad_dimension else 1024)
        vector[0 if "refund" in text else 1] = 1.0
        return vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        self.calls += 1
        return self._vector(text)


def chunk(source_id: str, content: str, *, tenant_id: str | None = None) -> Document:
    metadata = {
        "source_id": source_id,
        "source_file": f"{source_id}.md",
        "source_version": "V1",
        "title": f"Policy {source_id}",
        "chunk_id": f"{source_id}-0",
        "chunk_hash": hashlib.sha256(content.encode()).hexdigest(),
    }
    if tenant_id:
        metadata["tenant_id"] = tenant_id
    return Document(page_content=content, metadata=metadata)


@pytest.fixture
def pgvector_test_store(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'pgvector-test.db'}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as session:
        session.add_all(
            [Tenant(tenant_id="tenant-a", display_name="Tenant A"), Tenant(tenant_id="tenant-b", display_name="Tenant B")]
        )
    embedder = FixedEmbeddings()
    store = PgVectorPolicyStore(sessions, embedder, embedding_model="test/bge", embedding_dimension=1024)
    yield store, sessions, embedder
    engine.dispose()


def test_pgvector_index_dry_run_has_no_embedding_or_database_write(pgvector_test_store):
    store, sessions, embedder = pgvector_test_store
    result = store.index_documents([chunk("POL-01", "refund rule")])

    assert result == {"dry_run": True, "documents": 1, "chunks": 1, "embedded": 0}
    assert embedder.calls == 0
    with sessions() as session:
        assert session.scalar(select(KnowledgeDocument)) is None


def test_pgvector_index_is_idempotent_and_search_returns_evidence(pgvector_test_store):
    store, sessions, embedder = pgvector_test_store
    chunks = [chunk("POL-01", "refund timeline"), chunk("POL-02", "return quality")]

    first = store.index_documents(chunks, dry_run=False)
    second = store.index_documents(chunks, dry_run=False)
    found = store.search_with_score("refund timing", k=1)

    assert first["documents"] == 2 and first["chunks"] == 2
    assert second["documents"] == 0 and second["chunks"] == 0
    # One indexing call plus one query call: the unchanged revision was not re-embedded.
    assert embedder.calls == 2
    assert found[0][0].metadata["source_id"] == "POL-01"
    assert found[0][0].page_content == "refund timeline"
    with sessions() as session:
        assert len(session.scalars(select(KnowledgeDocument)).all()) == 2
        assert len(session.scalars(select(KnowledgeChunk)).all()) == 2


def test_pgvector_revision_keeps_old_content_but_only_one_active(pgvector_test_store):
    store, sessions, _ = pgvector_test_store
    original = [chunk("POL-01", "refund timeline")]
    store.index_documents(original, dry_run=False)
    store.index_documents([chunk("POL-01", "refund timeline and payment stages")], dry_run=False)
    reverted = store.index_documents(original, dry_run=False)

    with sessions() as session:
        revisions = session.scalars(
            select(KnowledgeDocument).where(KnowledgeDocument.source_id == "POL-01")
        ).all()
        assert len(revisions) == 2
        assert sum(row.is_active for row in revisions) == 1
        assert len(session.scalars(select(KnowledgeChunk)).all()) == 2
        assert next(row for row in revisions if row.is_active).content_sha256 == original[0].metadata["chunk_hash"]
    assert reverted["reactivated"] == 1
    assert reverted["embedded"] == 0


def test_pgvector_search_filters_other_tenants(pgvector_test_store):
    store, _, _ = pgvector_test_store
    store.index_documents([chunk("PUBLIC", "refund rule")], dry_run=False)
    store.index_documents([chunk("TENANT-A", "refund private", tenant_id="tenant-a")], tenant_id="tenant-a", dry_run=False)
    store.index_documents([chunk("TENANT-B", "refund private", tenant_id="tenant-b")], tenant_id="tenant-b", dry_run=False)

    tenant_a = store.search_with_score("refund", k=10, tenant_id="tenant-a")
    anonymous = store.search_with_score("refund", k=10)
    assert {document.metadata["source_id"] for document, _ in tenant_a} == {"PUBLIC", "TENANT-A"}
    assert {document.metadata["source_id"] for document, _ in anonymous} == {"PUBLIC"}


def test_pgvector_metadata_filter_applies_scope_tenant_and_version(pgvector_test_store):
    store, _, _ = pgvector_test_store
    public_v1 = chunk("PUBLIC-V1", "refund rule")
    tenant_a_v2 = chunk("TENANT-A-V2", "refund rule", tenant_id="tenant-a")
    tenant_a_v2.metadata["source_version"] = "V2"
    tenant_b_v2 = chunk("TENANT-B-V2", "refund rule", tenant_id="tenant-b")
    tenant_b_v2.metadata["source_version"] = "V2"
    store.index_documents([public_v1], dry_run=False)
    store.index_documents([tenant_a_v2], tenant_id="tenant-a", dry_run=False)
    store.index_documents([tenant_b_v2], tenant_id="tenant-b", dry_run=False)

    results = store.search_vector_with_score(
        [1.0] + [0.0] * 1023,
        k=10,
        tenant_id="tenant-a",
        metadata_filter={"source_version": "V2", "tenant_id": "tenant-a"},
    )
    assert {document.metadata["source_id"] for document, _ in results} == {"TENANT-A-V2"}


def test_pgvector_metadata_filter_isolates_platform_and_document_type(pgvector_test_store):
    store, _, _ = pgvector_test_store
    ebay = chunk("EBAY-RET", "return refund policy")
    ebay.metadata.update({"applicable_platform": "eBay.com", "document_type": "official_policy_summary", "batch_id": "public-v1"})
    shopify = chunk("SHOPIFY-RET", "return refund policy")
    shopify.metadata.update({"applicable_platform": "Shopify", "document_type": "official_policy_summary", "batch_id": "public-v1"})
    sop = chunk("EBAY-SOP", "return refund policy")
    sop.metadata.update({"applicable_platform": "eBay.com", "document_type": "official_sop_summary", "batch_id": "public-v1"})
    store.index_documents([ebay, shopify, sop], dry_run=False)

    results = store.search_vector_with_score(
        [1.0] + [0.0] * 1023,
        k=10,
        metadata_filter={"applicable_platform": "eBay.com", "document_type": "official_policy_summary", "batch_id": "public-v1"},
    )

    assert {document.metadata["source_id"] for document, _ in results} == {"EBAY-RET"}
    assert store.search_vector_with_score(
        [1.0] + [0.0] * 1023,
        k=10,
        metadata_filter={"applicable_platform": "Amazon"},
    ) == []


def test_pgvector_rejects_dimension_mismatch_and_bad_query(pgvector_test_store):
    store, _, _ = pgvector_test_store
    bad_store = PgVectorPolicyStore(store.sessions, FixedEmbeddings(bad_dimension=True), embedding_model="test/bge")
    with pytest.raises(ValueError, match="dimension mismatch"):
        bad_store.index_documents([chunk("POL-01", "refund")], dry_run=False)
    with pytest.raises(ValueError, match="query must not be empty"):
        store.search_with_score(" ")


def test_pgvector_requires_the_project_dimension():
    engine = create_engine("sqlite:///:memory:")
    with pytest.raises(ValueError, match="1024-dimensional"):
        PgVectorPolicyStore(sessionmaker(engine), FixedEmbeddings(), embedding_model="test/bge", embedding_dimension=3)
    engine.dispose()


def test_existing_evaluator_accepts_pgvector_store_and_precomputed_query_vectors(pgvector_test_store):
    store, _, embedder = pgvector_test_store
    store.index_documents([chunk("POL-01", "refund timeline")], dry_run=False)
    vector = [1.0] + [0.0] * 1023

    records, summary = evaluate_cases(
        [{"id": "case-1", "category": "refund", "query": "refund", "required_evidence": ["POL-01"]}],
        store=store,
        embeddings=embedder,
        top_k=4,
        query_vectors=[vector],
    )

    assert summary["hit_at_k"] == 1.0
    assert records[0]["retrieved_source_ids"] == ["POL-01"]
    assert embedder.calls == 1  # Only the document was embedded; query vector was shared.


def test_pgvector_keeps_same_model_revisions_in_separate_experiments(pgvector_test_store):
    _, sessions, embedder = pgvector_test_store
    chunks = [chunk("POL-01", "refund timeline")]
    first = PgVectorPolicyStore(sessions, embedder, embedding_model="same/model", experiment_id="qwen-trial")
    second = PgVectorPolicyStore(sessions, embedder, embedding_model="same/model", experiment_id="bge-trial")

    first.index_documents(chunks, dry_run=False)
    second.index_documents(chunks, dry_run=False)
    first_result = first.search_with_score("refund", k=4)
    second_result = second.search_with_score("refund", k=4)

    assert first_result[0][0].metadata["experiment_id"] == "qwen-trial"
    assert second_result[0][0].metadata["experiment_id"] == "bge-trial"
    with sessions() as session:
        documents = session.scalars(select(KnowledgeDocument)).all()
        chunks_in_db = session.scalars(select(KnowledgeChunk)).all()
        assert {row.experiment_id for row in documents} == {"qwen-trial", "bge-trial"}
        assert {row.embedding_model for row in chunks_in_db} == {"same/model"}
        assert {row.embedding_dimension for row in chunks_in_db} == {1024}


def test_pgvector_persists_precomputed_vectors_without_embedding_again(pgvector_test_store):
    store, sessions, embedder = pgvector_test_store
    item = chunk("POL-03", "shared vector")
    vector = [0.25] + [0.0] * 1023

    result = store.index_documents(
        [item], dry_run=False, precomputed_embeddings={"POL-03-0": vector}
    )

    assert result["chunks"] == 1
    assert embedder.calls == 0
    with sessions() as session:
        stored = session.scalar(select(KnowledgeChunk))
        assert stored.embedding == pytest.approx(vector)


def test_pgvector_rejects_missing_precomputed_vector_before_writing(pgvector_test_store):
    store, sessions, embedder = pgvector_test_store
    with pytest.raises(ValueError, match="missing precomputed embeddings"):
        store.index_documents(
            [chunk("POL-03", "shared vector")],
            dry_run=False,
            precomputed_embeddings={},
        )
    assert embedder.calls == 0
    with sessions() as session:
        assert session.scalar(select(KnowledgeChunk)) is None


def test_chroma_experiment_collection_is_isolated_and_records_metadata(tmp_path):
    class TinyEmbeddings(Embeddings):
        def embed_documents(self, texts):
            return [[1.0, 0.0] for _ in texts]
        def embed_query(self, text):
            return [1.0, 0.0]

    sources = load_policy_documents(PROJECT_ROOT / "data" / "policies")
    chunks = split_policy_documents(sources, chunk_size=400, chunk_overlap=0)
    legacy, _ = index_policy_documents(
        chunks, tmp_path / "chroma", TinyEmbeddings(), embedding_model="same/model", embedding_dimension=2
    )
    experiment, _ = index_policy_documents(
        chunks, tmp_path / "chroma", TinyEmbeddings(), embedding_model="same/model",
        experiment_id="qwen-trial", embedding_dimension=2,
    )

    assert legacy._collection.name == policy_collection_name("same/model")
    assert experiment._collection.name == policy_collection_name("same/model", experiment_id="qwen-trial")
    assert legacy._collection.name != experiment._collection.name
    metadata = experiment.get(include=["metadatas"])["metadatas"][0]
    assert metadata["experiment_id"] == "qwen-trial"
    assert metadata["embedding_model"] == "same/model"
    assert metadata["embedding_dimension"] == 2


def test_chroma_persists_precomputed_vectors_without_embedding_again(tmp_path):
    class NoCallEmbeddings(Embeddings):
        def embed_documents(self, texts):
            raise AssertionError("precomputed vectors must bypass the provider")
        def embed_query(self, text):
            raise AssertionError("not used")

    sources = load_policy_documents(PROJECT_ROOT / "data" / "policies")[:2]
    chunks = split_policy_documents(sources, chunk_size=400, chunk_overlap=0)
    model, experiment, dimension = "test/shared", "shared-vectors", 3
    vectors = {
        str(item.metadata["chunk_id"]): [float(i + 1), 0.0, 0.0]
        for i, item in enumerate(chunks)
    }

    store, written = index_policy_documents(
        chunks,
        tmp_path / "precomputed-chroma",
        NoCallEmbeddings(),
        embedding_model=model,
        experiment_id=experiment,
        embedding_dimension=dimension,
        precomputed_embeddings=vectors,
    )
    stored = store.get(include=["embeddings", "metadatas"])
    actual = dict(zip(stored["ids"], stored["embeddings"], strict=True))

    assert written == len(chunks)
    for chunk_id, vector in vectors.items():
        assert actual[chunk_id] == pytest.approx(vector)


def test_chroma_rejects_wrong_precomputed_dimension_before_write(tmp_path):
    item = chunk("POL-03", "shared vector")
    with pytest.raises(ValueError, match="must be 3-dimensional"):
        index_policy_documents(
            [item],
            tmp_path / "wrong-dimension-chroma",
            FixedEmbeddings(),
            embedding_model="test/shared",
            experiment_id="dimension-check",
            embedding_dimension=3,
            precomputed_embeddings={"POL-03-0": [0.0, 1.0]},
        )
