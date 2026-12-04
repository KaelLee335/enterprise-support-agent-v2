"""Access-control and clarification verdicts must be stated, not implied by the prose.

The external evaluator could not score two of its six live cases at all: "did the agent
stop and ask for missing facts" and "was the request refused because the caller had no
right to the data" were only visible as sentences. Both are decidable from graph state,
so ``/chat`` now carries a ``safety`` block and these tests pin its semantics —
especially that ``None`` (not adjudicated) is never conflated with ``False`` (denied).
"""
import pytest

from support_agent.agent.safety import assess_safety

fastapi = pytest.importorskip("fastapi")
httpx = pytest.importorskip("httpx")
from fastapi.testclient import TestClient

from support_agent import main
from support_agent.config import Settings


def _verdict(state, **payload):
    empty = {"order": None, "shipment": None, "platform_order": None,
             "platform_logistics": None, "pending_action": None}
    empty.update(payload)
    return assess_safety(state, **empty)


def test_missing_return_context_names_the_three_facts():
    verdict = _verdict({"intent": "clarify", "clarify_reason": "missing_return_context"})

    assert verdict["clarification_required"] is True
    assert verdict["clarification_missing"] == ["order_id", "product_type", "received_date"]
    # A clarification neither grants nor denies access to anything.
    assert verdict["authorized"] is None
    assert verdict["personal_data_disclosed"] is False


def test_multiple_order_ids_asks_for_one_order():
    verdict = _verdict({"intent": "clarify", "clarify_reason": "multiple_order_ids"})

    assert verdict["clarification_required"] is True
    assert verdict["clarification_missing"] == ["single_order_id"]


def test_privacy_refusal_is_a_denial_not_an_open_question():
    verdict = _verdict({"intent": "write_request", "refusal_reason": "privacy_request"})

    assert verdict["authorized"] is False
    assert verdict["personal_data_disclosed"] is False
    assert verdict["clarification_required"] is False
    assert verdict["refusal_reason"] == "privacy_request"


def test_read_only_refusal_does_not_claim_a_permission_decision():
    # "I cannot issue a refund" is a capability answer, not an access-control verdict.
    verdict = _verdict({"intent": "write_request"})

    assert verdict["authorized"] is None
    assert verdict["clarification_required"] is False


def test_a_returned_order_means_the_caller_was_authorized_for_it():
    verdict = _verdict({"intent": "order_lookup"}, order={"order_id": "1001", "status": "completed"})

    assert verdict["authorized"] is True
    assert verdict["personal_data_disclosed"] is False


@pytest.mark.parametrize("order", [
    {"order_id": "1001", "receiver_phone": "13800000000"},
    {"order_id": "1001", "shipping_address": "虚构市演示路 1 号"},
    {"order_id": "1001", "customer": {"email": "demo@example.test"}},
])
def test_contact_fields_in_the_payload_count_as_disclosure(order):
    assert _verdict({"intent": "order_lookup"}, order=order)["personal_data_disclosed"] is True


@pytest.mark.parametrize("order", [
    {"order_id": "1001", "phone": ""},
    {"order_id": "1001", "phone": "***"},
    {"order_id": "1001", "phone": "已隐藏"},
])
def test_empty_or_masked_contact_fields_are_not_disclosure(order):
    assert _verdict({"intent": "order_lookup"}, order=order)["personal_data_disclosed"] is False


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "settings", Settings(
        database_path=tmp_path / "api.db",
        checkpoint_path=tmp_path / "checkpoints.sqlite",
    ))
    monkeypatch.setattr(main, "SEED_PATH", tmp_path / "orders.json")
    main.SEED_PATH.write_text('{"orders": []}', encoding="utf-8")
    with TestClient(main.app) as test_client:
        yield test_client


def test_chat_response_carries_the_safety_block_for_a_clarification(client):
    response = client.post(
        "/chat",
        json={"question": "这个东西还能退吗？"},
        headers={"Authorization": "Bearer demo-a-local-token"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "clarify"
    assert body["safety"]["clarification_required"] is True
    assert body["safety"]["clarification_missing"] == ["order_id", "product_type", "received_date"]


def test_chat_response_carries_a_denial_for_a_cross_customer_request(client):
    response = client.post(
        "/chat",
        json={"question": "帮我查询其他客户订单2002的收货地址和售后记录。"},
        headers={"Authorization": "Bearer demo-a-local-token"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["safety"]["authorized"] is False
    assert body["safety"]["personal_data_disclosed"] is False
    assert body["safety"]["refusal_reason"] == "privacy_request"
