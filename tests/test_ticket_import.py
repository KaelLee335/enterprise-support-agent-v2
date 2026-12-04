"""The ticket importer must be safe to re-run and must never rewrite a stored ticket.

These tests cover the four properties the Phase 2 scope promises: a dry run writes
nothing, a second run is a no-op, out-of-scope rows are refused per record instead of
aborting the batch, and a corpus edit that would change an existing ticket is reported as
a conflict rather than silently applied.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from support_agent.db import connect, initialize_database
from support_agent.ticket_import import (
    CorpusError,
    import_tickets,
    load_corpus,
)

CORPUS = Path(__file__).resolve().parent.parent / "data" / "tickets" / "demo_tickets.jsonl"


@pytest.fixture()
def database(tmp_path):
    seed = tmp_path / "orders.json"
    seed.write_text(json.dumps({"orders": []}), encoding="utf-8")
    path = tmp_path / "tickets.db"
    initialize_database(path, seed)
    return path


def _ticket(**overrides):
    record = {
        "ticket_id": "TKT-TEST-0001",
        "tenant_id": "demo-a",
        "customer_id": "customer-demo-a",
        "order_id": None,
        "subject": "测试用虚构工单",
        "status": "open",
        "priority": "normal",
        "created_at": "2026-12-01T00:00:00+00:00",
        "messages": [
            {
                "sender_role": "customer",
                "sender_id": "user-demo-a",
                "content": "第一轮客户消息",
                "created_at": "2026-12-01T00:00:00+00:00",
            }
        ],
    }
    record.update(overrides)
    return record


def _counts(path):
    with connect(path) as connection:
        return (
            connection.execute("SELECT COUNT(*) FROM support_tickets").fetchone()[0],
            connection.execute("SELECT COUNT(*) FROM ticket_messages").fetchone()[0],
        )


def test_dry_run_writes_nothing_but_reports_what_it_would_write(database):
    report = import_tickets(database, [_ticket()], apply=False)

    assert report.dry_run is True
    assert report.inserted == 0
    assert report.would_insert == 1
    assert report.ok is True
    assert _counts(database) == (0, 0)


def test_apply_inserts_ticket_and_messages(database):
    report = import_tickets(database, [_ticket()], apply=True)

    assert report.inserted == 1
    assert report.skipped_present == 0
    assert _counts(database) == (1, 1)
    with connect(database) as connection:
        row = connection.execute(
            "SELECT * FROM support_tickets WHERE ticket_id='TKT-TEST-0001'"
        ).fetchone()
    assert row["tenant_id"] == "demo-a"
    assert row["customer_id"] == "customer-demo-a"
    assert row["status"] == "open"


def test_second_apply_is_a_no_op(database):
    import_tickets(database, [_ticket()], apply=True)
    report = import_tickets(database, [_ticket()], apply=True)

    assert report.inserted == 0
    assert report.skipped_present == 1
    assert report.conflicts == []
    assert report.ok is True
    assert _counts(database) == (1, 1)


def test_changed_content_is_a_conflict_and_the_stored_row_survives(database):
    import_tickets(database, [_ticket()], apply=True)

    report = import_tickets(
        database, [_ticket(subject="改过的标题", status="closed")], apply=True
    )

    assert report.conflicts == ["TKT-TEST-0001"]
    assert report.inserted == 0
    assert report.ok is False
    with connect(database) as connection:
        row = connection.execute(
            "SELECT subject, status FROM support_tickets WHERE ticket_id='TKT-TEST-0001'"
        ).fetchone()
    # The corpus edit did not overwrite history.
    assert (row["subject"], row["status"]) == ("测试用虚构工单", "open")


def test_customer_from_another_tenant_is_rejected(database):
    report = import_tickets(
        database, [_ticket(tenant_id="demo-a", customer_id="customer-demo-c")], apply=True
    )

    assert report.inserted == 0
    assert report.ok is False
    assert "unknown customer customer-demo-c in tenant demo-a" == report.rejected[0]["reason"]
    assert _counts(database) == (0, 0)


def test_unknown_order_is_rejected(database):
    report = import_tickets(database, [_ticket(order_id="9999")], apply=True)

    assert report.ok is False
    assert report.rejected[0]["reason"] == "unknown order 9999 in tenant demo-a"


def test_invalid_status_and_priority_are_rejected(database):
    report = import_tickets(
        database,
        [_ticket(ticket_id="TKT-A", status="pending"), _ticket(ticket_id="TKT-B", priority="ASAP")],
        apply=True,
    )

    reasons = [item["reason"] for item in report.rejected]
    assert reasons == ["invalid status: pending", "invalid priority: ASAP"]


def test_duplicate_ticket_id_inside_one_corpus_is_rejected(database):
    report = import_tickets(database, [_ticket(), _ticket(subject="另一条")], apply=True)

    assert report.inserted == 1
    assert report.ok is False
    assert "duplicate ticket_id in corpus" in report.rejected[0]["reason"]


def test_a_rejected_row_does_not_block_the_valid_ones(database):
    report = import_tickets(
        database,
        [_ticket(ticket_id="TKT-BAD", status="pending"), _ticket(ticket_id="TKT-GOOD")],
        apply=True,
    )

    assert report.inserted == 1
    assert [item["ticket_id"] for item in report.rejected] == ["TKT-BAD"]
    assert _counts(database) == (1, 1)


def test_shipped_corpus_is_valid_against_a_fresh_demo_database(database):
    """Guards the corpus itself: it must not drift away from the seeded demo data."""
    records = load_corpus(CORPUS)

    first = import_tickets(database, records, apply=True)
    assert first.ok is True, first.rejected
    assert first.inserted == len(records)

    second = import_tickets(database, records, apply=True)
    assert second.inserted == 0
    assert second.skipped_present == len(records)
    assert second.ok is True


def test_missing_required_field_is_reported_by_name(database):
    record = _ticket()
    del record["subject"]

    report = import_tickets(database, [record], apply=True)

    assert report.rejected[0]["reason"] == "missing field(s): subject"


def test_bad_json_line_names_the_file_and_line(tmp_path):
    corpus = tmp_path / "bad.jsonl"
    corpus.write_text('{"ticket_id": "A"}\n{not json}\n', encoding="utf-8")

    with pytest.raises(CorpusError) as error:
        load_corpus(corpus)

    assert "bad.jsonl:2" in str(error.value)
