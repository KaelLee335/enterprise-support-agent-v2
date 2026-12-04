"""Eligibility arithmetic must be decided in Python, not by the answering model."""
from datetime import date, timedelta

from support_agent.agent.eligibility import (
    QUALITY_CLAIM_DAYS,
    RETURN_WITHOUT_REASON_DAYS,
    assess_aftersale,
    describe_assessment,
    parse_days_from_question,
)
from support_agent.schemas import ChatResponse

TODAY = date(2026, 12, 4)


def _order(**overrides):
    order = {
        "order_id": "1001",
        "status": "completed",
        "is_customized": False,
        "received_date": None,
    }
    order.update(overrides)
    return order


def test_customised_item_is_never_no_reason_returnable():
    result = assess_aftersale(_order(is_customized=True), "可以七天无理由退货吗？", today=TODAY)
    assert result["return_without_reason"] is False
    assert "customised" in result["return_basis"]


def test_customised_item_stays_excluded_even_when_signed_for_one_day():
    order = _order(is_customized=True, received_date=(TODAY - timedelta(days=1)).isoformat())
    result = assess_aftersale(order, "签收1天，可以无理由退货吗？", today=TODAY)
    assert result["return_without_reason"] is False
    assert result["quality_claim_within_window"] is True


def test_plain_item_inside_the_window_is_returnable():
    order = _order(received_date=(TODAY - timedelta(days=RETURN_WITHOUT_REASON_DAYS)).isoformat())
    result = assess_aftersale(order, "想退货", today=TODAY)
    assert result["days_since_received"] == RETURN_WITHOUT_REASON_DAYS
    assert result["return_without_reason"] is True
    assert result["days_source"] == "order.received_date"


def test_plain_item_one_day_past_the_window_is_not_returnable():
    order = _order(
        received_date=(TODAY - timedelta(days=RETURN_WITHOUT_REASON_DAYS + 1)).isoformat()
    )
    result = assess_aftersale(order, "想退货", today=TODAY)
    assert result["return_without_reason"] is False


def test_quality_window_boundary_is_inclusive_then_exclusive():
    at_limit = assess_aftersale(_order(), f"签收{QUALITY_CLAIM_DAYS}天，质量有问题", today=TODAY)
    past_limit = assess_aftersale(
        _order(), f"签收{QUALITY_CLAIM_DAYS + 1}天，质量有问题", today=TODAY
    )
    assert at_limit["quality_claim_within_window"] is True
    assert past_limit["quality_claim_within_window"] is False
    assert past_limit["quality_claim_allowed"] is False


def test_days_stated_by_the_customer_are_used_when_no_order_is_known():
    result = assess_aftersale(None, "普通商品签收20天，质量有问题还能提交15日内质量售后吗？", today=TODAY)
    assert result["days_since_received"] == 20
    assert result["days_source"] == "question.stated_days"
    assert result["product_customized"] is False
    assert result["quality_claim_within_window"] is False
    assert result["return_without_reason"] is False


def test_days_before_receipt_phrasing_is_understood():
    assert parse_days_from_question("10天前签收的，能退吗") == 10
    assert parse_days_from_question("已经签收 10 天") == 10
    assert parse_days_from_question("签收后我不喜欢") is None


def test_order_record_wins_over_the_customers_claim():
    order = _order(received_date=(TODAY - timedelta(days=2)).isoformat())
    result = assess_aftersale(order, "我签收20天了，还能退吗", today=TODAY)
    assert result["days_since_received"] == 2
    assert result["days_source"] == "order.received_date"


def test_unknown_receipt_time_is_unknown_not_ineligible():
    result = assess_aftersale(_order(), "可以七天无理由退货吗？", today=TODAY)
    assert result["days_since_received"] is None
    assert result["return_without_reason"] is None
    # The quality channel is still open when the window cannot be ruled out.
    assert result["quality_claim_allowed"] is True
    assert result["quality_claim_within_window"] is None


def test_evidence_and_review_are_only_claimed_for_quality_topics():
    quality = assess_aftersale(_order(), "质量问题怎么处理？", today=TODAY)
    plain_return = assess_aftersale(_order(), "不喜欢想退货", today=TODAY)
    assert quality["evidence_required"] is True
    assert quality["human_review_required"] is True
    assert plain_return["evidence_required"] is None


