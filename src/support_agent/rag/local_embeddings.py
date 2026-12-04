"""Offline CPU embeddings using BGE-M3's official dense CLS representation."""

from __future__ import annotations

from pathlib import Path

from langchain_core.embeddings import Embeddings


class LocalBgeM3Embeddings(Embeddings):
    """Generate normalized 1024-dimension BGE-M3 dense vectors locally."""

    def __init__(
        self,
        model_name: str = "BAAI/bge-m3",
        *,
        cache_dir: Path,
        local_files_only: bool = False,
        batch_size: int = 4,
    ) -> None:
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer
        except ImportError as exc:  # pragma: no cover - optional runtime dependency
            raise RuntimeError(
                "Install the optional local-rag extra to use local BGE-M3 embeddings"
            ) from exc
        self._torch = torch
        self.model_name = model_name
        self.batch_size = batch_size
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        local_model = self.cache_dir / "bge-m3-local"
        model_source = str(local_model) if local_model.joinpath("config.json").is_file() else model_name
        self._tokenizer = AutoTokenizer.from_pretrained(
            model_source, cache_dir=str(self.cache_dir), local_files_only=local_files_only
        )
        self._model = AutoModel.from_pretrained(
            model_source, cache_dir=str(self.cache_dir), local_files_only=local_files_only
        ).to("cpu").eval()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise ValueError("embedding inputs must be non-empty strings")
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            encoded = self._tokenizer(
                batch,
                padding=True,
                truncation=True,
                max_length=8192,
                return_tensors="pt",
            )
            with self._torch.inference_mode():
                hidden = self._model(**encoded).last_hidden_state[:, 0]
                dense = self._torch.nn.functional.normalize(hidden, p=2, dim=1)
            vectors.extend([[float(value) for value in row] for row in dense.tolist()])
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]
