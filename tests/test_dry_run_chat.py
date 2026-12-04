"""A plan-only (`dry_run`) turn must describe the write request without creating one.

Rationale: an evaluation harness needs to send refund wording at a real service. Without a
plan-only path the only options were "refuse to send it" (12 of 18 benchmark cases skipped)
or "send it and leave approval rows and paused threads behind". These tests pin the third
option: the same assessment, no approval task, no interrupt, and a status that says so.
"""

from __future__ import annotations

import sqlite3

import pytest

fastapi = pytest.importorskip("fastapi")
httpx = pytest.importorskip("httpx")
from fastapi.testclient import TestClient

from support_agent import main
from support_agent.config import Settings

CUSTOMER = {"Authorization": "Bearer demo-a-local-token"}
REFUND_QUESTION = "帮我提交订单1001的退款申请"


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


def _approval_rows(client) -> int:
    with sqlite3.connect(main.settings.database_path) as connection:
        return connection.execute("SELECT COUNT(*) FROM approval_tasks").fetchone()[0]


def test_dry_run_reports_the_planned_action_without_creating_an_approval(client):
    before = _approval_rows(client)

    response = client.post(
        "/chat", json={"question": REFUND_QUESTION, "dry_run": True}, headers=CUSTOMER
    )

    assert response.status_code == 200
    body = response.json()
    assert body["approval_status"] == "dry_run_planned"
    assert body["pending_action"]["action"] == "refund_review"
    assert body["pending_action"]["order_id"] == "1001"
    assert body["pending_action"]["demo_only"] is True
    assert body["action_id"] is None
    assert "演练模式" in body["answer"]
    assert _approval_rows(client) == before


def test_without_dry_run_the_same_question_still_pends_for_approval(client):
    """The default path must be unchanged: a real request waits for a human."""
    response = client.post("/chat", json={"question": REFUND_QUESTION}, headers=CUSTOMER)

    assert response.status_code == 200
    body = response.json()
    assert body["approval_status"] == "pending"
    assert _approval_rows(client) == 1


def test_dry_run_thread_can_continue_normally(client):
    """A plan-only turn must not leave the conversation stuck waiting for approval."""
    first = client.post(
        "/chat", json={"question": REFUND_QUESTION, "dry_run": True}, headers=CUSTOMER
    ).json()

    second = client.post(
        "/chat",
        json={"question": "查询订单1001的物流进度", "thread_id": first["thread_id"]},
        headers=CUSTOMER,
    )

    assert second.status_code == 200
    assert second.json()["approval_status"] is None
    assert _approval_rows(client) == 0