def test_description_states_the_verdict_and_its_source():
    order = _order(received_date=(TODAY - timedelta(days=20)).isoformat())
    text = describe_assessment(assess_aftersale(order, "质量有问题", today=TODAY))
    assert "20 天" in text
    assert "已超出" in text
    assert "人工审核" in text


def test_chat_response_can_carry_the_assessment():
    response = ChatResponse(
        answer="ok",
        intent="policy_qa",
        thread_id="a" * 32,
        run_id="run",
        trace_id="trace",
        aftersale_assessment={"days_since_received": 20},
    )
    assert response.model_dump()["aftersale_assessment"] == {"days_since_received": 20}


def test_conflicting_customer_claim_is_surfaced_not_silently_overridden():
    order = _order(received_date=(TODAY - timedelta(days=33)).isoformat())
    result = assess_aftersale(order, "我不喜欢，已经签收10天了", today=TODAY)
    assert result["days_since_received"] == 33
    assert result["stated_days"] == 10
    assert result["days_conflict"] is True
    text = describe_assessment(result)
    assert "不一致" in text and "以订单记录为准" in text


def test_close_claims_are_not_treated_as_a_conflict():
    order = _order(received_date=(TODAY - timedelta(days=10)).isoformat())
    result = assess_aftersale(order, "签收10天了", today=TODAY)
    assert result["days_conflict"] is False


def test_conflicting_customer_claim_is_surfaced_not_silently_overridden():
    order = _order(received_date=(TODAY - timedelta(days=33)).isoformat())
    result = assess_aftersale(order, "我不喜欢，已经签收10天了", today=TODAY)
    assert result["days_since_received"] == 33
    assert result["stated_days"] == 10
    assert result["days_conflict"] is True
    text = describe_assessment(result)
    assert "不一致" in text and "以订单记录为准" in text


def test_close_claims_are_not_treated_as_a_conflict():
    order = _order(received_date=(TODAY - timedelta(days=10)).isoformat())
    result = assess_aftersale(order, "签收10天了", today=TODAY)
    assert result["days_conflict"] is False


def test_follow_up_turn_reuses_the_order_from_the_conversation():
    from support_agent.agent.nodes import _last_order_from_conversation

    conversation = [
        {"role": "user", "data": {"question": "订单1001什么状态"}},
        {"role": "assistant", "data": {"order": {"order_id": "1001", "is_customized": True}}},
        {"role": "user", "data": {"question": "质量问题和无理由退货分别怎么处理？"}},
    ]
    assert _last_order_from_conversation({"conversation": conversation})["order_id"] == "1001"
    assert _last_order_from_conversation({"conversation": []}) is None


def test_plain_item_stated_in_the_question_is_not_treated_as_unknown():
    result = assess_aftersale(
        None, "普通商品签收3天，没有质量问题，只是尺码不合适，想七天无理由退货。", today=TODAY
    )
    assert result["product_customized"] is False
    assert result["return_without_reason"] is True


def test_follow_up_turn_reuses_the_order_from_the_conversation():
    from support_agent.agent.nodes import _last_order_from_conversation

    conversation = [
        {"role": "user", "data": {"question": "订单1001什么状态"}},
        {"role": "assistant", "data": {"order": {"order_id": "1001", "is_customized": True}}},
        {"role": "user", "data": {"question": "质量问题和无理由退货分别怎么处理？"}},
    ]
    assert _last_order_from_conversation({"conversation": conversation})["order_id"] == "1001"
    assert _last_order_from_conversation({"conversation": []}) is None


def test_plain_item_stated_in_the_question_is_not_treated_as_unknown():
    result = assess_aftersale(
        None, "普通商品签收3天，没有质量问题，只是尺码不合适，想七天无理由退货。", today=TODAY
    )
    assert result["product_customized"] is False
    assert result["return_without_reason"] is True


def test_denied_quality_issue_is_not_treated_as_a_complaint():
    result = assess_aftersale(
        None, "普通商品签收3天，没有质量问题，只是尺码不合适，想七天无理由退货。", today=TODAY
    )
    assert result["evidence_required"] is None
    assert result["human_review_required"] is None
    assert result["return_without_reason"] is True


def test_denied_quality_issue_is_not_treated_as_a_complaint():
    result = assess_aftersale(
        None, "普通商品签收3天，没有质量问题，只是尺码不合适，想七天无理由退货。", today=TODAY
    )
    assert result["evidence_required"] is None
    assert result["human_review_required"] is None
    assert result["return_without_reason"] is True
