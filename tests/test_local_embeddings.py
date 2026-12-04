import pytest

from support_agent.rag.local_embeddings import LocalBgeM3Embeddings


def test_local_bge_m3_rejects_invalid_batch_size_before_loading_model(tmp_path):
    with pytest.raises(ValueError, match="batch_size must be positive"):
        LocalBgeM3Embeddings(cache_dir=tmp_path, batch_size=0)


def test_local_bge_m3_rejects_empty_text_without_loading_model():
    embedder = object.__new__(LocalBgeM3Embeddings)
    with pytest.raises(ValueError, match="non-empty strings"):
        embedder.embed_documents(["  "])
