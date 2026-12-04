"""Read-only ticket operation metrics (Phase 2, P2.2).

The definitions live in ``docs/phase2_scope.md`` and are deliberately narrow, because a
metric whose denominator is ambiguous is worse than no metric:

* status distribution counts the tickets the caller may see, nothing else;
* open age is measured only for ``open`` / ``in_progress`` / ``waiting_customer`` /
  ``waiting_approval`` — a resolved ticket has no "open age";
* first response is the customer's first message → the first ``service`` / ``agent``
  message. Tickets without a reply are counted separately instead of being folded into
  the mean as zero, which would make a queue look healthy precisely when nobody answers.

This module is pure: it takes rows and a clock, so the arithmetic is testable without a
database and without freezing wall time.
"""

from __future__ import annotations

from datetime import datetime, timezone
from statistics import median
from typing import Any, Iterable

STATUSES = ("open", "in_progress", "waiting_customer", "waiting_approval", "resolved", "closed")
OPEN_STATUSES = ("open", "in_progress", "waiting_customer", "waiting_approval")


def parse_timestamp(value: Any) -> datetime | None:
    """Parse the ISO-8601 strings this project stores, or return ``None``.

    Stored timestamps are timezone-aware (``+00:00``) but older rows and imported files
    may carry ``Z`` or omit the offset entirely. A naive value is read as UTC rather than
    as local time, so a metric cannot shift by the host's timezone.
    """
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _summary(durations: list[float]) -> dict[str, Any]:
    if not durations:
        return {"avg_seconds": None, "median_seconds": None, "max_seconds": None}
    return {
        "avg_seconds": round(sum(durations) / len(durations), 1),
        "median_seconds": round(float(median(durations)), 1),
        "max_seconds": round(max(durations), 1),
    }


def compute_ticket_metrics(
    rows: Iterable[dict[str, Any]], *, now: datetime | None = None
) -> dict[str, Any]:
    """Aggregate one page of scoped tickets into the P2.2 metric block.

    ``rows`` must already be filtered by the caller's identity; this function never
    widens scope. Each row needs ``ticket_id``, ``status``, ``created_at`` and may carry
    ``first_customer_message_at`` / ``first_response_at``.
    """
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    by_status = {status: 0 for status in STATUSES}
    open_ages: list[float] = []
    oldest: tuple[float, str] | None = None
    response_durations: list[float] = []
    answered = unanswered = unmeasurable = 0
    counted = 0

    for row in rows:
        counted += 1
        status = str(row.get("status") or "")
        if status in by_status:
            by_status[status] += 1

        created = parse_timestamp(row.get("created_at"))
        if status in OPEN_STATUSES and created is not None:
            age = (current - created).total_seconds()
            if age < 0:
                # A creation time in the future is bad data, not a negative age.
                age = 0.0
            open_ages.append(age)
            if oldest is None or age > oldest[0]:
                oldest = (age, str(row.get("ticket_id") or ""))

        first_customer = parse_timestamp(row.get("first_customer_message_at"))
        first_response = parse_timestamp(row.get("first_response_at"))
        if first_response is None:
            unanswered += 1
        elif first_customer is None or first_response < first_customer:
            # A reply with no customer question (or one stamped before it) cannot be
            # timed; counting it as zero would understate the real first-response time.
            unmeasurable += 1
        else:
            answered += 1
            response_durations.append((first_response - first_customer).total_seconds())

    response = {"answered": answered, "unanswered": unanswered, "unmeasurable": unmeasurable}
    response.update(_summary(response_durations))

    open_age = {"count": len(open_ages), "oldest_ticket_id": None}
    open_age.update(_summary(open_ages))
    if oldest is not None:
        open_age["oldest_ticket_id"] = oldest[1]

    return {
        "generated_at": current.isoformat(),
        "total": counted,
        "by_status": by_status,
        "open_age": open_age,
        "first_response": response,
    }
