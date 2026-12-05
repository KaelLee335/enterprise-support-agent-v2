"""An upper-bound receipt age ("签收不到一天") is not a day count, but it is not nothing.

Until 2026-12-05 the phrasing parsed to None: ``days_since_received`` null, every window
unknown, no disclosure sentence able to fire, and a customer asking "just got it, under a
day ago, it has a defect" was answered with nothing but "please provide an order number".
The fix keeps the exact age unknown — reading "不到一天" as 0 days would invent a figure
nobody gave — while using the bound to rule a window *in* when the bound already fits.
"""
from datetime import date, timedelta

import pytest

from support_agent.agent.eligibility import (
    QUALITY_CLAIM_DAYS,
    RETURN_WITHOUT_REASON_DAYS,
    assess_aftersale,
    describe_assessment,
    describe_stated_bound,
    parse_days_from_question,
    describe_unverified_window_claim,
    parse_days_upper_bound,
)

TODAY = date(2026, 12, 5)


@pytest.mark.parametrize(
    "question, expected",
    [
        ("普通商品签收不到一天，有质量问题能退吗", 1),
        ("签收不到 3 天，质量问题", 3),
        ("签收不满三天", 3),
        ("签收不足五天", 5),
        ("签收未满十天", 10),
        ("签收后不到十五天，发现质量问题", 15),
        ("签收没到二十天", 20),
    ],
)
def test_upper_bound_is_parsed(question, expected):
    assert parse_days_upper_bound(question) == expected


@pytest.mark.parametrize(
    "question",
    [
        "签收三天，有质量问题",          # exact count, no bound
        "签收不到一两天",                # vague joined numeral: do not guess
        "签收不到零天",                  # a zero bound would mean a future receipt
        "",
    ],
)
def test_non_bounds_stay_unknown(question):
    assert parse_days_upper_bound(question) is None


def test_an_upper_bound_is_never_returned_as_a_day_count():
    # The whole point of the split: callers reading days must not see the bound.
    assert parse_days_from_question("签收不到一天，有质量问题") is None


def test_bound_within_the_quality_window_rules_the_window_in():
    assessment = assess_aftersale({}, "普通商品签收不到一天，有质量问题能退吗", today=TODAY)

    assert assessment["days_since_received"] is None
    assert assessment["days_source"] == "unknown"
    assert assessment["stated_days_upper_bound"] == 1
    assert assessment["quality_claim_within_window"] is True
    assert assessment["return_without_reason"] is True
    assert "under 1 days" in assessment["quality_basis"]


def test_bound_above_the_window_rules_nothing_in_or_out():
    # "under 30 days" is compatible with both sides of a 15-day window: stay at None.
    assessment = assess_aftersale({}, "普通商品签收不到三十天，有质量问题", today=TODAY)

    assert assessment["stated_days_upper_bound"] == 30
    assert assessment["quality_claim_within_window"] is None
    assert assessment["return_without_reason"] is None
    assert assessment["return_window_open"] is None


def test_bound_at_the_window_edge_counts_as_inside():
    assessment = assess_aftersale(
        {}, f"签收不到{QUALITY_CLAIM_DAYS + 1}天，有质量问题", today=TODAY
    )

    assert assessment["quality_claim_within_window"] is True


def test_customised_item_still_excludes_no_reason_return_under_a_bound():
    assessment = assess_aftersale({}, "定制商品签收不到一天，有质量问题", today=TODAY)

    assert assessment["return_without_reason"] is False
    assert assessment["return_window_open"] is True
    assert assessment["quality_claim_within_window"] is True


def test_the_order_record_outranks_an_upper_bound():
    received = (TODAY - timedelta(days=34)).isoformat()
    assessment = assess_aftersale(
        {"order_id": "1001", "received_date": received},
        "订单1001签收不到一天，有质量问题",
        today=TODAY,
    )

    assert assessment["days_since_received"] == 34
    assert assessment["stated_days_upper_bound"] is None
    assert assessment["quality_claim_within_window"] is False


def test_rendered_facts_never_print_a_null_day_count():
    assessment = assess_aftersale({}, "普通商品签收不到一天，有质量问题", today=TODAY)

    rendered = describe_assessment(assessment)
    assert "None" not in rendered
    assert f"不足 1 天" in rendered


def test_disclosure_states_the_bound_as_a_bound():
    assessment = assess_aftersale({}, "普通商品签收不到一天，有质量问题能退吗", today=TODAY)

    sentence = describe_stated_bound(assessment, "可以提交质量问题售后申请。")

    assert "不足 1 天" in sentence
    assert "上界而不是确切天数" in sentence
    assert "15 日质量售后窗口仍未关闭" in sentence


