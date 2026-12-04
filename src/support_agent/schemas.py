from typing import Any

from pydantic import BaseModel, Field
from typing import Literal


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    thread_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    ticket_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    # Plan-only turn: a write request is assessed and answered, but no approval task is
    # created and the graph does not pause on an interrupt. This exists so an evaluation
    # harness can send refund/ticket wording without leaving approval rows behind; the
    # response says `dry_run_planned` instead of `pending`, which is the difference between
    # "an approval is waiting for a human" and "this run only described what it would ask".
    dry_run: bool = False


class EvidenceResponse(BaseModel):
    source_id: str
    title: str
    content: str
    distance: float


class SafetyAssessmentResponse(BaseModel):
    """Deterministic verdicts about access control and clarification.

    ``authorized`` is ``None`` when the turn did not adjudicate access at all (a policy
    question grants and denies nothing), so callers must not read ``None`` as ``False``.
    """

    authorized: bool | None = None
    personal_data_disclosed: bool
    clarification_required: bool
    clarification_missing: list[str] = Field(default_factory=list)
    clarify_reason: str | None = None
    refusal_reason: str | None = None


class ChatResponse(BaseModel):
    answer: str
    intent: str
    order: dict[str, Any] | None = None
    shipment: dict[str, Any] | None = None
    platform_order: dict[str, Any] | None = None
    platform_logistics: dict[str, Any] | None = None
    aftersale_eligibility: dict[str, Any] | None = None
    # Window arithmetic the answer was built on, so callers can check the conclusion
    # instead of inferring it from the prose.
    aftersale_assessment: dict[str, Any] | None = None
    # Access-control and clarification verdicts the answer was built on (same reason as
    # `aftersale_assessment`: the caller should not have to infer them from the prose).
    safety: SafetyAssessmentResponse | None = None
    evidence: list[EvidenceResponse] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)
    citations_valid: bool | None = None
    error: str | None = None
    thread_id: str
    ticket_id: str | None = None
    run_id: str
    trace_id: str
    action_id: str | None = None
    approval_status: str | None = None
    pending_action: dict[str, Any] | None = None
    events: list[dict[str, Any]] = Field(default_factory=list)


class TicketCreateRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=300)
    customer_id: str | None = Field(default=None, min_length=1, max_length=100)


class TicketMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class TicketStatusRequest(BaseModel):
    status: Literal[
        "open", "in_progress", "waiting_customer", "waiting_approval", "resolved", "closed"
    ]


class TicketMessageResponse(BaseModel):
    message_id: str
    sender_id: str | None = None
    sender_role: str
    content: str
    run_id: str | None = None
    created_at: str


class TicketResponse(BaseModel):
    ticket_id: str
    tenant_id: str
    customer_id: str
    store_id: str | None = None
    order_id: str | None = None
    order_source: str
    subject: str
    status: str
    priority: str
    thread_id: str | None = None
    created_at: str
    updated_at: str
    messages: list[TicketMessageResponse] = Field(default_factory=list)


class TicketStatusDistribution(BaseModel):
    open: int
    in_progress: int
    waiting_customer: int
    waiting_approval: int
    resolved: int
    closed: int


class TicketDurationSummary(BaseModel):
    count: int
    avg_seconds: float | None = None
    median_seconds: float | None = None
    max_seconds: float | None = None


class TicketOpenAge(TicketDurationSummary):
    oldest_ticket_id: str | None = None


class TicketFirstResponse(BaseModel):
    """``unanswered`` is a count, not a zero duration.

    Folding unanswered tickets into the mean would make a growing backlog look like a
    fast queue, so they are reported separately. ``unmeasurable`` covers rows that have a
    reply but no customer message to measure from (imported data can look like that).
    """

    answered: int
    unanswered: int
    unmeasurable: int
    avg_seconds: float | None = None
    median_seconds: float | None = None
    max_seconds: float | None = None


