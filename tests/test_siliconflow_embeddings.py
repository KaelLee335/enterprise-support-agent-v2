from __future__ import annotations

import logging

import pytest

from support_agent.rag.siliconflow_embeddings import (
    EmbeddingDimensionError,
    EmbeddingRequestError,
    SiliconFlowEmbeddings,
)


class FakeResponse:
    def __init__(self, status_code=200, body=None, headers=None):
        self.status_code = status_code
        self._body = body or {}
        self.headers = headers or {}

    def json(self):
        return self._body


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def post(self, url, *, headers, json):
        self.requests.append((url, headers, json))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def embedding_response(input_count, *, dimension=2, usage=None, reverse=False):
    indices = list(range(input_count))
    if reverse:
        indices.reverse()
    return FakeResponse(
        body={
            "data": [
                {"index": index, "embedding": [float(index + 1)] * dimension}
                for index in indices
            ],
            **({"usage": usage} if usage is not None else {}),
        }
    )


def adapter(client, **kwargs):
    kwargs.setdefault("sleeper", lambda _delay: None)
    return SiliconFlowEmbeddings(
        api_key="not-a-real-key",
        base_url="https://api.siliconflow.cn/v1/",
        model="Qwen/Qwen3-Embedding-0.6B",
        expected_dimension=2,
        client=client,
        **kwargs,
    )


def test_batches_preserve_input_order_and_capture_usage_latency_and_cost():
    client = FakeClient(
        [
            embedding_response(2, usage={"prompt_tokens": 8, "total_tokens": 8}, reverse=True),
            embedding_response(1, usage={"prompt_tokens": 4, "total_tokens": 4}),
        ]
    )
    embeddings = adapter(client, batch_size=2, price_per_million_tokens=0.2)

    vectors = embeddings.embed_documents(["one", "two", "three"])
    metrics = embeddings.metrics_snapshot()

    assert vectors == [[1.0, 1.0], [2.0, 2.0], [1.0, 1.0]]
    assert [request[0] for request in client.requests] == [
        "https://api.siliconflow.cn/v1/embeddings",
        "https://api.siliconflow.cn/v1/embeddings",
    ]
    assert all(request[1]["Authorization"] == "Bearer not-a-real-key" for request in client.requests)
    assert metrics["request_count"] == 2
    assert metrics["failed_request_count"] == 0
    assert metrics["prompt_tokens"] == 12
    assert metrics["total_tokens"] == 12
    assert metrics["estimated_cost"] == pytest.approx(0.0000024)
    assert metrics["total_latency_ms"] >= 0


def test_429_retries_with_retry_after_and_records_failed_attempt():
    client = FakeClient(
        [
            FakeResponse(status_code=429, headers={"Retry-After": "0.25"}),
            embedding_response(1, usage={"prompt_tokens": 1, "total_tokens": 1}),
        ]
    )
    delays = []
    embeddings = adapter(client, max_retries=1, sleeper=delays.append)

    assert len(embeddings.embed_documents(["query"])) == 1
    metrics = embeddings.metrics_snapshot()
    assert delays == [0.25]
    assert metrics["request_count"] == 2
    assert metrics["failed_request_count"] == 1
    assert metrics["retry_count"] == 1


def test_non_retryable_auth_error_fails_without_logging_or_echoing_key(caplog):
    secret = "sensitive-test-key"
    client = FakeClient([FakeResponse(status_code=401)])
    embeddings = SiliconFlowEmbeddings(
        api_key=secret,
        model="model/test",
        expected_dimension=2,
        client=client,
        sleeper=lambda _delay: None,
    )

    with caplog.at_level(logging.DEBUG), pytest.raises(EmbeddingRequestError, match="HTTP 401"):
        embeddings.embed_query("synthetic query")

    assert embeddings.metrics_snapshot()["request_count"] == 1
    assert embeddings.metrics_snapshot()["retry_count"] == 0
    assert secret not in caplog.text


def test_dimension_mismatch_is_counted_and_stops_before_return():
    client = FakeClient([embedding_response(1, dimension=3)])
    embeddings = adapter(client)

    with pytest.raises(EmbeddingDimensionError, match="expected 2, got 3"):
        embeddings.embed_query("query")

    metrics = embeddings.metrics_snapshot()
    assert metrics["request_count"] == 1
    assert metrics["failed_request_count"] == 1


def test_missing_usage_is_reported_as_unavailable_not_estimated():
    client = FakeClient([embedding_response(1, usage=None)])
    embeddings = adapter(client)
    embeddings.embed_query("query")

    metrics = embeddings.metrics_snapshot()
    assert metrics["usage_missing_count"] == 1
    assert metrics["total_tokens"] == 0
    assert metrics["estimated_cost"] is None


def test_transport_timeout_uses_bounded_retry():
    import httpx

    client = FakeClient(
        [httpx.ReadTimeout("offline"), embedding_response(1, usage={"prompt_tokens": 2, "total_tokens": 2})]
    )
    delays = []
    embeddings = adapter(client, max_retries=1, sleeper=delays.append)

    embeddings.embed_query("query")
    metrics = embeddings.metrics_snapshot()
    assert len(delays) == 1
    assert metrics["request_count"] == 2
    assert metrics["failed_request_count"] == 1
    assert metrics["retry_count"] == 1
