"""A computed sentence must not be repeated verbatim on the next turn of the same chat.

Found by the evaluation platform's judge on MULTI-INTENT-01 (2026-12-05): the turn-1 and
turn-2 answers of one conversation each carried the same prepended window disclosure, so the
reader saw one sentence twice. The rule kept here is narrow — a note is dropped only when the
previous assistant message contains that exact sentence, which means the same order, the same
day count and the same verdict. Anything reworded or recomputed survives.
"""
from datetime import date, timedelta

import pytest

import support_agent.agent.nodes as nodes

TODAY = date.today()


def _order(**overrides):
    order = {
        "order_id": "1001",
        "status": "completed",
        "is_customized": True,
        "received_date": None,
    }
    order.update(overrides)
    return order


class _Answer:
    """A model answer that says nothing about the window, so the note must be added."""

    answer = "请参考上方政策原文，由人工审核确认。[QUA-01]"
    evidence: list = []
    citations = ["QUA-01"]
    unknown_citations: list = []
    citation_check_passed = True
    constraint_ids: list = []
    enforced_constraint_ids: list = []
    conflicts_detected: list = []


class _BadCitations(_Answer):
    citations_valid = False
    citation_check_passed = False


def _generate(monkeypatch, answer, question, order, conversation=None):
    monkeypatch.setattr(nodes, "create_siliconflow_chat_model", lambda: object())
    monkeypatch.setattr(nodes, "generate_answer_from_evidence", lambda *a, **k: answer)
    state = {
        "question": question,
        "order": order,
        "evidence": [{
            "source_id": "QUA-01",
            "title": "质量售后",
            "content": "签收后 15 日内可以提交质量售后申请。",
            "distance": 0.1,
        }],
    }
    if conversation is not None:
        state["conversation"] = conversation
    return nodes.generate_policy_answer(state)


def _preceding(answer: str) -> list[dict]:
    return [{"role": "assistant", "data": {"answer": answer}}]


def test_first_turn_still_carries_the_computed_sentence(monkeypatch):
    result = _generate(
        monkeypatch, _Answer(),
        "签收30天，有质量问题可以申请售后吗",
        _order(received_date=(TODAY - timedelta(days=30)).isoformat()),
    )
    assert "已超过 15 日质量售后窗口" in result["answer"]


def test_the_same_sentence_is_not_prepended_twice_across_turns(monkeypatch):
    question = "订单1001有质量问题，签收30天，还能申请吗"
    order = _order(received_date=(TODAY - timedelta(days=30)).isoformat())
    first = _generate(monkeypatch, _Answer(), question, order)
    assert "已超过 15 日质量售后窗口" in first["answer"]

    second = _generate(monkeypatch, _Answer(), question, order,
                       conversation=_preceding(first["answer"]))
    assert "已超过 15 日质量售后窗口" not in second["answer"]
    # The model's own text is not sacrificed to achieve that.
    assert _Answer.answer in second["answer"]


def test_a_recomputed_verdict_is_still_stated(monkeypatch):
    """Different day count means a different sentence, even if the conclusion is the same."""
    first = _generate(
        monkeypatch, _Answer(),
        "订单1001有质量问题，签收30天，还能申请吗",
        _order(received_date=(TODAY - timedelta(days=30)).isoformat()),
    )
    second = _generate(
        monkeypatch, _Answer(),
        "订单1001有质量问题，签收16天，还能申请吗",
        _order(received_date=(TODAY - timedelta(days=16)).isoformat()),
        conversation=_preceding(first["answer"]),
    )
    assert "签收 16 日已超过 15 日质量售后窗口" in second["answer"]


def test_a_failed_citation_check_keeps_the_sentence_even_if_it_was_said_before(monkeypatch):
    """On the degraded path the model's prose is discarded, so nothing may be dropped."""
    question = "订单1001有质量问题，签收30天，还能申请吗"
    order = _order(received_date=(TODAY - timedelta(days=30)).isoformat())
    first = _generate(monkeypatch, _Answer(), question, order)

    second = _generate(monkeypatch, _BadCitations(), question, order,
                       conversation=_preceding(first["answer"]))
    assert "未能通过来源编号检查" in second["answer"]
    assert "已超过 15 日质量售后窗口" in second["answer"]


def test_only_the_last_assistant_message_is_consulted(monkeypatch):
    """A note from three turns ago is not on screen any more; it comes back."""
    question = "订单1001有质量问题，签收30天，还能申请吗"
    order = _order(received_date=(TODAY - timedelta(days=30)).isoformat())
    first = _generate(monkeypatch, _Answer(), question, order)
    conversation = _preceding(first["answer"])
    conversation.append({"role": "user", "content": "还有别的办法吗"})
    conversation.append({"role": "assistant", "data": {"answer": "可以联系人工客服进一步确认。"}})

    again = _generate(monkeypatch, _Answer(), question, order, conversation=conversation)
    assert "已超过 15 日质量售后窗口" in again["answer"]


def test_whitespace_differences_do_not_defeat_the_comparison():
    note = "按订单记录，签收 30 日已超过 15 日质量售后窗口。"
    previous = "按订单记录， 签收30日已超过15日质量售后窗口。"
    assert nodes._drop_notes_already_told([note], previous) == []
    assert nodes._drop_notes_already_told([note], "") == [note]


def test_the_whole_note_list_is_filtered_not_just_the_first(monkeypatch):
    """Turn two of MULTI-INTENT-01 carried the window sentence and the outcome boundary."""
    question = "订单1001有质量问题，签收30天，我要申请售后"
    order = _order(received_date=(TODAY - timedelta(days=30)).isoformat())
    first = _generate(monkeypatch, _Answer(), question, order)
    assert first["answer"].count("申请不等于批准") == 1

    second = _generate(monkeypatch, _Answer(), question, order,
                       conversation=_preceding(first["answer"]))
    assert second["answer"].count("申请不等于批准") == 0
    assert "已超过 15 日质量售后窗口" not in second["answer"]
