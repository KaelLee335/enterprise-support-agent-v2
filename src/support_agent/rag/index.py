from hashlib import sha256
from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

COLLECTION_NAME = "support_agent_policies"


def policy_collection_name(
    embedding_model: str | None = None, *, experiment_id: str | None = None
) -> str:
    if experiment_id is not None and embedding_model is None:
        raise ValueError("experiment_id requires an explicit embedding_model")
    if embedding_model is None:
        return COLLECTION_NAME
    namespace = embedding_model if experiment_id is None else f"{embedding_model}|{experiment_id}"
    model_suffix = sha256(namespace.encode("utf-8")).hexdigest()[:12]
    return f"{COLLECTION_NAME}_{model_suffix}"


def open_policy_store(
    persist_directory: Path,
    embeddings: Embeddings,
    *,
    embedding_model: str | None = None,
    experiment_id: str | None = None,
) -> Chroma:
    return Chroma(
        collection_name=policy_collection_name(embedding_model, experiment_id=experiment_id),
        embedding_function=embeddings,
        persist_directory=str(persist_directory),
    )


def index_policy_documents(
    documents: list[Document],
    persist_directory: Path,
    embeddings: Embeddings,
    *,
    embedding_model: str | None = None,
    experiment_id: str | None = None,
    embedding_dimension: int = 1024,
    precomputed_embeddings: dict[str, list[float]] | None = None,
) -> tuple[Chroma, int]:
    """Upsert changed chunks and remove stale IDs without re-embedding unchanged text."""
    if not documents:
        raise ValueError("No policy chunks found; refusing to clear the existing policy index")
    store = open_policy_store(
        persist_directory,
        embeddings,
        embedding_model=embedding_model,
        experiment_id=experiment_id,
    )
    indexed_documents = []
    for document in documents:
        metadata = dict(document.metadata)
        metadata.setdefault("scope_key", "public")
        if embedding_model is not None:
            metadata["embedding_model"] = embedding_model
        metadata["embedding_dimension"] = embedding_dimension
        if experiment_id is not None:
            metadata["experiment_id"] = experiment_id
        indexed_documents.append(
            Document(page_content=document.page_content, metadata=metadata)
        )
    existing = store.get(include=["metadatas"])
    existing_hashes = {
        doc_id: (metadata or {}).get("chunk_hash")
        for doc_id, metadata in zip(existing["ids"], existing["metadatas"])
    }
    desired_ids = [str(document.metadata["chunk_id"]) for document in indexed_documents]
    desired_set = set(desired_ids)
    stale_ids = [doc_id for doc_id in existing_hashes if doc_id not in desired_set]
    changed = [
        (doc_id, document)
        for doc_id, document in zip(desired_ids, indexed_documents)
        if existing_hashes.get(doc_id) != document.metadata["chunk_hash"]
    ]
    if changed:
        if precomputed_embeddings is None:
            store.add_documents(
                documents=[document for _, document in changed],
                ids=[doc_id for doc_id, _ in changed],
            )
        else:
            missing = [doc_id for doc_id, _ in changed if doc_id not in precomputed_embeddings]
            if missing:
                raise ValueError(f"missing precomputed embeddings for chunk IDs: {missing}")
            vectors = [precomputed_embeddings[doc_id] for doc_id, _ in changed]
            invalid = [
                doc_id
                for (doc_id, _), vector in zip(changed, vectors, strict=True)
                if len(vector) != embedding_dimension
            ]
            if invalid:
                raise ValueError(f"precomputed embeddings must be {embedding_dimension}-dimensional: {invalid}")
            store._collection.upsert(
                ids=[doc_id for doc_id, _ in changed],
                embeddings=vectors,
                documents=[document.page_content for _, document in changed],
                metadatas=[document.metadata for _, document in changed],
            )
    if stale_ids:
        store.delete(ids=stale_ids)
    # Metadata can evolve independently of chunk content. Refresh it without
    # rewriting vectors so isolated experiments remain filterable/reproducible.
    current = store.get(ids=desired_ids, include=["metadatas"])
    current_metadata = dict(zip(current["ids"], current["metadatas"], strict=True))
    for doc_id, document in zip(desired_ids, indexed_documents, strict=True):
        if current_metadata.get(doc_id) != document.metadata:
            store._collection.update(ids=[doc_id], metadatas=[document.metadata])
    return store, len(changed)
