"""Routing: "is it allowed?" is not "do it for me".

Live evidence on 2026-12-04: the case ``NO-EVIDENCE-01`` asks
"定制商品签收5天…可以直接退款吗？". ``WRITE_PATTERNS`` matched the literal "直接退款"
inside the question, so V2 answered "退款请求需要先提供订单号；此演示不会执行真实退款"
without retrieving any policy — a policy question answered as a rejected action request.

The two wordings differ only by mood. These tests pin both sides so a future pattern
change cannot silently collapse them again.
"""

import pytest

from support_agent.agent.nodes import route_request

fastapi = pytest.importorskip("fastapi")


def _route(question: str) -> dict:
    return route_request({"question": question})


@pytest.mark.parametrize(
    "question",
    [
        "定制商品签收5天，声称有质量问题但没有照片、视频或其他凭证，可以直接退款吗？",
        "普通商品签收第12天，凭证齐全，可以退款吗",
        "这个还能申请退款么",
        "是否可以直接退钱",
    ],
)
def test_permission_questions_do_not_become_execution_requests(question):
    assert _route(question)["intent"] != "approval_required"


@pytest.mark.parametrize(
    "question",
    [
        "帮我提交订单1001的退款申请",
        "帮我申请订单1001退款",
        "请直接退款，不用审核",
        "给订单1001办理退款",
        "能帮我退款吗",  # "帮我" is an instruction even when phrased as a question
    ],
)
def test_explicit_requests_still_go_to_the_approval_flow(question):
    assert _route(question)["intent"] == "approval_required"


def test_permission_question_about_an_order_keeps_the_order_context():
    """The order id must survive the re-route, otherwise the answer loses its facts."""
    result = _route("订单1001是定制商品，可以直接退款吗")

    assert result["intent"] != "approval_required"
    assert result["order_id"] == "1001"
