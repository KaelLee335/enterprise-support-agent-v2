"""P2.3 ticket <-> agent run linkage.

The point of this layer is that a ``run_id`` on a message is only a claim. These tests
pin the four verdicts, the two independent booleans, and the two mistakes a naive
implementation makes: counting one turn as two runs, and calling a foreign run "missing".
"""

from __future__ import annotations

import pytest

from support_agent.db import delete_agent_run
from support_agent.ticket_runs import classify_linkage, summarize_ticket_runs

fastapi = pytest.importorskip("fastapi")
httpx = pytest.importorskip("httpx")
from fastapi.testclient import TestClient

from support_agent import main
from support_agent.config import Settings


CUSTOMER = {"Authorization": "Bearer demo-a-local-token"}
SERVICE = {"Authorization": "Bearer demo-a-service-local-token"}
FOREIGN = {"Authorization": "Bearer legacy-demo-local-token"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "settings", Settings(
        database_path=tmp_path / "api.db",
        checkpoint_path=tmp_path / "checkpoints.sqlite",
    ))
    monkeypatch.setattr(main, "SEED_PATH", tmp_path / "orders.json")
    main.SEED_PATH.write_text('{"orders": []}', encoding="utf-8")
    with TestClient(main.app) as test_client:
        yield test_client


def _row(message_id, run_id, *, resolved=None, owner="customer-demo-a", started=None):
    return {
        "message_id": message_id,
        "sender_role": "customer" if message_id.startswith("c") else "agent",
        "run_id": run_id,
        "resolved_run_id": resolved if resolved is not None else run_id,
        "run_user_id": owner,
        "run_trace_id": f"trace-{run_id}" if run_id else None,
        "run_intent": "order_lookup" if run_id else None,
        "run_status": "completed" if run_id else None,
        "run_started_at": started,
        "run_finished_at": None,
    }


# --- verdicts -------------------------------------------------------------------


def test_message_without_run_id_is_unlinked_not_missing():
    assert classify_linkage(_row("c1", None), "customer-demo-a") == "unlinked"


def test_run_id_with_no_matching_row_is_missing_run():
    row = _row("c1", "run-ghost", resolved="")
    assert classify_linkage(row, "customer-demo-a") == "missing_run"


def test_run_owned_by_another_user_is_foreign_not_missing():
    """A service agent can read the ticket while the run belongs to the customer.

    Reporting this as missing would send someone hunting for a deleted run that exists.
    """
    row = _row("c1", "run-1", owner="customer-demo-a")

    assert classify_linkage(row, "service-demo-a") == "foreign_run"


def test_run_owned_by_the_caller_is_linked():
    assert classify_linkage(_row("c1", "run-1"), "customer-demo-a") == "linked"


# --- aggregates -----------------------------------------------------------------


def test_one_turn_is_one_run_even_though_it_writes_two_messages():
    rows = [
        _row("c1", "run-1", started="2026-12-04T10:00:00+00:00"),
        _row("a1", "run-1", started="2026-12-04T10:00:00+00:00"),
    ]

    summary = summarize_ticket_runs(rows, ticket_id="T1", caller_user_id="customer-demo-a")

    assert len(summary["runs"]) == 1
    assert summary["runs"][0]["message_count"] == 2
    assert summary["messages"]["total"] == 2
    assert summary["messages"]["with_run"] == 2
    assert summary["verdict"] == {"checked": True, "resolvable": True, "openable": True}


def test_runs_are_ordered_by_start_time_not_by_message_order():
    rows = [
        _row("c2", "run-late", started="2026-12-04T12:00:00+00:00"),
        _row("c1", "run-early", started="2026-12-04T09:00:00+00:00"),
    ]

    summary = summarize_ticket_runs(rows, ticket_id="T1", caller_user_id="customer-demo-a")

    assert [run["run_id"] for run in summary["runs"]] == ["run-early", "run-late"]


def test_resolvable_and_openable_are_separate_verdicts():
    rows = [
        _row("c1", "run-1", owner="service-demo-a", started="2026-12-04T10:00:00+00:00"),
        _row("c2", "run-other", owner="customer-demo-b", started="2026-12-04T11:00:00+00:00"),
    ]

    summary = summarize_ticket_runs(rows, ticket_id="T1", caller_user_id="service-demo-a")

    assert summary["verdict"] == {"checked": True, "resolvable": True, "openable": False}
    assert summary["foreign_run_ids"] == ["run-other"]
    assert summary["missing_run_ids"] == []
    # A run the caller cannot open contributes no metadata: one rule for both endpoints.
    # The one it *can* open is still described.
    assert [run["run_id"] for run in summary["runs"]] == ["run-1"]


def test_missing_runs_are_listed_once_per_run_not_once_per_message():
    rows = [
        _row("c1", "run-ghost", resolved=""),
        _row("a1", "run-ghost", resolved=""),
        _row("c2", "run-ghost-2", resolved=""),
    ]

    summary = summarize_ticket_runs(rows, ticket_id="T1", caller_user_id="customer-demo-a")

    assert summary["missing_run_ids"] == ["run-ghost", "run-ghost-2"]
    assert summary["verdict"] == {"checked": True, "resolvable": False, "openable": False}
    assert summary["messages"]["by_linkage"]["missing_run"] == 3


