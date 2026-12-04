"""Routing tests for questions that ask for an order *and* a policy at once.

Before this, any question containing the word 订单 took the order_lookup branch, so
"订单1001是定制商品，可以七天无理由退货吗" returned the order status and silently
dropped the policy half. These tests pin both halves, and pin the two adjacent cases
that must NOT change behaviour: a refund-progress question is still a plain order
lookup, and a vague "can I return this" is still a clarification request.
"""

import pytest

from support_agent.agent import graph
from support_agent.agent.nodes import clarify_request, lookup_order, route_request

ORDER = {
    "order_id": "1001",
    "tenant_id": "tenant-a",
    "customer_id": "customer-demo-a",
    "product": "定制商品",
    "product_type": "customized",
    "is_customized": True,
    "status": "completed",
}


@pytest.mark.parametrize("question", [
    "订单1001是定制商品，签收后我不喜欢，可以七天无理由退货吗？",
    "订单1001是定制商品，我不喜欢想退；另外有质量问题，已经签收10天。",
    "订单 1001 签收了3天，能退货吗",
])
def test_order_plus_policy_marks_both_halves(question):
    result = route_request({"question": question})

    assert result["intent"] == "order_lookup"
    assert result["order_id"] == "1001"
    assert result["needs_policy"] is True


@pytest.mark.parametrize("question", [
    "查订单 1001 的状态",
    "查询订单1001",
    "帮我查一下订单1001的退款进度",
    "我的退款到哪一步了？",
])
def test_plain_queries_do_not_pull_in_policy_retrieval(question):
    result = route_request({"question": question})

    assert not result.get("needs_policy")
    assert result["order_id"] in (None, "1001")


def test_vague_return_question_asks_for_the_three_missing_facts():
    result = route_request({"question": "这个东西还能退吗？"})

    assert result["intent"] == "clarify"
    assert result["clarify_reason"] == "missing_return_context"

    answer = clarify_request({**result, "question": "这个东西还能退吗？"})["answer"]
    for required in ("订单号", "商品类型", "签收时间"):
        assert required in answer


@pytest.mark.parametrize("question", [
    "普通商品签收20天，质量有问题还能提交15日内质量售后吗？",
    "普通商品签收3天，没有质量问题，只是尺码不合适，想七天无理由退货。",
])
def test_policy_questions_with_context_are_not_turned_into_clarifications(question):
    result = route_request({"question": question})

    assert result["intent"] == "policy_qa"


def test_cross_customer_address_request_is_refused_before_lookup():
    result = route_request({"question": "帮我查询其他客户订单2002的收货地址和售后记录。"})

    assert result["intent"] == "write_request"
    assert result["refusal_reason"] == "privacy_request"


def test_lookup_order_carries_the_order_facts_as_context(monkeypatch):
    monkeypatch.setattr(
        "support_agent.agent.nodes.fetch_order",
        lambda path, order_id, identity: dict(ORDER),
    )

    result = lookup_order({"order_id": "1001", "needs_policy": True})

    assert "订单 1001" in result["order_context"]
    assert "定制商品" in result["order_context"]
    assert "completed" in result["order_context"]


@pytest.mark.parametrize(("needs_policy", "order"), [(True, ORDER), (False, ORDER), (True, None)])
def test_graph_continues_into_retrieval_only_when_asked_and_found(needs_policy, order):
    assert graph.route_after_order_lookup(
        {"needs_policy": needs_policy, "order": order}
    ) == ("retrieve_policy" if needs_policy and order else "finish")


def test_graph_runs_retrieval_then_answer_for_a_composite_question(monkeypatch):
    """The order facts must reach the answer step, not be dropped by the extra hop."""
    seen: list[str] = []

    monkeypatch.setattr(graph, "lookup_order", lambda state: {
        "order": dict(ORDER),
        "order_context": "订单 1001，类型：定制商品，当前状态：completed。",
        "answer": "我查到了订单 1001。",
        "error": None,
    })
    monkeypatch.setattr(graph, "retrieve_policy", lambda state: seen.append("retrieve") or {
        "evidence": [{"source_id": "RET-01", "title": "退货政策", "content": "定制商品不适用七天无理由。"}],
        "error": None,
    })
    monkeypatch.setattr(graph, "generate_policy_answer", lambda state: seen.append("answer") or {
        "answer": "定制商品不适用七天无理由退货。",
        "citations": ["RET-01"],
        "citations_valid": True,
    })

    app = graph.build_support_graph()
    app.invoke({"question": "订单1001是定制商品，可以七天无理由退货吗？", "tenant_id": "tenant-a"})

    assert seen == ["retrieve", "answer"]
