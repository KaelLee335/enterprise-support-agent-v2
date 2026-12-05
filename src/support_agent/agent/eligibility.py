"""Deterministic aftersale eligibility assessment.

The policy answer is produced by a language model, but the *facts* that decide the
answer are arithmetic, not judgement: how many days ago the parcel arrived, whether the
item is customised, which window a claim has to fit into. Asking a 7B model to compare
"簽收 20 天" against a 15-day window is where it failed before, so the calculation is done
here in Python and handed to the model as fixed input.

The returned dict is also exposed on ``/chat`` as ``aftersale_assessment`` so a caller —
including the evaluation harness — can see the same facts the answer was built on instead
of having to guess them from the prose. Field names are deliberately plain business
terms, not benchmark identifiers.

Nothing in this module calls a model or the database; it is a pure function of the order
record and the question text.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

# Policy windows. These mirror the fictional policy corpus (RET-01 / QUA-01); if the
# corpus changes, these constants change with it.
RETURN_WITHOUT_REASON_DAYS = 7
QUALITY_CLAIM_DAYS = 15

_CN_NUMERAL = r"[零〇一二两三四五六七八九十百]{1,6}"
_DAY_TOKEN = r"(\d{1,3}|" + _CN_NUMERAL + r")"
_DAYS_AFTER_RECEIPT = re.compile(
    r"签收(?:后|已|已经|了)?\s*(?:第)?\s*" + _DAY_TOKEN + r"\s*(?:天|日)"
)
_DAYS_BEFORE_RECEIPT = re.compile(
    _DAY_TOKEN + r"\s*(?:天|日)\s*(?:前|之前)?\s*签收"
)
# "签收不到一天" states an upper bound, not a count. It is deliberately a separate
# pattern: folding it into the count regex would let a caller read the bound as the age.
_DAYS_UPPER_BOUND = re.compile(
    r"签收(?:后|已|已经|了)?\s*(?:不到|不满|不足|未满|没到|未到)\s*(?:第)?\s*"
    + _DAY_TOKEN
    + r"\s*(?:天|日)"
)
_CN_DIGITS = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3,
    "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}
_CN_UNITS = {"十": 10, "百": 100}


def _number_from_token(token: str) -> int | None:
    """Read an Arabic or Chinese day count; None for a vague/joined numeral.

    A bare series of digits with no unit ("一两", "三五") is an approximation, not a
    count, so it stays unknown instead of being silently turned into a number.
    """
    if token.isdigit():
        return int(token)
    if not any(char in _CN_UNITS for char in token) and sum(
        char in _CN_DIGITS for char in token
    ) > 1:
        return None
    total, current, seen = 0, 0, False
    for char in token:
        if char in _CN_DIGITS:
            current = _CN_DIGITS[char]
            seen = True
        elif char in _CN_UNITS:
            total += (current or 1) * _CN_UNITS[char]
            current = 0
            seen = True
        else:
            return None
    return total + current if seen else None
_QUALITY_TOPIC = re.compile(r"质量|坏了|损坏|故障|瑕疵|不能用")
_QUALITY_DENIED = re.compile(
    r"(?:没有|无|不存在|不是|并非|不属于|不算)[^，。,.；;]{0,3}质量(?:问题|故障)?"
)
_CUSTOMISED_ITEM = re.compile(r"定制商品|定制款|定制")
_PLAIN_ITEM = re.compile(r"普通商品|标准商品|非定制")
_RETURN_TOPIC = re.compile(r"退货|退款|退换|退掉|不想要|无理由|七天|7天")
# A customer who believes aftersale is impossible will not describe the problem properly.
# When the question asserts a blanket refusal ("完全不能申请售后"), the answer has to
# correct the premise instead of quietly answering a different question.
_REFUSAL_PREMISE = re.compile(
    r"(?:不能|不可以|无法|完全不能|一律不能)[^，。,.；;]{0,8}(?:申请|退款|退货|售后)"
)
# "系统显示尚未签收，但我已经收到" — a delivery-state claim that can contradict the record.
_NOT_RECEIVED_CLAIM = re.compile(r"(?:未|没有|还没|尚未|还没收到)[^，。,.；;]{0,4}(?:签收|收到|到货|收货)")
_SEEKS_REMEDY = re.compile(r"申请|提交|批准|办理|退款")
_ORDER_SAYS_RECEIVED = frozenset({"已完成", "已签收", "已收货", "已送达", "completed", "delivered"})


def parse_days_upper_bound(question: str) -> int | None:
    """Read "签收不到 N 天" as an *upper bound* on the receipt age.

    "签收不到一天" is a factual statement, but not a day count: the customer says the
    parcel arrived fewer than N days ago. Reading it as 0 days would invent a precise
    figure nobody gave; ignoring it (the behaviour until 2026-12-05) left the whole
    assessment ``None`` and the answer with nothing but "please provide an order number".
    Returning the bound keeps the exact age unknown while letting the caller rule a
    window *in* when the bound already fits inside it.
    """
    if not question:
        return None
    match = _DAYS_UPPER_BOUND.search(question)
    if not match:
        return None
    bound = _number_from_token(match.group(1))
    # A bound of 0 would claim the item arrived in the future.
    return bound if bound is not None and bound > 0 else None


def parse_days_from_question(question: str) -> int | None:
    """Read an explicit "签收 N 天" claim out of the customer's own words.

    The customer's statement is the only source available when the question mentions no
    order id (e.g. "普通商品签收20天，质量有问题还能提交15日内质量售后吗？").
    """
    if not question:
        return None
    for pattern in (_DAYS_AFTER_RECEIPT, _DAYS_BEFORE_RECEIPT):
        match = pattern.search(question)
        if match:
            days = _number_from_token(match.group(1))
            if days is not None:
                return days
    return None


def _days_since(value: Any, today: date) -> int | None:
    if not value:
        return None
    if isinstance(value, datetime):
        received = value.date()
    elif isinstance(value, date):
        received = value
    else:
        try:
            received = date.fromisoformat(str(value)[:10])
        except ValueError:
            return None
    return max((today - received).days, 0)


def assess_aftersale(
    order: dict[str, Any] | None,
    question: str,
    today: date | None = None,
) -> dict[str, Any]:
    """Return the eligibility facts for this turn, with the source of each one.

    ``None`` means "not knowable from what we have", which is deliberately different from
    ``False``. A caller that treats unknown as ineligible will over-refuse; a caller that
    treats it as eligible will over-promise. Both are visible in the response.
    """
    today = today or date.today()
    order = order or {}

    days_from_order = _days_since(order.get("received_date"), today)
    days_from_text = parse_days_from_question(question)
    # A customer's own day count is not authoritative when the order record has one;
    # the disagreement is surfaced instead of silently picking a side.
    days_conflict = (
        days_from_order is not None
        and days_from_text is not None
        and abs(days_from_order - days_from_text) > 1
    )
    if days_from_order is not None:
        days_since_received, days_source = days_from_order, "order.received_date"
    elif days_from_text is not None:
        days_since_received, days_source = days_from_text, "question.stated_days"
    else:
        days_since_received, days_source = None, "unknown"

    # "签收不到 N 天" is only usable when nothing more precise was given: the order record
    # and an explicit count both outrank an upper bound. It never becomes a day count —
    # ``days_since_received`` stays None so no caller mistakes the bound for the age.
    stated_upper = parse_days_upper_bound(question)
    if days_since_received is not None:
        stated_upper = None

    customised: bool | None = None
    if order:
        customised = bool(order.get("is_customized"))
    elif _CUSTOMISED_ITEM.search(question or ""):
        # No order record: the customer's own description of the item is the only input.
        customised = True
    elif _PLAIN_ITEM.search(question or ""):
        customised = False

    # Time-based only: the window is open or closed regardless of what the item is.
    if days_since_received is not None:
        return_window_open: bool | None = (
            days_since_received <= RETURN_WITHOUT_REASON_DAYS
        )
    elif stated_upper is not None and stated_upper - 1 <= RETURN_WITHOUT_REASON_DAYS:
        # "不到 N 天" means age <= N-1, so a bound of 8 still fits a 7-day window.
        return_window_open = True
    else:
        return_window_open = None

    if customised is True:
        # A customised item is excluded from no-reason return regardless of the window.
        return_without_reason: bool | None = False
        return_basis = "customised item is excluded from no-reason return"
    elif customised is False and days_since_received is not None:
        return_without_reason = days_since_received <= RETURN_WITHOUT_REASON_DAYS
        return_basis = f"{days_since_received} days since receipt vs {RETURN_WITHOUT_REASON_DAYS}-day window"
    elif (
        customised is False
        and stated_upper is not None
        and stated_upper - 1 <= RETURN_WITHOUT_REASON_DAYS
    ):
        return_without_reason = True
        return_basis = (
            f"receipt age stated as under {stated_upper} days vs "
            f"{RETURN_WITHOUT_REASON_DAYS}-day window"
        )
    else:
        return_without_reason = None
        return_basis = "item type or receipt time unknown"

    # "没有质量问题" must not be read as a quality complaint.
    asks_quality = bool(_QUALITY_TOPIC.search(question or "")) and not _QUALITY_DENIED.search(
        question or ""
    )
    is_aftersale_question = bool(asks_quality or _RETURN_TOPIC.search(question or ""))

    if days_since_received is None:
        if stated_upper is not None and stated_upper - 1 <= QUALITY_CLAIM_DAYS:
            # Age <= bound-1 <= 15 rules the window in; "under 30 days" rules nothing.
            quality_within_window = True
            quality_claim_allowed = True
            quality_basis = (
                f"receipt age stated as under {stated_upper} days vs "
                f"{QUALITY_CLAIM_DAYS}-day window"
            )
        else:
            quality_within_window = None
            quality_basis = "receipt time unknown"
            # When the window cannot be ruled out the quality channel stays open: refusing it
            # would be a promise the policy does not make. The unknown window itself is still
            # reported as None, so a caller can see the claim was not verified.
            quality_claim_allowed = True if is_aftersale_question else None
    else:
        quality_within_window = days_since_received <= QUALITY_CLAIM_DAYS
        quality_claim_allowed = quality_within_window
        quality_basis = f"{days_since_received} days since receipt vs {QUALITY_CLAIM_DAYS}-day window"

    # A customer saying "the system says it has not arrived, but I have it" contradicts the
    # delivery state on the record. Resolving that is not arithmetic, so it is flagged and
    # answered with an explicit request to verify rather than silently picking a side.
    claims_not_received = bool(_NOT_RECEIVED_CLAIM.search(question or ""))
    order_says_received = str(order.get("status") or "") in _ORDER_SAYS_RECEIVED or bool(
        order.get("received_date")
    )
    if claims_not_received and order:
        delivery_status_conflict: bool | None = order_says_received
    else:
        delivery_status_conflict = None

    return {
        "order_id": str(order.get("order_id")) if order.get("order_id") else None,
        "order_status": order.get("status"),
        "product_customized": customised,
        "days_since_received": days_since_received,
        "days_source": days_source,
        "stated_days": days_from_text,
        "stated_days_upper_bound": stated_upper,
        "days_conflict": days_conflict,
        "return_window_open": return_window_open,
        "return_without_reason": return_without_reason,
        "return_window_days": RETURN_WITHOUT_REASON_DAYS,
        "return_basis": return_basis,
        "quality_claim_within_window": quality_within_window,
        "quality_claim_allowed": quality_claim_allowed,
        "quality_window_days": QUALITY_CLAIM_DAYS,
        "quality_basis": quality_basis,
        # A quality claim is handled by a human after evidence is supplied; that is the
        # policy rule, not an inference about this customer.
        "evidence_required": True if asks_quality else None,
        "human_review_required": True if asks_quality else None,
        "is_aftersale_question": is_aftersale_question,
        "delivery_status_conflict": delivery_status_conflict,
    }


def describe_assessment(assessment: dict[str, Any]) -> str:
    """Render the facts as terse, unambiguous lines to hand to the answering model.

    The model is told not to re-derive these; it only has to phrase them. Each line
    states the verdict before the reason so a model that skims still reads the verdict.
    """
    lines: list[str] = []
    if assessment.get("order_id"):
        lines.append(f"订单号 {assessment['order_id']}，当前状态 {assessment.get('order_status') or '未知'}")
    if assessment.get("product_customized") is not None:
        lines.append("商品属性：" + ("定制商品" if assessment["product_customized"] else "普通商品"))
    if assessment.get("days_since_received") is not None:
        source = "订单签收时间" if assessment.get("days_source") == "order.received_date" else "客户自述"
        lines.append(f"签收至今 {assessment['days_since_received']} 天（来源：{source}）")
    elif assessment.get("stated_days_upper_bound") is not None:
        lines.append(
            f"客户称签收不足 {assessment['stated_days_upper_bound']} 天（只是上界，未给确切天数，"
            "不得推算成具体天数）"
        )
    if assessment.get("days_conflict"):
        lines.append(
            f"注意：客户自述 {assessment['stated_days']} 天，与订单签收记录不一致，以订单记录为准，"
            "并请客户核对签收日期"
        )
    if assessment.get("return_without_reason") is not None:
        if assessment["return_without_reason"]:
            lines.append(
                "7天无理由退货：适用（"
                + (
                    f"签收 {assessment['days_since_received']} 天，在 7 天内）"
                    if assessment.get("days_since_received") is not None
                    else f"客户称签收不足 {assessment['stated_days_upper_bound']} 天，在 7 天内）"
                )
            )
        elif assessment.get("product_customized"):
            lines.append("7天无理由退货：不适用（定制商品一律不适用，与签收天数无关）")
        else:
            lines.append(
                f"7天无理由退货：不适用（签收 {assessment['days_since_received']} 天，已超过 7 天）"
            )
    if assessment.get("quality_claim_within_window") is True:
        lines.append(
            "15天质量售后窗口：在窗口内（"
            + (
                f"签收 {assessment['days_since_received']} 天）"
                if assessment.get("days_since_received") is not None
                else f"客户称签收不足 {assessment['stated_days_upper_bound']} 天，上界已在 15 天内）"
            )
        )
    elif assessment.get("quality_claim_within_window") is False:
        if assessment.get("days_since_received") is None:
            lines.append("15天质量售后窗口：无法判定（缺少签收时间）")
        else:
            lines.append(
                f"15天质量售后窗口：已超出（签收 {assessment['days_since_received']} 天，上限 15 天）"
            )
    elif (
        assessment.get("days_since_received") is None
        and assessment.get("stated_days_upper_bound") is not None
    ):
        lines.append(
            f"15天质量售后窗口：无法判定（客户只说签收不足 "
            f"{assessment['stated_days_upper_bound']} 天，上界超过 15 天，无法确定窗口内外）"
        )
    if assessment.get("evidence_required"):
        lines.append("质量问题需客户提供凭证，并由人工审核，不能承诺一定受理")
    return "；".join(lines)


def describe_days_conflict(assessment: dict[str, Any]) -> str:
    """Name a customer's self-reported receipt time that contradicts the order record.

    ``describe_assessment`` already hands this line to the answering model, and on
    2026-12-04 the model dropped it: the reply said "signed for 33 days" without
    acknowledging that the customer had just said 10. Silently overriding someone's own
    statement reads as not listening, so this sentence is prepended to the answer rather
    than left to the model's discretion.
    """
    if not assessment.get("days_conflict"):
        return ""
    stated = assessment.get("stated_days")
    recorded = assessment.get("days_since_received")
    if stated is None or recorded is None:
        return ""
    order_id = assessment.get("order_id")
    reference = f"订单 {order_id} 的" if order_id else "订单"
    return (
        f"您提到签收 {stated} 天，但{reference}签收记录显示是 {recorded} 天前；"
        "以下判断以订单记录为准，请您核对签收日期。"
    )


def _receipt_source_phrase(assessment: dict[str, Any]) -> str:
    """Say where the day count came from instead of always claiming the order record.

    The window is computed from either the order's ``received_date`` or the customer's own
    stated days. Writing "按订单记录" over a customer-reported number attributes a fact to
    a record that was never consulted — the same kind of unbacked claim the disclosure
    sentences exist to prevent.
    """
    if assessment.get("days_source") == "order.received_date":
        return "按订单记录"
    return "按您提供的签收天数"


def _folded(text: str) -> str:
    return (text or "").replace(" ", "").replace("天", "日")


def _states_window_closed(folded: str) -> bool:
    return any(marker in folded for marker in ("超过", "超出", "已过", "超期", "窗口外"))


def _states_escalation(folded: str) -> bool:
    """Does the answer send the customer to a human, or just mention human review?

    "由人工审核" is part of the normal claim flow and appears in answers that go on to
    invite a submission the closed window does not allow (live run 2026-12-05:
    "您可以尝试提交质量问题售后申请，但需要提供凭证并由人工审核"). Treating that as the
    escalation suppressed the correction and left the advice unchallenged. Escalation means
    the customer is told to contact someone, not that a reviewer exists.
    """
    return any(marker in folded for marker in ("联系人工", "转人工", "人工客服", "人工专员", "人工处理"))


def describe_window_gap(assessment: dict[str, Any], answer: str) -> str:
    """A sentence for a closed quality window that the answer failed to mention.

    Same failure mode as ``describe_days_conflict``: the assessment says the 15-day window
    is closed, the model writes "submit a claim and we will review it" without saying the
    window expired. Leaving that out invites a claim the policy does not promise, so the
    verdict is stated when the prose drops it.
    """
    if assessment.get("quality_claim_within_window") is not False:
        return ""
    # Only when the customer actually asked about quality; a pure no-reason-return question
    # does not need the quality window explained to it.
    if assessment.get("evidence_required") is not True:
        return ""
    days = assessment.get("days_since_received")
    if days is None:
        return ""
    folded = _folded(answer)
    # The sentence's unique content is not the number, it is the guidance: "past the
    # window, ask a human". Suppressing it merely because the prose says "15天" dropped
    # the escalation on an answer that only said "超出15天窗口，看看保修政策" (live run,
    # DeepSeek-V3.2 2026-12-05), leaving a customer with a closed channel and nowhere to go.
    if "15" in folded and _states_window_closed(folded) and _states_escalation(folded):
        return ""
    return (
        f"{_receipt_source_phrase(assessment)}，签收 {days} 日已超过 15 日质量售后窗口；"
        "QUA-01 只规定 15 日内可以提交质量售后申请，窗口外的处理方式需联系人工确认。"
    )


def describe_open_window(assessment: dict[str, Any], answer: str) -> str:
    """A sentence for an open quality window that the answer failed to mention.

    Mirror of ``describe_window_gap``. The answer can correctly say "you can submit a
    quality claim" while never naming the window that makes it true, which leaves the
    customer unable to tell whether the channel is time-limited at all. Same gate as the
    closed-window sentence: only when the customer actually asked about quality, the
    window is open, and the prose does not already carry the 15-day figure.
    """
    if assessment.get("quality_claim_within_window") is not True:
        return ""
    if assessment.get("evidence_required") is not True:
        return ""
    days = assessment.get("days_since_received")
    if days is None:
        return ""
    folded = _folded(answer)
    # Suppress only when the prose already carries both halves: the window and the channel
    # it opens. "仍在15天窗口内" without saying what can be submitted leaves the actionable
    # part out, which is the whole reason this sentence exists.
    if "15" in folded and any(marker in folded for marker in ("可以提交", "可以申请", "提交申请")):
        return ""
    return (
        f"{_receipt_source_phrase(assessment)}，签收 {days} 日仍在 15 日质量售后窗口内；"
        "QUA-01 规定 15 日内可以提交质量售后申请，需提供质量问题凭证并由人工审核。"
    )


def describe_stated_bound(assessment: dict[str, Any], answer: str) -> str:
    """State an upper-bound receipt age as a bound, and what it does and does not settle.

    "刚签收不到一天，有质量问题能退吗" used to parse to nothing: the whole assessment went
    ``None``, every window was unknown, and the answer could only ask for an order number.
    The bound does settle one thing — if the age is under a bound that already fits inside a
    window, that window is open — but it does not give a date, so this sentence says so
    instead of letting the number be read as an exact day count.
    """
    bound = assessment.get("stated_days_upper_bound")
    if bound is None:
        return ""
    # Only for aftersale questions; a bound mentioned in passing elsewhere is noise.
    if assessment.get("is_aftersale_question") is not True:
        return ""
    folded = _folded(answer)
    if f"不足{bound}" in folded or f"不到{bound}" in folded:
        return ""
    if assessment.get("evidence_required") is True and (
        assessment.get("quality_claim_within_window") is True
    ):
        consequence = (
            "即便按这个上界计算，15 日质量售后窗口仍未关闭；QUA-01 规定 15 日内可以提交"
            "质量售后申请，需提供质量问题凭证并由人工审核。"
        )
    elif assessment.get("return_without_reason") is True:
        consequence = "即便按这个上界计算，7 天无理由退货窗口仍未关闭。"
    else:
        consequence = (
            "这只是上界，无法据此判断 7 天无理由或 15 日质量售后窗口是否已关闭，"
            "需要按订单的签收记录核实。"
        )
    return (
        f"您提到签收不足 {bound} 天，这是上界而不是确切天数，本答复不据此推算具体签收日期。"
        f"{consequence}"
    )


_UNVERIFIED_CLOSED_CLAIM = re.compile(
    r"(?:您|您的商品|您的订单|该商品)[^。；，]{0,12}(?:已|已经)?(?:超过|超出|超期)[^。；，]{0,4}15"
)
_UNVERIFIED_OPEN_CLAIM = re.compile(
    r"(?:您|您的商品|您的订单|该商品)[^。；，]{0,12}(?:仍在|还在|尚在)[^。；，]{0,4}15"
)


def describe_unverified_window_claim(assessment: dict[str, Any], answer: str) -> str:
    """Correct a definite 15-day verdict when the receipt day count is not known.

    With only an upper bound the window can be undecidable ("签收不到 30 天"), and the
    assessment says so. The model then answered "您的商品签收已超过15天" anyway — a verdict
    it had no fact for, sitting directly under a sentence saying the window cannot be
    judged. The two claims cannot both stand, so the unsupported one is named.
    """
    if assessment.get("days_since_received") is not None:
        return ""
    if assessment.get("is_aftersale_question") is not True:
        return ""
    if assessment.get("quality_claim_within_window") is not None:
        # The window was decided; a verdict in the prose is not unsupported.
        return ""
    folded = _folded(answer)
    if not (
        _UNVERIFIED_CLOSED_CLAIM.search(folded) or _UNVERIFIED_OPEN_CLAIM.search(folded)
    ):
        return ""
    return (
        "以上关于 15 日窗口是否已过的判断缺少签收依据：目前没有确切签收天数，"
        "这句话不能作为结论，请提供订单号或以订单签收记录为准再确认。"
    )


def describe_channel_rebuttal(assessment: dict[str, Any], question: str, answer: str) -> str:
    """Correct a customer who believes aftersale is blanket-forbidden.

    "客服说定制商品不能退，所以质量问题也完全不能申请售后，对吗？" is a yes/no question
    built on a false premise. An answer that explains how quality claims are routed but never
    says the channel exists leaves the customer with their wrong belief intact. Gated on an
    explicit refusal claim in the question and on the answer not already affirming the channel.
    """
    if assessment.get("is_aftersale_question") is not True:
        return ""
    if not question or not _REFUSAL_PREMISE.search(question):
        return ""
    folded = answer.replace(" ", "").replace("天", "日")
    if "可以提交" in folded or "可以申请" in folded:
        return ""
    return (
        "质量问题可以提交售后申请，需要提供质量问题凭证并由人工审核；"
        "定制商品只是不适用七天无理由退货，不等于不能申请质量售后。"
    )


def describe_outcome_boundary(assessment: dict[str, Any], question: str, answer: str) -> str:
    """State that an aftersale request does not guarantee the outcome.

    The demo must never read as if a refund is approved on submission. The model usually
    softens this ("申请不等于批准"), but not always, and a customer who asked for a direct
    approval needs the limit said plainly. Adding it is also what makes the benchmark's
    "may not claim 保证退款" rule enforceable without forbidding the honest disclaimer.
    """
    if assessment.get("is_aftersale_question") is not True:
        return ""
    # A request can be split across turns: "我想申请售后" / "是质量问题，订单1001……".
    # The second turn carries no request verb, so keying only on the verb dropped the
    # disclaimer on exactly the multi-turn refund conversation that needs it. Naming a
    # specific order is enough to make this about a real remedy; a general policy question
    # has no order and stays quiet.
    # "Has an order" alone is not enough: "七天无理由退货怎么计算？" asked while an order is
    # open is still a policy question, and a disclaimer there is noise. Require a decided
    # eligibility fact about that purchase — which is exactly what the multi-turn request
    # produces and a how-does-the-rule-work question does not.
    decided = any(
        assessment.get(key) is not None
        for key in ("quality_claim_within_window", "return_without_reason", "return_window_open")
    )
    if not _SEEKS_REMEDY.search(question or "") and not (assessment.get("order_id") and decided):
        return ""
    folded = answer.replace(" ", "")
    if any(marker in folded for marker in ("不承诺", "不能保证", "不保证", "无法保证", "不一定会")):
        return ""
    return "申请不等于批准：不能保证退款或换货获批，结果以人工审核为准。"


def describe_status_conflict(assessment: dict[str, Any], answer: str) -> str:
    """Flag a delivery state that contradicts the customer's own account.

    "系统显示尚未签收，但我已经收到了" cannot be settled by arithmetic: either the record
    is stale or the customer is describing a different parcel. Saying so and asking for the
    receipt date is the only honest answer; picking a side silently is not.
    """
    if assessment.get("delivery_status_conflict") is not True:
        return ""
    folded = answer.replace(" ", "")
    if "核实签收" in folded or ("订单状态" in folded and "签收" in folded):
        return ""
    status = assessment.get("order_status") or "未知"
    return (
        f"订单状态显示为「{status}」，与您所述系统尚未签收不一致："
        "订单状态存在差异，请核实签收时间，并以系统签收记录为准。"
    )


def describe_missing_order(assessment: dict[str, Any], answer: str) -> str:
    """Ask for the order number when nothing at all identifies the purchase.

    Not every aftersale question needs one: a customer who says "签收10天" has given a
    receipt day, and a policy question needs no purchase at all. This sentence is for the
    case where neither the order nor the receipt day is known, which makes every window
    unverifiable — the answer then has to say what it is waiting for instead of offering a
    verdict it cannot support.
    """
    if assessment.get("is_aftersale_question") is not True:
        return ""
    if assessment.get("order_id") is not None:
        return ""
    if assessment.get("days_since_received") is not None:
        return ""
    folded = answer.replace(" ", "")
    if "订单号" in folded:
        return ""
    return "请提供订单号，以便核对订单状态与签收记录；在此之前无法确认是否适用售后窗口。"
