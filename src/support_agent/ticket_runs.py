"""P2.3 ticket <-> agent run linkage.

A ``run_id`` on a ticket message is a correlation claim, not evidence. It only
means something if it resolves to an ``agent_runs`` row *and* the caller is
allowed to open that run through ``GET /agent-runs/{run_id}``. Four outcomes are
kept apart on purpose:

``linked``
    The run exists in this tenant and this caller can open it.
``foreign_run``
    The run exists, but belongs to another user in the same tenant. This is the
    normal case for a service agent reading a customer's ticket: the ticket is
    visible, the customer's run is not. Reporting it as "missing" would be a lie.
``missing_run``
    The message carries a ``run_id`` with no matching row — a deleted demo run,
    or an imported message whose id came from another environment. The
    correlation id points nowhere; that must be surfaced, never dropped.
``unlinked``
    The message has no ``run_id`` at all. Expected for imported corpus messages
    and for anything written outside ``/chat``.

The caller gets three independent flags instead of one vague "ok":

``checked``
    There was at least one ``run_id`` to look at. Without this flag a ticket with no
    runs at all reports ``resolvable=True`` and reads like "verified" — it is not,
    nothing was checked. An imported corpus ticket looks exactly like that.
``resolvable``
    Every referenced ``run_id`` resolves to a row in this tenant.
``openable``
    Every referenced run can be opened by this caller. A service agent will
    usually see ``resolvable=True, openable=False``; that is correct, not a bug.

Only ``linked`` runs carry metadata. ``foreign_run`` ids appear as bare ids:
the run's status is not secret, but one rule for both endpoints beats two
slightly different ones.
"""

from __future__ import annotations

from typing import Any, Iterable

LINKAGE_STATES = ("linked", "foreign_run", "missing_run", "unlinked")

RUN_FIELDS = ("run_id", "trace_id", "intent", "status", "started_at", "finished_at")


def classify_linkage(row: dict[str, Any], caller_user_id: str | None) -> str:
    """Verdict for a single message row produced by the ticket/run join."""
    run_id = row.get("run_id")
    if not run_id:
        return "unlinked"
    if not row.get("resolved_run_id"):
        return "missing_run"
    if row.get("run_user_id") != caller_user_id:
        return "foreign_run"
    return "linked"


def summarize_ticket_runs(
    rows: Iterable[dict[str, Any]],
    *,
    ticket_id: str | None = None,
    caller_user_id: str | None,
) -> dict[str, Any]:
    """Build the ``GET /tickets/{id}/runs`` payload from joined message rows.

    One agent turn writes two messages (the question and the answer) under the
    same ``run_id``, so runs are de-duplicated by id and carry ``message_count``.
    A naive implementation reports two runs per turn.
    """
    by_linkage = {state: 0 for state in LINKAGE_STATES}
    links: list[dict[str, Any]] = []
    runs: dict[str, dict[str, Any]] = {}
    foreign_ids: list[str] = []
    missing_ids: list[str] = []
    total = 0

    for row in rows:
        total += 1
        state = classify_linkage(row, caller_user_id)
        by_linkage[state] += 1
        run_id = row.get("run_id")
        links.append(
            {
                "message_id": row.get("message_id"),
                "sender_role": row.get("sender_role"),
                "run_id": run_id,
                "linkage": state,
            }
        )
        if state == "linked":
            entry = runs.get(run_id)
            if entry is None:
                entry = {field: row.get(f"run_{field}") for field in RUN_FIELDS}
                entry["run_id"] = run_id
                entry["message_count"] = 0
                runs[run_id] = entry
            entry["message_count"] += 1
        elif state == "foreign_run" and run_id not in foreign_ids:
            foreign_ids.append(run_id)
        elif state == "missing_run" and run_id not in missing_ids:
            missing_ids.append(run_id)

    ordered_runs = sorted(
        runs.values(),
        key=lambda item: (item.get("started_at") or "", item["run_id"]),
    )

    return {
        "ticket_id": ticket_id,
        "verdict": {
            "checked": by_linkage["unlinked"] != total,
            "resolvable": not missing_ids,
            "openable": not missing_ids and not foreign_ids,
        },
        "messages": {
            "total": total,
            "with_run": total - by_linkage["unlinked"],
            "by_linkage": by_linkage,
        },
        "runs": ordered_runs,
        "foreign_run_ids": foreign_ids,
        "missing_run_ids": missing_ids,
        "links": links,
    }
