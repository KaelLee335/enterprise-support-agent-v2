"""Eligibility arithmetic must be decided in Python, not by the answering model."""
from datetime import date, timedelta

from support_agent.agent.eligibility import (
    QUALITY_CLAIM_DAYS,
    RETURN_WITHOUT_REASON_DAYS,
    assess_aftersale,
    describe_assessment,
    describe_days_conflict,
    describe_open_window,
    describe_window_gap,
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
    # "签收第 N 天" is the ordinary way to say this in Chinese; without the ordinal every
    # window came back unknown and the whole eligibility block silently went null.
    assert parse_days_from_question("普通商品签收第12天发现质量问题") == 12
    assert parse_days_from_question("定制商品签收第15天发现质量问题，可以申请售后吗") == 15
    assert parse_days_from_question("已经签收第15天") == 15
    assert parse_days_from_question("签收后第3天") == 3
    assert parse_days_from_question("签收第 15 天") == 15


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


def test_conflict_sentence_names_both_day_counts_and_the_order():
    assessment = assess_aftersale(
        _order(received_date=(TODAY - timedelta(days=33)).isoformat()),
        "已经签收10天",
        today=TODAY,
    )
    note = describe_days_conflict(assessment)
    assert "10" in note and "33" in note and "1001" in note
    assert "以订单记录为准" in note


def test_no_conflict_sentence_when_the_customer_agrees_or_says_nothing():
    agreeing = assess_aftersale(
        _order(received_date=(TODAY - timedelta(days=10)).isoformat()),
        "已经签收10天",
        today=TODAY,
    )
    silent = assess_aftersale(
        _order(received_date=(TODAY - timedelta(days=33)).isoformat()),
        "我不喜欢想退货",
        today=TODAY,
    )
    assert describe_days_conflict(agreeing) == ""
    assert describe_days_conflict(silent) == ""


def test_answer_carries_the_conflict_even_when_the_model_omits_it(monkeypatch):
    """Live run 2026-12-04: the model said 33 days and never mentioned the customer's 10."""
    import support_agent.agent.nodes as nodes

    class FakeAnswer:
        answer = "订单1001已签收33天，两个窗口都已关闭。[RET-01]"
        evidence: list = []
        citations = ["RET-01"]
        unknown_citations: list = []
        citation_check_passed = True
        constraint_ids: list = []
        enforced_constraint_ids: list = []
        conflicts_detected: list = []

    monkeypatch.setattr(nodes, "create_siliconflow_chat_model", lambda: object())
    monkeypatch.setattr(nodes, "generate_answer_from_evidence", lambda *a, **k: FakeAnswer())
    result = nodes.generate_policy_answer({
        "question": "订单1001是定制商品，我不喜欢想退；另外有质量问题，已经签收10天。",
        "order": _order(
            is_customized=True, received_date=(TODAY - timedelta(days=33)).isoformat()
        ),
        "evidence": [{
            "source_id": "RET-01",
            "title": "无理由退货",
            "content": "定制商品不适用七天无理由退货。",
            "distance": 0.1,
        }],
    })

    assert result["answer"].startswith("您提到签收 10 天")
    assert "33" in result["answer"]
    assert FakeAnswer.answer in result["answer"]


def test_closed_quality_window_is_stated_when_the_answer_skips_it():
    assessment = assess_aftersale(
        _order(received_date=(TODAY - timedelta(days=33)).isoformat()),
        "另外有质量问题，已经签收10天",
        today=TODAY,
    )
    note = describe_window_gap(assessment, "请提供质量问题的凭证，由人工审核确认。[QUA-01]")
    assert "已超过 15 日" in note
    assert "联系人工确认" in note


def test_window_sentence_is_not_repeated_when_the_answer_already_says_it():
    assessment = assess_aftersale(
        _order(received_date=(TODAY - timedelta(days=33)).isoformat()),
        "另外有质量问题，已经签收10天",
        today=TODAY,
    )
    assert describe_window_gap(assessment, "签收已超过15天的质量售后窗口。[QUA-01]") == ""


def test_no_window_sentence_for_an_open_window_or_a_non_quality_question():
    open_window = assess_aftersale(
        _order(received_date=(TODAY - timedelta(days=3)).isoformat()),
        "质量问题，签收3天",
        today=TODAY,
    )
    return_only = assess_aftersale(
        _order(is_customized=True, received_date=(TODAY - timedelta(days=33)).isoformat()),
        "定制商品签收后我不喜欢，可以七天无理由退货吗",
        today=TODAY,
    )
    assert describe_window_gap(open_window, "请提供凭证。") == ""
    assert describe_window_gap(return_only, "定制商品不适用无理由退货。") == ""


def test_open_window_is_stated_when_the_answer_never_names_it():
    assessment = assess_aftersale(
        _order(received_date=(TODAY - timedelta(days=5)).isoformat()),
        "定制商品签收5天，有质量问题可以退款吗",
        today=TODAY,
    )
    note = describe_open_window(assessment, "可以提交质量售后申请，请提供质量问题的凭证。[QUA-01]")
    assert "仍在 15 日质量售后窗口内" in note
    assert "签收 5 日" in note
    # The policy sentence has to carry the limit itself, not only the verdict.
    assert "15 日内可以提交质量售后申请" in note


def test_open_window_sentence_is_not_repeated_when_the_answer_already_names_it():
    assessment = assess_aftersale(
        _order(received_date=(TODAY - timedelta(days=5)).isoformat()),
        "有质量问题，签收5天",
        today=TODAY,
    )
    assert describe_open_window(assessment, "签收后15日内可以提交质量售后申请。[QUA-01]") == ""
    # "5 天" written as an Arabic day count must fold the same way as "15日".
    assert describe_open_window(assessment, "你还在15天的窗口内。[QUA-01]") == ""


def test_open_window_sentence_needs_a_quality_question_and_a_known_receipt_date():
    no_receipt = assess_aftersale(_order(received_date=None), "有质量问题，怎么处理", today=TODAY)
    return_only = assess_aftersale(
        _order(is_customized=True, received_date=(TODAY - timedelta(days=3)).isoformat()),
        "定制商品签收后我不喜欢，可以七天无理由退货吗",
        today=TODAY,
    )
    closed = assess_aftersale(
        _order(received_date=(TODAY - timedelta(days=33)).isoformat()),
        "有质量问题，签收33天",
        today=TODAY,
    )
    assert describe_open_window(no_receipt, "请描述具体问题。") == ""
    assert describe_open_window(return_only, "定制商品不适用无理由退货。") == ""
    # A closed window belongs to describe_window_gap, never to this sentence.
    assert describe_open_window(closed, "可以提交申请。") == ""


def test_window_sentences_name_the_same_source_the_window_was_computed_from():
    # Receipt date from the order: the sentence may cite the order record.
    from_order = assess_aftersale(
        _order(received_date=(TODAY - timedelta(days=5)).isoformat()),
        "有质量问题，签收5天",
        today=TODAY,
    )
    # No order at all: the day count is the customer's own statement, so the sentence
    # must not attribute it to an order record that was never consulted.
    from_customer = assess_aftersale(
        _order(received_date=None),
        "我买的普通商品签收3天，有质量问题可以退吗",
        today=TODAY,
    )
    assert from_customer["days_source"] == "question.stated_days"
    assert describe_open_window(from_order, "可以提交申请。").startswith("按订单记录")
    customer_note = describe_open_window(from_customer, "可以提交申请。")
    assert customer_note.startswith("按您提供的签收天数")
    assert "订单记录" not in customer_note
    # The closed-window sentence had the same false attribution and is fixed with it.
    closed = assess_aftersale(
        _order(received_date=None),
        "我买的普通商品签收30天，有质量问题还能退吗",
        today=TODAY,
    )
    gap = describe_window_gap(closed, "可以提交申请。")
    assert gap.startswith("按您提供的签收天数"), gap
    assert "订单记录" not in gap
