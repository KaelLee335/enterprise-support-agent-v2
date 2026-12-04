from typing import Any, TypedDict


class SupportState(TypedDict, total=False):
    question: str
    # Plan-only turn: assess a write request but never create the approval or pause the
    # graph. Declared here because LangGraph drops input keys that the state does not list.
    dry_run: bool
    conversation: list[dict[str, Any]]
    trace_id: str
    thread_id: str
    tenant_id: str
    user_id: str
    user_role: str
    customer_id: str | None
    run_id: str
    ticket_id: str | None
    database_path: str
    intent: str
    order_id: str | None
    # A question can ask about an order and a policy at the same time, e.g.
    # "order 1001 is customised, can I still return it within 7 days?". The
    # order lookup runs first, then retrieval uses the order facts as context.
    needs_policy: bool
    order_context: str | None
    clarify_reason: str | None
    refusal_reason: str | None
    order: dict[str, Any] | None
    shipment: dict[str, Any] | None
    platform_order: dict[str, Any] | None
    platform_logistics: dict[str, Any] | None
    aftersale_eligibility: dict[str, Any] | None
    # Deterministic window arithmetic (days since receipt, customised item, 7/15-day
    # windows) computed in Python and surfaced on /chat as `aftersale_assessment`.
    aftersale_assessment: dict[str, Any] | None
    evidence: list[dict[str, Any]]
    answer: str
    citations: list[str]
    citations_valid: bool
    error: str | None
    approval_ready: bool
    approval_status: str | None
    pending_action: dict[str, Any] | None
