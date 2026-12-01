"""Instrumented OpenAI-compatible Embedding client for SiliconFlow.

This adapter implements LangChain's ``Embeddings`` protocol, but sends requests
with the project's direct ``httpx`` dependency so provider usage and retries are
observable. It never logs request text or credentials.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable

import httpx
from langchain_core.embeddings import Embeddings

logger = logging.getLogger(__name__)


class EmbeddingRequestError(RuntimeError):
    """Sanitized provider error that does not include headers, key, or input text."""


class EmbeddingDimensionError(EmbeddingRequestError):
    pass


@dataclass
class _Metrics:
    request_count: int = 0
    failed_request_count: int = 0
    retry_count: int = 0
    response_count: int = 0
    usage_missing_count: int = 0
    prompt_tokens: int = 0
    total_tokens: int = 0
    total_latency_ms: float = 0.0


class SiliconFlowEmbeddings(Embeddings):
    """Batched SiliconFlow Embeddings with bounded retry and usage metrics."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.siliconflow.cn/v1",
        model: str,
        expected_dimension: int = 1024,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        batch_size: int = 32,
        price_per_million_tokens: float | None = None,
        client: Any | None = None,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        if not api_key:
            raise ValueError("SiliconFlow API key is required")
        if not model.strip():
            raise ValueError("Embedding model ID must not be empty")
        if expected_dimension < 1:
            raise ValueError("expected_dimension must be positive")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if max_retries < 0 or max_retries > 5:
            raise ValueError("max_retries must be between 0 and 5")
        if batch_size < 1 or batch_size > 128:
            raise ValueError("batch_size must be between 1 and 128")
        if price_per_million_tokens is not None and price_per_million_tokens < 0:
            raise ValueError("price_per_million_tokens cannot be negative")
        self.model = model
        self.expected_dimension = expected_dimension
        self.max_retries = max_retries
        self.batch_size = batch_size
        self.price_per_million_tokens = (
            Decimal(str(price_per_million_tokens))
            if price_per_million_tokens is not None
            else None
        )
        self._sleeper = sleeper
        self._lock = threading.Lock()
        self._metrics = _Metrics()
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=timeout_seconds)
        self._url = f"{base_url.rstrip('/')}/embeddings"
        self._headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise ValueError("embedding inputs must be non-empty strings")
        result: list[list[float]] = []
        for offset in range(0, len(texts), self.batch_size):
            result.extend(self._embed_batch(texts[offset : offset + self.batch_size]))
        return result

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        payload = {"model": self.model, "input": texts, "encoding_format": "float"}
        for attempt in range(self.max_retries + 1):
            started = time.perf_counter()
            with self._lock:
                self._metrics.request_count += 1
            try:
                response = self._client.post(self._url, headers=self._headers, json=payload)
                elapsed_ms = (time.perf_counter() - started) * 1000
                with self._lock:
                    self._metrics.total_latency_ms += elapsed_ms
                if response.status_code >= 400:
                    status = response.status_code
                    if self._is_retryable_status(status) and attempt < self.max_retries:
                        with self._lock:
                            self._metrics.failed_request_count += 1
                            self._metrics.retry_count += 1
                        delay = self._retry_delay(response, attempt)
                        logger.warning(
                            "SiliconFlow embedding retry",
                            extra={"model": self.model, "http_status": status, "retry": attempt + 1, "delay_seconds": delay},
                        )
                        self._sleeper(delay)
                        continue
                    with self._lock:
                        self._metrics.failed_request_count += 1
                    raise EmbeddingRequestError(f"SiliconFlow Embedding request failed (HTTP {status})")
                try:
                    body = response.json()
                    vectors = self._parse_vectors(body, len(texts))
                except EmbeddingDimensionError:
                    with self._lock:
                        self._metrics.failed_request_count += 1
                    raise
                except EmbeddingRequestError:
                    with self._lock:
                        self._metrics.failed_request_count += 1
                    raise
                except (ValueError, TypeError, KeyError, IndexError) as exc:
                    with self._lock:
                        self._metrics.failed_request_count += 1
                    raise EmbeddingRequestError("SiliconFlow Embedding response has an invalid shape") from exc
                self._record_usage(body)
                logger.info(
                    "SiliconFlow embedding completed",
                    extra={"model": self.model, "batch_size": len(texts), "latency_ms": round(elapsed_ms, 2)},
                )
                return vectors
            except EmbeddingRequestError:
                raise
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                elapsed_ms = (time.perf_counter() - started) * 1000
                with self._lock:
                    self._metrics.total_latency_ms += elapsed_ms
                    self._metrics.failed_request_count += 1
                    if attempt < self.max_retries:
                        self._metrics.retry_count += 1
                if attempt >= self.max_retries:
                    raise EmbeddingRequestError(
                        f"SiliconFlow Embedding transport failed ({type(exc).__name__})"
                    ) from exc
                delay = min(0.5 * (2**attempt), 4.0)
                logger.warning(
                    "SiliconFlow embedding transport retry",
                    extra={"model": self.model, "error_type": type(exc).__name__, "retry": attempt + 1, "delay_seconds": delay},
                )
                self._sleeper(delay)
        raise AssertionError("unreachable retry state")

    def _parse_vectors(self, body: Any, expected_count: int) -> list[list[float]]:
        data = body.get("data") if isinstance(body, dict) else None
        if not isinstance(data, list) or len(data) != expected_count:
            raise EmbeddingRequestError("SiliconFlow Embedding response count does not match request")
        vectors: list[list[float] | None] = [None] * expected_count
        for fallback_index, item in enumerate(data):
            if not isinstance(item, dict):
                raise EmbeddingRequestError("SiliconFlow Embedding response item is invalid")
            index = item.get("index", fallback_index)
            raw_vector = item.get("embedding")
            if not isinstance(index, int) or index < 0 or index >= expected_count:
                raise EmbeddingRequestError("SiliconFlow Embedding response index is invalid")
            if vectors[index] is not None or not isinstance(raw_vector, list):
                raise EmbeddingRequestError("SiliconFlow Embedding response ordering is invalid")
            if len(raw_vector) != self.expected_dimension:
                raise EmbeddingDimensionError(
                    f"Embedding dimension mismatch for {self.model}: expected {self.expected_dimension}, got {len(raw_vector)}"
                )
            try:
                vectors[index] = [float(value) for value in raw_vector]
            except (TypeError, ValueError) as exc:
                raise EmbeddingRequestError("SiliconFlow Embedding vector contains non-numeric values") from exc
        if any(vector is None for vector in vectors):
            raise EmbeddingRequestError("SiliconFlow Embedding response omitted an input")
        return [vector for vector in vectors if vector is not None]

    def _record_usage(self, body: dict[str, Any]) -> None:
        usage = body.get("usage")
        with self._lock:
            self._metrics.response_count += 1
            if not isinstance(usage, dict):
                self._metrics.usage_missing_count += 1
                return
            prompt_tokens = usage.get("prompt_tokens")
            total_tokens = usage.get("total_tokens")
            if isinstance(prompt_tokens, int) and prompt_tokens >= 0:
                self._metrics.prompt_tokens += prompt_tokens
            else:
                self._metrics.usage_missing_count += 1
            if isinstance(total_tokens, int) and total_tokens >= 0:
                self._metrics.total_tokens += total_tokens

    @staticmethod
    def _is_retryable_status(status: int) -> bool:
        return status == 429 or status in {500, 502, 503, 504}

    @staticmethod
    def _retry_delay(response: httpx.Response, attempt: int) -> float:
        raw = response.headers.get("Retry-After", "")
        try:
            return max(0.0, min(float(raw), 10.0))
        except (TypeError, ValueError):
            return min(0.5 * (2**attempt), 4.0)

    def metrics_snapshot(self) -> dict[str, int | float | str | None]:
        with self._lock:
            metrics = _Metrics(**vars(self._metrics))
        estimated_cost = None
        if self.price_per_million_tokens is not None:
            estimated_cost = float(
                Decimal(metrics.total_tokens) * self.price_per_million_tokens / Decimal(1_000_000)
            )
        return {
            "provider": "siliconflow",
            "model": self.model,
            "dimension": self.expected_dimension,
            "request_count": metrics.request_count,
            "failed_request_count": metrics.failed_request_count,
            "retry_count": metrics.retry_count,
            "response_count": metrics.response_count,
            "usage_missing_count": metrics.usage_missing_count,
            "prompt_tokens": metrics.prompt_tokens,
            "total_tokens": metrics.total_tokens,
            "total_latency_ms": round(metrics.total_latency_ms, 3),
            "estimated_cost": estimated_cost,
            "cost_rate_source": "configured price per million tokens" if self.price_per_million_tokens is not None else None,
        }

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
