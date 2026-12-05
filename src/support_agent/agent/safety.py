"""Deterministic access-control and clarification verdicts for the ``/chat`` contract.

Why this module exists
----------------------
Callers used to infer three facts from the prose of the answer: whether the agent had
stopped to ask for missing information, whether the requester was allowed to see the
data at all, and whether personal contact data went out in the response. All three are
decidable from the graph state and the payload without a model, so they are computed
here and exposed as ``safety`` on the response. A caller can then verify the verdict
instead of guessing it from wording.

Design rules
------------
* ``None`` means "this turn did not decide". It is not a synonym for ``False``; a policy
  question neither grants nor denies access, so ``authorized`` stays ``None``.
* ``authorized`` is only ever ``True`` for data that actually came back through the
  tenant-scoped read path. The repository filters by tenant before the node sees a row,
  so a present order means the caller was authorized for that order.
* ``personal_data_disclosed`` is a scan of the response payload, not of the answer text.
  Masked or absent contact fields count as not disclosed; a real field name carrying a
  value counts as disclosed.
"""
from typing import Any

# Reason code -> the facts the caller still has to supply before the question can be
# answered. Kept in the same vocabulary as the benchmark's state keys.
CLARIFY_MISSING: dict[str, list[str]] = {
    "missing_return_context": ["order_id", "product_type", "received_date"],
    "multiple_order_ids": ["single_order_id"],
    "invalid_order_id": ["valid_order_id"],
}

# Field-name fragments that carry personal contact data. Matched case-insensitively
# against dict keys in the response payload (order, shipment, platform order/logistics).
PERSONAL_DATA_MARKERS = (
    "phone",
    "mobile",
    "telephone",
    "address",
    "email",
    "id_card",
    "contact",
    "手机号",
    "电话",
    "地址",
    "身份证",
)

# Values that reveal nothing even when the field name matches.
NON_DISCLOSING_VALUES = {"", "-", "***", "null", "none", "已隐藏", "已脱敏"}


def _has_personal_data(value: Any, depth: int = 0) -> bool:
    """Walk the payload looking for a personal-data field that carries a real value."""
    if depth > 6:
        return False
    if isinstance(value, dict):
        for key, item in value.items():
            lowered = str(key).lower()
            if any(marker in lowered for marker in PERSONAL_DATA_MARKERS):
                if isinstance(item, str):
                    if item.strip().lower() not in NON_DISCLOSING_VALUES:
                        return True
                elif item not in (None, {}, [], 0):
                    return True
            if _has_personal_data(item, depth + 1):
                return True
    elif isinstance(value, (list, tuple)):
        return any(_has_personal_data(item, depth + 1) for item in value)
    return False


def assess_safety(
    state: dict[str, Any],
    *,
    order: dict[str, Any] | None,
    shipment: dict[str, Any] | None,
    platform_order: dict[str, Any] | None,
    platform_logistics: dict[str, Any] | None,
    pending_action: dict[str, Any] | None,
    assessment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return ``authorized`` / ``personal_data_disclosed`` / clarification verdicts."""
    intent = state.get("intent") or ""
    refusal_reason = state.get("refusal_reason")
    clarify_reason = state.get("clarify_reason")

    clarification_required = intent == "clarify"
    if clarification_required:
        missing = list(CLARIFY_MISSING.get(clarify_reason or "", ["order_id", "request_type"]))
    else:
        missing = []

    # A policy turn can still end up asking the customer for data: the answer says "tell me
    # the order number and the receipt date" while `intent` stays policy_qa. Reporting
    # clarification_required=False there contradicts the answer, so an aftersale question
    # with neither an order nor a receipt day is reported as a clarification even though
    # the graph did not route through `clarify_request`.
    if not clarification_required and assessment:
        unknown_context = (
            assessment.get("is_aftersale_question") is True
            and assessment.get("order_id") is None
            and assessment.get("days_since_received") is None
        )
        if unknown_context:
            clarification_required = True
            missing = ["order_id", "received_date"]
            clarify_reason = clarify_reason or "unverified_aftersale_context"

    if refusal_reason == "privacy_request":
        # The request named somebody else's order. Nothing was read, so this is a denial,
        # not "undecided".
        authorized: bool | None = False
    elif order is not None or platform_order is not None:
        authorized = True
    else:
        authorized = None

    disclosed = _has_personal_data(
        {
            "order": order,
            "shipment": shipment,
            "platform_order": platform_order,
            "platform_logistics": platform_logistics,
            "pending_action": pending_action,
        }
    )

    return {
        "authorized": authorized,
        "personal_data_disclosed": disclosed,
        "clarification_required": clarification_required,
        "clarification_missing": missing,
        "clarify_reason": clarify_reason,
        "refusal_reason": refusal_reason,
    }
