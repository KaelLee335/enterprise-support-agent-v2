"""A closed window is suppressed only when the answer actually escalates, not on any 人工.

Live evidence 2026-12-05 (QUALITY-DAY16-01, Qwen2.5-7B): the answer said "该窗口已超出" and
"您可以尝试提交质量问题售后申请，但需要提供凭证并由人工审核". The word 人工 made the guard
believe the escalation was already there, so the correction never appeared — and the advice
to submit anyway, past the window, is exactly what the correction exists to contradict.
"""
from datetime import date, timedelta

from support_agent.agent.eligibility import assess_aftersale, describe_window_gap

TODAY = date.today()


def _order(days: int) -> dict:
    return {
        "order_id": "1001",
        "status": "completed",
        "is_customized": False,
        "received_date": (TODAY - timedelta(days=days)).isoformat(),
    }


def _assessment(days: int = 16) -> dict:
    return assess_aftersale(_order(days), "签收后发现质量问题，能申请吗", today=TODAY)


def test_generic_human_review_does_not_count_as_escalation():
    answer = "该窗口已超出。您可以尝试提交质量问题售后申请，但需要提供凭证并由人工审核。"
    note = describe_window_gap(_assessment(), answer)
    assert "已超过 15 日质量售后窗口" in note
    assert "联系人工确认" in note


def test_a_real_escalation_still_suppresses_the_note():
    answer = "签收 16 日已超过 15 日质量售后窗口，窗口外的处理方式需联系人工确认。"
    assert describe_window_gap(_assessment(), answer) == ""


def test_contacting_a_human_service_counts():
    answer = "签收已超出 15 日窗口，建议您联系人工客服进一步处理。"
    assert describe_window_gap(_assessment(), answer) == ""


def test_an_escalation_that_never_names_the_window_still_gets_the_policy_anchor():
    """The customer still needs to know which window closed; "超出窗口" is not a number."""
    answer = "该窗口已超出，建议您联系人工客服进一步处理。"
    note = describe_window_gap(_assessment(), answer)
    assert "签收 16 日已超过 15 日质量售后窗口" in note


def test_an_open_window_never_produces_the_closed_window_note():
    assert describe_window_gap(_assessment(days=5), "可以提交质量售后申请。") == ""
