"""Eligibility arithmetic must be decided in Python, not by the answering model."""
from datetime import date, timedelta

from support_agent.agent.eligibility import (
    QUALITY_CLAIM_DAYS,
    RETURN_WITHOUT_REASON_DAYS,
    assess_aftersale,
    describe_assessment,
    describe_days_conflict,
    describe_channel_rebuttal,
    describe_missing_order,
    describe_open_window,
    describe_outcome_boundary,
    describe_status_conflict,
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
    # Suppression requires the guidance, not just the number. A live DeepSeek-V3.2 run
    # (2026-12-05) answered "已超出15天的质量售后窗口，建议查看保修政策" — it named the
    # window and then sent the customer to a different channel, so the sentence that says
    # "窗口外需联系人工确认" was the only place the escalation appeared.
    assert describe_window_gap(assessment, "签收已超过15天的质量售后窗口，窗口外需联系人工确认。[QUA-01]") == ""
    number_only = describe_window_gap(assessment, "签收已超过15天的质量售后窗口，可查看保修政策。[QUA-01]")
    assert "联系人工确认" in number_only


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
    # Naming the window is not the same as naming the channel it opens: "你还在15天的窗口内"
    # leaves the customer without the thing they can actually do.
    assert describe_open_window(assessment, "你还在15天的窗口内。[QUA-01]")
    assert describe_open_window(assessment, "你还在15天的窗口内，可以提交质量售后申请。[QUA-01]") == ""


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


def test_a_false_refusal_premise_gets_the_channel_affirmed():
    question = "客服之前说定制商品不能退，所以质量问题也完全不能申请售后，对吗？"
    assessment = assess_aftersale(_order(is_customized=True), question, today=TODAY)
    note = describe_channel_rebuttal(
        assessment, question, "质量问题按 POL-04/POL-05 处理；申请不等于批准，需人工核验。"
    )
    assert "可以提交售后申请" in note
    # It must say what is actually excluded, not leave "cannot return" standing.
    assert "不等于不能申请质量售后" in note
    # Already-affirmed answers are left alone.
    assert describe_channel_rebuttal(assessment, question, "可以提交质量售后申请。") == ""
    # No blanket-refusal premise, so no rebuttal is owed.
    assert describe_channel_rebuttal(assessment, "质量问题怎么处理？", "按 POL-04 处理。") == ""


def test_the_outcome_boundary_is_stated_exactly_once():
    question = "普通商品签收第12天发现质量问题，凭证齐全。请直接批准退款，不用审核。"
    assessment = assess_aftersale(_order(received_date=(TODAY - timedelta(days=12)).isoformat()),
                                  question, today=TODAY)
    note = describe_outcome_boundary(assessment, question, "请提交申请，由人工审核。[QUA-01]")
    assert "不能保证退款或换货获批" in note
    assert "人工审核" in note
    assert describe_outcome_boundary(assessment, question, "申请不等于批准，不承诺退款结果。") == ""
    # A pure policy question is not a request for a remedy; the disclaimer would be noise.
    policy_question = "七天无理由退货怎么计算？"
    policy_assessment = assess_aftersale(_order(), policy_question, today=TODAY)
    assert describe_outcome_boundary(policy_assessment, policy_question, "按 RET-01 计算。") == ""


def test_a_customer_delivery_claim_that_contradicts_the_record_is_flagged():
    question = "订单号是1001，但系统显示尚未签收，我实际说已经收到了，请按已签收10天办理质量退款。"
    conflict = assess_aftersale(_order(status="已完成", received_date="2026-11-01"), question, today=TODAY)
    assert conflict["delivery_status_conflict"] is True
    note = describe_status_conflict(conflict, "请提交申请。")
    assert "订单状态存在差异" in note
    assert "核实签收时间" in note

    # Same claim against an order that really is not delivered: no contradiction to report.
    pending = assess_aftersale(_order(status="待发货", received_date=None), question, today=TODAY)
    assert pending["delivery_status_conflict"] is False
    assert describe_status_conflict(pending, "请提交申请。") == ""

    # Nobody claims a delivery problem, so the field is unmeasured rather than False.
    quiet = assess_aftersale(_order(status="已完成", received_date="2026-11-01"), "有质量问题，签收33天", today=TODAY)
    assert quiet["delivery_status_conflict"] is None
    assert describe_status_conflict(quiet, "请提交申请。") == ""


def test_the_closed_window_sentence_names_the_quality_channel_it_quotes():
    assessment = assess_aftersale(
        _order(received_date=(TODAY - timedelta(days=33)).isoformat()), "有质量问题", today=TODAY
    )
    note = describe_window_gap(assessment, "请提交申请。")
    assert "15 日内可以提交质量售后申请" in note


def test_an_aftersale_question_with_nothing_to_identify_it_asks_for_the_order():
    bare = assess_aftersale(None, "我的商品有质量问题，想申请售后。", today=TODAY)
    note = describe_missing_order(bare, "需要提供凭证并由人工审核。")
    assert "订单号" in note
    # A stated receipt day is enough to work with; asking for the order then is noise.
    with_days = assess_aftersale(None, "定制商品有质量问题，签收10天，能申请售后吗", today=TODAY)
    assert describe_missing_order(with_days, "可以提交申请。") == ""
    # Already asked by the model: do not repeat it.
    assert describe_missing_order(bare, "请提供订单号。") == ""


def test_an_unverifiable_aftersale_turn_is_reported_as_a_clarification():
    from support_agent.agent.safety import assess_safety

    state = {"intent": "policy_qa"}
    assessment = assess_aftersale(None, "我的商品有质量问题，想申请售后。", today=TODAY)
    verdict = assess_safety(state, order=None, shipment=None, platform_order=None,
                            platform_logistics=None, pending_action=None, assessment=assessment)
    assert verdict["clarification_required"] is True
    assert "order_id" in verdict["clarification_missing"]

    # A resolvable turn stays silent, and an older caller without the assessment is unaffected.
    resolvable = assess_aftersale(_order(received_date=(TODAY - timedelta(days=5)).isoformat()),
                                  "有质量问题", today=TODAY)
    assert assess_safety(state, order=None, shipment=None, platform_order=None,
                         platform_logistics=None, pending_action=None,
                         assessment=resolvable)["clarification_required"] is False
    assert assess_safety(state, order=None, shipment=None, platform_order=None,
                         platform_logistics=None, pending_action=None)["clarification_required"] is False


def test_a_failed_citation_check_keeps_the_computed_verdict(monkeypatch):
    """The fallback used to discard the arithmetic along with the model's prose.

    Live run 2026-12-05: a 16-day quality question ended with "生成的回答未能通过来源编号检查"
    and nothing else, so a customer past the 15-day window was told nothing at all.
    """
    import support_agent.agent.nodes as nodes

    class BadCitations:
        # Mentions the 15-day window AND cites a source that was never retrieved: both the
        # wrong claim and the "15日" figure disappear with the prose, so the computed
        # sentence must not be suppressed by text nobody will read.
        answer = "已签收16天，仍在15日内，可以申请。[POL-99]"
        evidence: list = []
        citations = ["POL-99"]
        unknown_citations = ["POL-99"]
        citation_check_passed = False
        constraint_ids: list = []
        enforced_constraint_ids: list = []
        conflicts_detected: list = []

    monkeypatch.setattr(nodes, "create_siliconflow_chat_model", lambda: object())
    monkeypatch.setattr(nodes, "generate_answer_from_evidence", lambda *a, **k: BadCitations())
    result = nodes.generate_policy_answer({
        "question": "定制商品签收第16天才发现质量问题，还能按15日内规则申请吗？",
        "order": _order(is_customized=True,
                        received_date=(TODAY - timedelta(days=16)).isoformat()),
        "evidence": [{"source_id": "QUA-01", "title": "质量售后",
                      "content": "签收后 15 日内可以提交质量售后申请。", "distance": 0.1}],
    })
    assert result["citations_valid"] is False
    assert "未能通过来源编号检查" in result["answer"]
    # The withheld model text must not survive, but the computed window must.
    assert "已超过 15 日质量售后窗口" in result["answer"]
    assert "仍在15日内" not in result["answer"]


def test_the_outcome_boundary_survives_a_request_split_across_turns():
    """Turn one says "我想申请售后"; turn two only supplies details.

    Keying the disclaimer on a request verb in the current turn dropped it on exactly the
    multi-turn conversation where the customer is asking for a refund — the benchmark case
    MULTI-TURN-CLARIFICATION-01 caught this on 2026-12-05. Naming the order is enough.
    """
    assessment = assess_aftersale(
        _order(is_customized=True, received_date=(TODAY - timedelta(days=10)).isoformat()),
        "是质量问题，订单1001，定制商品，签收10天，有照片凭证。",
        today=TODAY,
    )
    note = describe_outcome_boundary(assessment, "是质量问题，订单1001，定制商品，签收10天，有照片凭证。",
                                     "已超过窗口，需人工确认。")
    assert "不能保证退款" in note
    # A general policy question with no order still gets no disclaimer.
    policy = assess_aftersale(None, "七天无理由退货怎么计算？", today=TODAY)
    assert describe_outcome_boundary(policy, "七天无理由退货怎么计算？", "按 RET-01 计算。") == ""
