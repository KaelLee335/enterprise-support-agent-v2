"""P2.2 ticket operation metrics: definitions are the contract.

Two layers are tested: the arithmetic (pure, with an injected clock) and the endpoint
(scoped by identity, and not shadowed by ``/tickets/{ticket_id}``). The cases that matter
most are the ones a naive implementation gets wrong — closed tickets in "open age", and
unanswered tickets folded into the first-response mean as if they were instant.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from support_agent.ticket_metrics import compute_ticket_metrics, parse_timestamp

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


def _row(ticket_id, status="open", created_hours_ago=0.0, customer=None, response=None):
    return {
        "ticket_id": ticket_id,
        "status": status,
        "created_at": (NOW - timedelta(hours=created_hours_ago)).isoformat(),
        "first_customer_message_at": customer,
        "first_response_at": response,
    }


def test_parse_timestamp_accepts_z_naive_and_rejects_garbage():
    assert parse_timestamp("2026-12-04T12:00:00Z") == NOW
    assert parse_timestamp("2026-12-04T12:00:00+00:00") == NOW
    # A naive value is read as UTC, never as host-local time.
    assert parse_timestamp("2026-12-04T12:00:00") == NOW
    assert parse_timestamp("not-a-time") is None
    assert parse_timestamp(None) is None


def test_status_distribution_is_zero_filled_for_every_known_status():
    metrics = compute_ticket_metrics([_row("T1", "open")], now=NOW)

    assert metrics["total"] == 1
    assert set(metrics["by_status"]) == {
        "open", "in_progress", "waiting_customer", "waiting_approval", "resolved", "closed"
    }
    assert metrics["by_status"]["resolved"] == 0


def test_open_age_ignores_resolved_and_closed_tickets():
    rows = [
        _row("T-OPEN", "open", created_hours_ago=10),
        _row("T-DONE", "resolved", created_hours_ago=100),
        _row("T-CLOSED", "closed", created_hours_ago=200),
    ]

    open_age = compute_ticket_metrics(rows, now=NOW)["open_age"]

    assert open_age["count"] == 1
    assert open_age["avg_seconds"] == pytest.approx(10 * 3600)
    assert open_age["oldest_ticket_id"] == "T-OPEN"


def test_open_age_reports_the_oldest_ticket_not_the_last_one():
    rows = [
        _row("T-YOUNG", "in_progress", created_hours_ago=2),
        _row("T-OLD", "waiting_approval", created_hours_ago=50),
    ]

    open_age = compute_ticket_metrics(rows, now=NOW)["open_age"]

    assert open_age["count"] == 2
    assert open_age["oldest_ticket_id"] == "T-OLD"
    assert open_age["max_seconds"] == pytest.approx(50 * 3600)


def test_future_created_at_is_clamped_instead_of_going_negative():
    metrics = compute_ticket_metrics([_row("T-SKEW", "open", created_hours_ago=-5)], now=NOW)

    assert metrics["open_age"]["avg_seconds"] == 0.0


def test_unanswered_tickets_are_counted_separately_and_not_in_the_mean():
    rows = [
        _row("T-ANSWERED", "in_progress", created_hours_ago=10,
             customer=(NOW - timedelta(hours=9)).isoformat(),
             response=(NOW - timedelta(hours=8)).isoformat()),
        _row("T-IGNORED", "open", created_hours_ago=20,
             customer=(NOW - timedelta(hours=19)).isoformat()),
    ]

    first_response = compute_ticket_metrics(rows, now=NOW)["first_response"]

    assert first_response["answered"] == 1
    assert first_response["unanswered"] == 1
    assert first_response["avg_seconds"] == pytest.approx(3600)


def test_reply_without_a_customer_message_is_unmeasurable_not_zero():
    rows = [
        _row("T-ORPHAN", "open", created_hours_ago=5,
             response=(NOW - timedelta(hours=4)).isoformat()),
        _row("T-BACKWARDS", "open", created_hours_ago=5,
             customer=(NOW - timedelta(hours=1)).isoformat(),
             response=(NOW - timedelta(hours=3)).isoformat()),
    ]

    first_response = compute_ticket_metrics(rows, now=NOW)["first_response"]

    assert first_response["answered"] == 0
    assert first_response["unanswered"] == 0
    assert first_response["unmeasurable"] == 2
    assert first_response["avg_seconds"] is None


def test_empty_scope_yields_nulls_not_zeros():
    metrics = compute_ticket_metrics([], now=NOW)

    assert metrics["total"] == 0
    assert metrics["open_age"]["avg_seconds"] is None
    assert metrics["first_response"]["avg_seconds"] is None
    assert metrics["generated_at"] == NOW.isoformat()


# --- endpoint layer ---------------------------------------------------------------

fastapi = pytest.importorskip("fastapi")
httpx = pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from support_agent import main  # noqa: E402
from support_agent.config import Settings  # noqa: E402
from support_agent.db import connect, initialize_database  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    database_path = tmp_path / "metrics.db"
    monkeypatch.setattr(main, "settings", Settings(
        database_path=database_path,
        checkpoint_path=tmp_path / "checkpoints.sqlite",
    ))
    monkeypatch.setattr(main, "SEED_PATH", tmp_path / "orders.json")
    main.SEED_PATH.write_text('{"orders": []}', encoding="utf-8")
    with TestClient(main.app) as test_client:
        test_client.database_path = database_path
        yield test_client


def _insert_ticket(path, ticket_id, customer_id, status, created_at, messages=()):
    with connect(path) as connection, connection:
        connection.execute(
            """INSERT INTO support_tickets
               (ticket_id, tenant_id, customer_id, order_source, subject, status,
                priority, created_at, updated_at)
               VALUES (?, 'demo-a', ?, 'internal', '指标用虚构工单', ?, 'normal', ?, ?)""",
            (ticket_id, customer_id, status, created_at, created_at),
        )
        for index, (role, sent_at) in enumerate(messages):
            connection.execute(
                """INSERT INTO ticket_messages
                   (message_id, tenant_id, ticket_id, sender_id, sender_role, content, created_at)
                   VALUES (?, 'demo-a', ?, NULL, ?, '合成消息', ?)""",
                (f"{ticket_id}-m{index}", ticket_id, role, sent_at),
            )


def test_endpoint_is_not_shadowed_by_the_ticket_detail_route(client):
    response = client.get(
        "/tickets/metrics", headers={"Authorization": "Bearer demo-a-local-token"}
    )

    assert response.status_code == 200, response.text
    assert response.json()["total"] == 0


def test_endpoint_counts_only_tickets_the_identity_may_open(client):
    path = client.database_path
    initialize_database(path, main.SEED_PATH)
    _insert_ticket(
        path, "TKT-A1", "customer-demo-a", "open", "2026-12-04T02:00:00+00:00",
        messages=[("customer", "2026-12-04T02:00:00+00:00"),
                  ("agent", "2026-12-04T02:30:00+00:00")],
    )
    _insert_ticket(
        path, "TKT-A2", "customer-demo-a", "resolved", "2026-12-03T02:00:00+00:00",
        messages=[("customer", "2026-12-03T02:00:00+00:00")],
    )
    _insert_ticket(
        path, "TKT-B1", "customer-demo-b", "open", "2026-12-01T02:00:00+00:00",
    )

    payload = client.get(
        "/tickets/metrics", headers={"Authorization": "Bearer demo-a-local-token"}
    ).json()

    assert payload["total"] == 2
    assert payload["by_status"]["open"] == 1
    assert payload["by_status"]["resolved"] == 1
    # Only TKT-A1 is both open and visible; TKT-B1 must not leak into the numbers.
    assert payload["open_age"]["count"] == 1
    assert payload["open_age"]["oldest_ticket_id"] == "TKT-A1"
    assert payload["first_response"]["answered"] == 1
    assert payload["first_response"]["avg_seconds"] == pytest.approx(1800)
    assert payload["first_response"]["unanswered"] == 1


def test_endpoint_requires_a_token(client):
    assert client.get("/tickets/metrics").status_code == 401
