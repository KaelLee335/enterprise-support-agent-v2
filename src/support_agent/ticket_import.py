"""Idempotent import of a fictional ticket corpus into the demo database.

Why this is a separate module instead of a reuse of ``create_support_ticket``: that path
models *one authenticated customer creating one ticket*, and it deliberately derives the
tenant from the caller's token. A historical import has no caller identity — the record
carries its own tenant and customer — so the checks it needs are different ones (does the
tenant exist, does the customer belong to that tenant, was this ticket already imported,
and does the existing row still say what the corpus says).

Idempotency key is ``(tenant_id, ticket_id)``. A re-import of identical content counts as
``skipped_present``; a row whose core fields or messages differ counts as a conflict and is
**not** overwritten. Silently rewriting an existing ticket would let a corpus edit mutate
history, which is exactly what an import must not do.

SQLite only. The demo stack runs on SQLite; a PostgreSQL implementation belongs in the
repository layer and is deliberately not guessed at here.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable
from uuid import NAMESPACE_URL, uuid5

from support_agent.db import connect

TICKET_STATUSES = {
    "open",
    "in_progress",
    "waiting_customer",
    "waiting_approval",
    "resolved",
    "closed",
}
TICKET_PRIORITIES = {"low", "normal", "high", "urgent"}
MESSAGE_ROLES = {"customer", "service", "agent"}

_REQUIRED_FIELDS = ("ticket_id", "tenant_id", "customer_id", "subject", "status", "created_at")


class CorpusError(ValueError):
    """The corpus file itself is unreadable or not the expected shape."""


@dataclass
class ImportReport:
    """Counts a caller can act on, plus the exact rows that were refused."""

    dry_run: bool
    planned: int = 0
    inserted: int = 0
    would_insert: int = 0
    skipped_present: int = 0
    conflicts: list[str] = field(default_factory=list)
    rejected: list[dict[str, str]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.conflicts and not self.rejected

    def as_dict(self) -> dict[str, Any]:
        return {
            "dry_run": self.dry_run,
            "planned": self.planned,
            "inserted": self.inserted,
            "would_insert": self.would_insert,
            "skipped_present": self.skipped_present,
            "conflicts": sorted(self.conflicts),
            "rejected": self.rejected,
            "ok": self.ok,
        }


def load_corpus(path: Path) -> list[dict[str, Any]]:
    """Read a JSONL corpus, failing loudly with the offending line number."""
    records: list[dict[str, Any]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as error:
            raise CorpusError(f"{path}:{number}: invalid JSON ({error.msg})") from error
        if not isinstance(record, dict):
            raise CorpusError(f"{path}:{number}: expected one JSON object per line")
        records.append(record)
    return records


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _validate(connection: Any, record: dict[str, Any]) -> str | None:
    """Return the reason this record cannot be imported, or ``None`` when it can."""
    missing = [name for name in _REQUIRED_FIELDS if not str(record.get(name) or "").strip()]
    if missing:
        return f"missing field(s): {', '.join(missing)}"

    tenant_id = record["tenant_id"]
    customer_id = record["customer_id"]
    if connection.execute(
        "SELECT 1 FROM tenants WHERE tenant_id=?", (tenant_id,)
    ).fetchone() is None:
        return f"unknown tenant: {tenant_id}"

    customer = connection.execute(
        "SELECT is_active FROM customers WHERE tenant_id=? AND customer_id=?",
        (tenant_id, customer_id),
    ).fetchone()
    if customer is None:
        return f"unknown customer {customer_id} in tenant {tenant_id}"
    if not customer["is_active"]:
        return f"inactive customer: {customer_id}"

    status = record["status"]
    if status not in TICKET_STATUSES:
        return f"invalid status: {status}"
    priority = record.get("priority", "normal")
    if priority not in TICKET_PRIORITIES:
        return f"invalid priority: {priority}"

    if _parse_timestamp(record["created_at"]) is None:
        return f"invalid created_at: {record['created_at']}"
    updated_at = record.get("updated_at")
    if updated_at is not None and _parse_timestamp(updated_at) is None:
        return f"invalid updated_at: {updated_at}"

    order_id = record.get("order_id")
    if order_id:
        if connection.execute(
            "SELECT 1 FROM orders WHERE tenant_id=? AND order_id=?", (tenant_id, order_id)
        ).fetchone() is None:
            return f"unknown order {order_id} in tenant {tenant_id}"

    messages = record.get("messages") or []
    if not isinstance(messages, list):
        return "messages must be a list"
    for index, message in enumerate(messages, start=1):
        if not isinstance(message, dict):
            return f"message {index} is not an object"
        if message.get("sender_role") not in MESSAGE_ROLES:
            return f"message {index}: invalid sender_role {message.get('sender_role')!r}"
        if not str(message.get("content") or "").strip():
            return f"message {index}: empty content"
        if _parse_timestamp(message.get("created_at")) is None:
            return f"message {index}: invalid created_at"
    return None


def _message_key(message: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(message.get("sender_role")),
        str(message.get("content") or "").strip(),
        str(message.get("created_at")),
    )


def _existing_matches(connection: Any, record: dict[str, Any]) -> bool:
    """True when the stored ticket already holds exactly this corpus row."""
    row = connection.execute(
        """SELECT customer_id, order_id, subject, status, priority
           FROM support_tickets WHERE tenant_id=? AND ticket_id=?""",
        (record["tenant_id"], record["ticket_id"]),
    ).fetchone()
    if row is None:
        return False
    expected = (
        record["customer_id"],
        record.get("order_id"),
        str(record["subject"]).strip(),
        record["status"],
        record.get("priority", "normal"),
    )
    stored = (
        row["customer_id"],
        row["order_id"],
        row["subject"],
        row["status"],
        row["priority"],
    )
    if stored != expected:
        return False

    stored_messages = [
        (message["sender_role"], (message["content"] or "").strip(), message["created_at"])
        for message in connection.execute(
            """SELECT sender_role, content, created_at FROM ticket_messages
               WHERE tenant_id=? AND ticket_id=? ORDER BY created_at, message_id""",
            (record["tenant_id"], record["ticket_id"]),
        ).fetchall()
    ]
    expected_messages = [
        _message_key(message) for message in (record.get("messages") or [])
    ]
    # Stored order is (created_at, message_id); compare as a multiset so two messages that
    # share a timestamp cannot make an identical ticket look changed.
    return sorted(stored_messages) == sorted(expected_messages)


def _insert(connection: Any, record: dict[str, Any]) -> None:
    tenant_id = record["tenant_id"]
    ticket_id = record["ticket_id"]
    created_at = record["created_at"]
    updated_at = record.get("updated_at") or created_at
    connection.execute(
        """INSERT INTO support_tickets
           (ticket_id, tenant_id, customer_id, store_id, order_id, order_source, subject,
            status, priority, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, 'internal', ?, ?, ?, ?, ?)""",
        (
            ticket_id,
            tenant_id,
            record["customer_id"],
            record.get("store_id"),
            record.get("order_id"),
            str(record["subject"]).strip(),
            record["status"],
            record.get("priority", "normal"),
            created_at,
            updated_at,
        ),
    )
    for index, message in enumerate(record.get("messages") or []):
        # Deterministic ids keep a second import of the same corpus byte-identical instead
        # of minting new message ids for content that did not change.
        message_id = uuid5(
            NAMESPACE_URL, f"support-agent/ticket/{tenant_id}/{ticket_id}/{index}"
        ).hex
        connection.execute(
            """INSERT INTO ticket_messages
               (message_id, tenant_id, ticket_id, sender_id, sender_role, content, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                message_id,
                tenant_id,
                ticket_id,
                message.get("sender_id"),
                message["sender_role"],
                str(message["content"]).strip(),
                message["created_at"],
            ),
        )