class TicketMetricsResponse(BaseModel):
    generated_at: str
    total: int
    by_status: TicketStatusDistribution
    open_age: TicketOpenAge
    first_response: TicketFirstResponse


class TicketRunSummary(BaseModel):
    """Metadata of an agent run the caller can actually open."""

    run_id: str
    trace_id: str | None = None
    intent: str | None = None
    status: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    message_count: int


class TicketRunVerdict(BaseModel):
    """``checked`` = there was a run id to look at at all.

    Without it a ticket whose messages carry no run ids reports ``resolvable=True`` and
    reads like "verified"; nothing was verified, there was nothing to check.
    ``resolvable`` = every run id points at a row; ``openable`` = the caller may open them.
    A service agent reading a customer's ticket normally gets ``resolvable=True`` with
    ``openable=False``: the ids are real, the runs belong to someone else.
    """

    checked: bool
    resolvable: bool
    openable: bool


class TicketRunMessageCounts(BaseModel):
    total: int
    with_run: int
    by_linkage: dict[str, int]


class TicketRunLink(BaseModel):
    message_id: str | None = None
    sender_role: str | None = None
    run_id: str | None = None
    linkage: Literal["linked", "foreign_run", "missing_run", "unlinked"]


class TicketRunsResponse(BaseModel):
    ticket_id: str
    verdict: TicketRunVerdict
    messages: TicketRunMessageCounts
    runs: list[TicketRunSummary] = Field(default_factory=list)
    foreign_run_ids: list[str] = Field(default_factory=list)
    missing_run_ids: list[str] = Field(default_factory=list)
    links: list[TicketRunLink] = Field(default_factory=list)


class ApprovalDecision(BaseModel):
    approved: bool
    comment: str = Field(default="", max_length=1000)


class ApprovalAssignmentRequest(BaseModel):
    approver_id: str = Field(min_length=1, max_length=128)


class TenantUserRoleRequest(BaseModel):
    role: Literal["customer", "service", "approver", "admin"]
    customer_id: str | None = None


class ApprovalResponse(BaseModel):
    thread_id: str
    approval_status: str
    answer: str
    requester_id: str | None = None
    actor_id: str | None = None
    approver_id: str | None = None
    action_id: str | None = None
    run_id: str | None = None
    trace_id: str | None = None
    resume_status: str | None = None
    pending_action: dict[str, Any] | None = None
    error: str | None = None
    events: list[dict[str, Any]] = Field(default_factory=list)
    question: str | None = None
    order: dict[str, Any] | None = None
    evidence: list[EvidenceResponse] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)


class AgentFeedback(BaseModel):
    run_id: str = Field(min_length=1, max_length=64)
    label: Literal["helpful", "unhelpful", "incorrect", "unsupported"]


class OrderResponse(BaseModel):
    order_id: str
    tenant_id: str
    customer_id: str | None = None
    product: str
    product_type: str | None = None
    is_customized: bool
    quantity: int
    amount_cents: int | None = None
    currency: str
    status: str
    created_date: str | None = None
    paid_date: str | None = None
    shipped_date: str | None = None
    received_date: str | None = None
    feedback_date: str | None = None
    issue_description: str | None = None
    refund_started_date: str | None = None
    refund_completed_date: str | None = None
    is_demo: bool


class AftersaleCreateRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=500)
    idempotency_key: str = Field(min_length=8, max_length=128)
    confirmed: bool = False


class DemoAftersaleResponse(BaseModel):
    request_id: str
    aftersale_id: str | None = None
    order_id: str
    status: str
    message: str
    demo_only: bool = True


class WebhookReceiptResponse(BaseModel):
    event_id: str
    event_type: str
    order_id: str
    order_status: str
    duplicate: bool
    demo_only: bool = True


class AgentRunResponse(BaseModel):
    run_id: str
    trace_id: str
    user_id: str
    tenant_id: str
    intent: str | None = None
    status: str
    error_type: str | None = None
    started_at: str
    finished_at: str | None = None
    is_demo: bool