def test_empty_ticket_is_not_checked_rather_than_verified():
    """``resolvable`` alone would read as "verified" here; ``checked`` says otherwise."""
    summary = summarize_ticket_runs([], ticket_id="T1", caller_user_id="customer-demo-a")

    assert summary["verdict"] == {"checked": False, "resolvable": True, "openable": True}
    assert summary["messages"] == {
        "total": 0,
        "with_run": 0,
        "by_linkage": {"linked": 0, "foreign_run": 0, "missing_run": 0, "unlinked": 0},
    }


# --- endpoint -------------------------------------------------------------------


def test_endpoint_resolves_the_run_written_by_chat(client):
    ticket_id = client.post("/tickets", json={"subject": "订单查询"}, headers=CUSTOMER).json()[
        "ticket_id"
    ]
    chat = client.post("/chat", json={"question": "查一下订单", "ticket_id": ticket_id}, headers=CUSTOMER)
    assert chat.status_code == 200

    body = client.get(f"/tickets/{ticket_id}/runs", headers=CUSTOMER).json()

    assert body["ticket_id"] == ticket_id
    assert body["messages"]["with_run"] == body["messages"]["total"] == 2
    assert len(body["runs"]) == 1
    assert body["runs"][0]["run_id"] == chat.json()["run_id"]
    assert body["runs"][0]["status"] == "completed"
    assert body["runs"][0]["message_count"] == 2
    assert body["verdict"] == {"checked": True, "resolvable": True, "openable": True}
    assert {link["linkage"] for link in body["links"]} == {"linked"}


def test_service_agent_sees_the_link_but_not_the_run_metadata(client):
    ticket_id = client.post("/tickets", json={"subject": "订单查询"}, headers=CUSTOMER).json()[
        "ticket_id"
    ]
    chat = client.post("/chat", json={"question": "查一下订单", "ticket_id": ticket_id}, headers=CUSTOMER)
    assert chat.status_code == 200

    body = client.get(f"/tickets/{ticket_id}/runs", headers=SERVICE).json()

    assert body["messages"]["by_linkage"]["foreign_run"] == 2
    assert body["foreign_run_ids"] == [chat.json()["run_id"]]
    assert body["runs"] == []
    assert body["verdict"] == {"checked": True, "resolvable": True, "openable": False}
    # The customer can still open their own run through the same endpoint.
    assert client.get(f"/agent-runs/{chat.json()['run_id']}", headers=SERVICE).status_code == 404


def test_a_deleted_run_becomes_missing_run_rather_than_disappearing(client):
    ticket_id = client.post("/tickets", json={"subject": "订单查询"}, headers=CUSTOMER).json()[
        "ticket_id"
    ]
    chat = client.post("/chat", json={"question": "查一下订单", "ticket_id": ticket_id}, headers=CUSTOMER)
    run_id = chat.json()["run_id"]
    assert delete_agent_run(main.settings.database_path, run_id, "demo-a") is True

    body = client.get(f"/tickets/{ticket_id}/runs", headers=CUSTOMER).json()

    assert body["missing_run_ids"] == [run_id]
    assert body["messages"]["with_run"] == 2
    assert body["messages"]["by_linkage"]["missing_run"] == 2
    assert body["verdict"] == {"checked": True, "resolvable": False, "openable": False}
    assert body["runs"] == []


def test_messages_added_without_a_run_are_unlinked_rather_than_errors(client):
    ticket_id = client.post("/tickets", json={"subject": "人工备注"}, headers=CUSTOMER).json()[
        "ticket_id"
    ]
    added = client.post(
        f"/tickets/{ticket_id}/messages", json={"content": "补充说明"}, headers=CUSTOMER
    )
    assert added.status_code == 200

    body = client.get(f"/tickets/{ticket_id}/runs", headers=CUSTOMER).json()

    assert body["messages"] == {
        "total": 1,
        "with_run": 0,
        "by_linkage": {"linked": 0, "foreign_run": 0, "missing_run": 0, "unlinked": 1},
    }
    assert body["links"][0]["linkage"] == "unlinked"
    # Nothing carried a run id, so nothing was checked — not "verified".
    assert body["verdict"] == {"checked": False, "resolvable": True, "openable": True}


def test_ticket_run_linkage_follows_ticket_visibility(client):
    ticket_id = client.post("/tickets", json={"subject": "订单查询"}, headers=CUSTOMER).json()[
        "ticket_id"
    ]

    assert client.get(f"/tickets/{ticket_id}/runs", headers=FOREIGN).status_code == 404


def test_endpoint_is_registered_in_the_openapi_schema(client):
    paths = client.get("/openapi.json").json()["paths"]

    assert f"/tickets/{{ticket_id}}/runs" in paths
    # Still not shadowed by the ticket detail route.
    assert "/tickets/metrics" in paths
