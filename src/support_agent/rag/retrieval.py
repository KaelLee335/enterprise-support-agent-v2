from dataclasses import dataclass
from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from support_agent.config import Settings, get_settings
from support_agent.rag.index import open_policy_store
from support_agent.rag.query_expansion import build_policy_retrieval_queries
from support_agent.rag.pgvector_store import PgVectorPolicyStore
from support_agent.persistence.database import get_session_factory
from support_agent.rag.siliconflow_embeddings import SiliconFlowEmbeddings


@dataclass(frozen=True)
class RetrievedPolicy:
    source_id: str
    title: str
    content: str
    distance: float


def create_siliconflow_embeddings(settings: Settings | None = None) -> Embeddings:
    settings = settings or get_settings()
    if not settings.siliconflow_api_key:
        raise RuntimeError(
            "SILICONFLOW_API_KEY is missing. Add it to the local .env file before indexing."
        )
    return SiliconFlowEmbeddings(
        model=settings.siliconflow_embedding_model,
        api_key=settings.siliconflow_api_key,
        base_url=settings.siliconflow_base_url,
        expected_dimension=settings.siliconflow_embedding_dimension,
        timeout_seconds=settings.siliconflow_embedding_timeout_seconds,
        max_retries=settings.siliconflow_embedding_max_retries,
        batch_size=settings.siliconflow_embedding_batch_size,
        price_per_million_tokens=settings.siliconflow_embedding_price_per_million_tokens,
    )


def retrieve_policies(
    query: str,
    *,
    store: Chroma | PgVectorPolicyStore,
    top_k: int = 4,
    tenant_id: str | None = None,
) -> list[RetrievedPolicy]:
    if not query.strip():
        raise ValueError("query must not be empty")
    if top_k < 1:
        raise ValueError("top_k must be at least 1")
    retrieval_queries = build_policy_retrieval_queries(query)
    ranked_results = []
    for retrieval_query in retrieval_queries:
        if isinstance(store, PgVectorPolicyStore):
            matches = store.search_with_score(retrieval_query, k=top_k, tenant_id=tenant_id)
        else:
            matches = store.similarity_search_with_score(retrieval_query, k=top_k)
        ranked_results.append(matches)

    # A known compound case has two independent facets. Reciprocal-rank fusion
    # combines their top-k lists without comparing distances across queries.
    fused: dict[tuple[str, str], dict] = {}
    for results in ranked_results:
        for rank, (document, distance) in enumerate(results, start=1):
            source_id = str(document.metadata.get("source_id", "unknown"))
            key = (source_id, document.page_content)
            item = fused.setdefault(key, {"document": document, "distance": float(distance), "rrf": 0.0})
            item["distance"] = min(item["distance"], float(distance))
            item["rrf"] += 1.0 / (60 + rank)
    # Python's stable sort retains the first facet's order for equal RRF scores;
    # do not compare raw distances produced by different query embeddings.
    selected = sorted(fused.values(), key=lambda item: -item["rrf"])[:top_k]
    return [
        RetrievedPolicy(
            source_id=str(item["document"].metadata.get("source_id", "unknown")),
            title=str(item["document"].metadata.get("title", "")),
            content=item["document"].page_content,
            distance=item["distance"],
        )
        for item in selected
    ]


def open_configured_policy_store(
    persist_directory: Path | None = None,
    settings: Settings | None = None,
    embeddings: Embeddings | None = None,
    experiment_id: str | None = None,
) -> Chroma | PgVectorPolicyStore:
    settings = settings or get_settings()
    embeddings = embeddings or create_siliconflow_embeddings(settings)
    if settings.v25_rag_storage_backend == "pgvector":
        return PgVectorPolicyStore(
            get_session_factory(settings),
            embeddings,
            embedding_model=settings.siliconflow_embedding_model,
            experiment_id=experiment_id or "default",
        )
    return open_policy_store(
        persist_directory or settings.vector_store_path,
        embeddings,
        embedding_model=settings.siliconflow_embedding_model,
        experiment_id=experiment_id,
    )