def import_tickets(
    database_path: Path,
    records: Iterable[dict[str, Any]],
    *,
    apply: bool = False,
) -> ImportReport:
    """Validate every record, then insert the valid ones in one transaction if ``apply``.

    Validation and the idempotency check happen inside the same connection/transaction as
    the insert, so a concurrent run cannot pass the check and then double-insert.
    """
    report = ImportReport(dry_run=not apply)
    seen: dict[tuple[str, str], int] = {}

    connection = connect(database_path)
    connection.isolation_level = None  # we own the transaction boundary explicitly
    try:
        connection.execute("BEGIN IMMEDIATE")
        for position, record in enumerate(records, start=1):
            report.planned += 1
            ticket_id = str(record.get("ticket_id") or "").strip()
            tenant_id = str(record.get("tenant_id") or "").strip()
            key = (tenant_id, ticket_id)

            if key in seen:
                report.rejected.append(
                    {
                        "ticket_id": ticket_id,
                        "reason": f"duplicate ticket_id in corpus (first seen at record {seen[key]})",
                    }
                )
                continue

            reason = _validate(connection, record)
            if reason is not None:
                report.rejected.append({"ticket_id": ticket_id or f"record {position}", "reason": reason})
                continue
            seen[key] = position

            exists = connection.execute(
                "SELECT 1 FROM support_tickets WHERE tenant_id=? AND ticket_id=?",
                (tenant_id, ticket_id),
            ).fetchone()
            if exists is not None:
                if _existing_matches(connection, record):
                    report.skipped_present += 1
                else:
                    report.conflicts.append(ticket_id)
                continue

            _insert(connection, record)
            report.inserted += 1

        if apply and report.inserted:
            connection.commit()
        else:
            connection.rollback()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    # A dry run reports what it *would* write; it must never claim to have written it.
    if report.dry_run:
        report.would_insert = report.inserted
        report.inserted = 0
    return report
