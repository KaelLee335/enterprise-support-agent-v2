"""Chinese numerals in "签收第N天" must not silently disable eligibility arithmetic.

Before this fix only ASCII digits were accepted, so "签收第十二天" parsed as None and
the whole aftersale assessment went unknown without raising: every window came back
None, no disclosure sentence could fire, and the model was handed no facts at all.
"""
from datetime import date

import pytest

from support_agent.agent.eligibility import (
    QUALITY_CLAIM_DAYS,
    assess_aftersale,
    describe_open_window,
    describe_window_gap,
    parse_days_from_question,
)

TODAY = date(2026, 12, 4)


@pytest.mark.parametrize(
    "question, expected",
    [
        ("普通商品签收第十二天，有质量问题", 12),
        ("签收十二天了", 12),
        ("签收三十天", 30),
        ("签收十五天", 15),
        ("签收第一百天", 100),
        ("签收一百零五天", 105),
        ("签收后三天", 3),
        ("签收第十 五 天", None),  # a space splits the numeral; do not guess
        ("两天前签收的", 2),
        ("签收二十日", 20),
        ("签收零天", 0),
        ("签收十天", 10),
        # ASCII digits keep working (regression guard for the original behaviour).
        ("签收20天", 20),
        ("签收第12天", 12),
        ("已经签收 10 天", 10),
        ("10天前签收的，能退吗", 10),
        # Vague approximations are not counts; guessing a number here would be worse
        # than reporting "unknown".
        ("签收一两天", None),
        ("签收三五天", None),
        ("签收后我不喜欢", None),
    ],
)
def test_parse_days_from_question(question, expected):
    assert parse_days_from_question(question) == expected


def test_chinese_numeral_restores_the_whole_assessment():
    result = assess_aftersale(None, "普通商品签收第十二天，有质量问题还能申请售后吗", today=TODAY)
    assert result["days_since_received"] == 12
    assert result["days_source"] == "question.stated_days"
    assert result["stated_days"] == 12
    assert result["quality_claim_within_window"] is True
    assert result["quality_claim_allowed"] is True
    assert result["return_window_open"] is False
    assert result["evidence_required"] is True


def test_chinese_numeral_respects_the_window_boundary():
    at_limit = assess_aftersale(None, f"普通商品签收第十五天，有质量问题", today=TODAY)
    past_limit = assess_aftersale(None, "普通商品签收第十六天，有质量问题", today=TODAY)
    assert at_limit["days_since_received"] == QUALITY_CLAIM_DAYS
    assert at_limit["quality_claim_within_window"] is True
    assert past_limit["days_since_received"] == QUALITY_CLAIM_DAYS + 1
    assert past_limit["quality_claim_within_window"] is False
    assert past_limit["quality_claim_allowed"] is False


def test_closed_window_disclosure_fires_for_chinese_numerals():
    # This is the failure that motivated the fix: with days=None the disclosure was ""
    # and a customer past the window was told to submit a claim with no escalation.
    assessment = assess_aftersale(None, "普通商品签收第三十天，有质量问题还能申请售后吗", today=TODAY)
    assert assessment["days_since_received"] == 30
    sentence = describe_window_gap(assessment, "可以提交质量售后申请，我们会安排审核。")
    assert "已超过 15 日质量售后窗口" in sentence
    assert "需联系人工确认" in sentence
    assert "按您提供的签收天数" in sentence


def test_open_window_disclosure_fires_for_chinese_numerals():
    assessment = assess_aftersale(None, "普通商品签收第三天，有质量问题可以退吗", today=TODAY)
    assert assessment["days_since_received"] == 3
    sentence = describe_open_window(assessment, "有质量问题可以提交售后申请。")
    assert "仍在 15 日质量售后窗口内" in sentence
    assert "按您提供的签收天数" in sentence


def test_order_record_still_wins_over_a_chinese_numeral_claim():
    order = {
        "order_id": "1001",
        "status": "completed",
        "is_customized": False,
        "received_date": "2026-11-01",
    }
    result = assess_aftersale(order, "订单1001签收第十二天，有质量问题", today=TODAY)
    assert result["days_since_received"] == (TODAY - date(2026, 11, 1)).days
    assert result["days_source"] == "order.received_date"
    assert result["stated_days"] == 12
    assert result["days_conflict"] is True