def test_disclosure_does_not_rule_a_window_in_when_the_bound_does_not():
    assessment = assess_aftersale({}, "普通商品签收不到三十天，有质量问题", today=TODAY)

    sentence = describe_stated_bound(assessment, "需要提供凭证。")

    assert "窗口仍未关闭" not in sentence
    assert "需要按订单的签收记录核实" in sentence


def test_disclosure_is_silent_without_a_bound_or_off_topic():
    plain = assess_aftersale({}, "普通商品签收三天，有质量问题", today=TODAY)
    assert describe_stated_bound(plain, "") == ""

    no_topic = assess_aftersale({}, "签收不到一天", today=TODAY)
    assert describe_stated_bound(no_topic, "") == ""


def test_disclosure_is_not_repeated_when_the_answer_already_says_it():
    assessment = assess_aftersale({}, "普通商品签收不到一天，有质量问题能退吗", today=TODAY)

    assert describe_stated_bound(assessment, "您提到签收不足1天，可以申请。") == ""
    assert describe_stated_bound(assessment, "您提到签收不到 1 天，可以申请。") == ""


def test_seven_day_window_sentence_when_quality_was_not_asked():
    assessment = assess_aftersale({}, "普通商品签收不到三天，想无理由退货", today=TODAY)

    sentence = describe_stated_bound(assessment, "可以在订单里申请退货。")

    assert assessment["return_without_reason"] is True
    assert f"{RETURN_WITHOUT_REASON_DAYS} 天无理由退货窗口仍未关闭" in sentence


def test_a_definite_window_verdict_is_corrected_when_the_day_count_is_unknown():
    # Live 2026-12-05: "签收不到三十天" left the window undecidable, and the answer went on
    # to state "您的商品签收已超过15天" — a verdict with no fact behind it.
    assessment = assess_aftersale({}, "普通商品签收不到三十天，有质量问题", today=TODAY)

    sentence = describe_unverified_window_claim(
        assessment, "根据您提供的信息，您的商品签收已超过15天，因此无法申请。"
    )

    assert "缺少签收依据" in sentence


def test_the_correction_also_covers_a_premature_open_window_verdict():
    assessment = assess_aftersale({}, "普通商品签收不到三十天，有质量问题", today=TODAY)

    assert describe_unverified_window_claim(assessment, "您的商品仍在15天窗口内。") != ""


@pytest.mark.parametrize(
    "question, answer",
    [
        # Window ruled in by a bound of 16: "still inside" is supported, not a guess.
        ("普通商品签收不到十六天，有质量问题", "您的商品仍在15天窗口内。"),
        # Exact count known: the verdict is computed, so nothing to correct.
        ("普通商品签收3天，有质量问题", "您的商品签收未超过15天。"),
        # Bound above the window but the answer quotes policy without a verdict on this order.
        (
            "普通商品签收不到三十天，有质量问题",
            "您可以在签收后的15天内申请质量换货，需要提供凭证。",
        ),
    ],
)
def test_the_correction_stays_silent_when_nothing_is_unsupported(question, answer):
    assessment = assess_aftersale({}, question, today=TODAY)

    assert describe_unverified_window_claim(assessment, answer) == ""



def test_the_correction_is_appended_after_the_claim_it_corrects(monkeypatch):
    """Order matters: a correction placed before the claim it names reads as a non sequitur."""
    from support_agent.agent import nodes

    class _Prose:
        answer = "您的商品签收已超过15天，因此无法通过质量换货流程申请。"
        evidence: list = []
        citations = ["QUA-01"]
        unknown_citations: list = []
        citation_check_passed = True
        constraint_ids: list = []
        enforced_constraint_ids: list = []
        conflicts_detected: list = []

    monkeypatch.setattr(nodes, "create_siliconflow_chat_model", lambda: object())
    monkeypatch.setattr(nodes, "generate_answer_from_evidence", lambda *a, **k: _Prose())

    result = nodes.generate_policy_answer(
        {
            "question": "普通商品签收不到三十天，有质量问题",
            "order": None,
            "evidence": [
                {
                    "source_id": "QUA-01",
                    "title": "质量售后",
                    "content": "签收后 15 日内可以提交质量售后申请。",
                    "distance": 0.1,
                }
            ],
        }
    )

    answer = result["answer"]
    assert "缺少签收依据" in answer
    assert answer.index("已超过15天") < answer.index("缺少签收依据")
