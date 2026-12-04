from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from support_agent.auth import DemoIdentity
from support_agent.config import get_settings
from support_agent.integrations.models import PlatformOrder
from support_agent.persistence.database import create_database_engine
from support_agent.persistence.models import (
    ApprovalTask,
    Base,
    Customer,
    Order,
    ServiceCustomerGrant,
    SupportTicket,
    Store,
    Tenant,
    TenantMembership,
    User,
)
from support_agent.persistence.repositories import OrderRepository


@pytest.fixture
def pg_schema_sqlite(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'domain.db'}")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _connection_record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as session:
        session.add_all(
            [
                Tenant(tenant_id="tenant-a", display_name="Tenant A"),
                Tenant(tenant_id="tenant-b", display_name="Tenant B"),
                User(user_id="customer-user", display_name="Customer"),
                User(user_id="service-user", display_name="Service"),
                User(user_id="other-service", display_name="Other Service"),
                User(user_id="approver-user", display_name="Approver"),
                User(user_id="requester-user", display_name="Requester"),
                User(user_id="customer-user-b", display_name="Customer B"),
            ]
        )
        session.flush()
        session.add_all(
            [
                Customer(tenant_id="tenant-a", customer_id="customer-a", display_name="A"),
                Customer(tenant_id="tenant-b", customer_id="customer-b", display_name="B"),
                Store(tenant_id="tenant-a", store_id="store-a", platform="mock", external_store_id="a", display_name="A"),
                Store(tenant_id="tenant-b", store_id="store-b", platform="mock", external_store_id="b", display_name="B"),
            ]
        )
        session.flush()
        session.add_all(
            [
                TenantMembership(tenant_id="tenant-a", user_id="customer-user", role="customer", customer_id="customer-a"),
                TenantMembership(tenant_id="tenant-a", user_id="service-user", role="service"),
                TenantMembership(tenant_id="tenant-a", user_id="other-service", role="service"),
                TenantMembership(tenant_id="tenant-a", user_id="approver-user", role="approver"),
                TenantMembership(tenant_id="tenant-a", user_id="requester-user", role="service"),
                TenantMembership(tenant_id="tenant-b", user_id="customer-user-b", role="customer", customer_id="customer-b"),
            ]
        )
        session.flush()
        session.add_all(
            [
                ServiceCustomerGrant(tenant_id="tenant-a", service_user_id="service-user", customer_id="customer-a", granted_by="requester-user"),
                Order(tenant_id="tenant-a", store_id="store-a", order_id="1001", customer_id="customer-a", platform="mock", product="Item", status="completed"),
                Order(tenant_id="tenant-b", store_id="store-b", order_id="1001", customer_id="customer-b", platform="mock", product="Item B", status="completed"),
            ]
        )
        session.flush()
        session.add(
            ApprovalTask(
                task_id="task-a", tenant_id="tenant-a", store_id="store-a", order_id="1001",
                customer_id="customer-a", requester_id="requester-user", actor_id="requester-user",
                approver_id="approver-user", idempotency_key="idem-a", status="pending",
            )
        )
    yield sessions
    engine.dispose()


def test_database_engine_requires_postgres_and_normalizes_psycopg_url():
    settings = replace(get_settings(), database_url="postgresql://user:pass@localhost/db")
    engine = create_database_engine(settings)
    try:
        assert engine.url.drivername == "postgresql+psycopg"
        assert engine.pool._pre_ping is True
    finally:
        engine.dispose()

    with pytest.raises(ValueError, match="PostgreSQL"):
        create_database_engine(replace(settings, database_url="sqlite:///legacy.db"))


def test_membership_customer_binding_is_enforced_by_database(pg_schema_sqlite):
    with pg_schema_sqlite() as session:
        with pytest.raises(IntegrityError):
            session.execute(
                update(TenantMembership)
                .where(
                    TenantMembership.tenant_id == "tenant-a",
                    TenantMembership.user_id == "service-user",
                )
                .values(role="customer", customer_id=None)
            )
        session.rollback()


def test_order_repository_enforces_tenant_owner_and_service_grant_in_sql(pg_schema_sqlite):
    repository = OrderRepository(pg_schema_sqlite)

    assert repository.get_for_identity(
        "1001", DemoIdentity("customer-user", "tenant-a", "customer", "customer-a")
    ).product == "Item"
    assert repository.get_for_identity(
        "1001", DemoIdentity("customer-user", "tenant-a", "customer", "customer-b")
    ) is None
    assert repository.get_for_identity(
        "1001", DemoIdentity("customer-user-b", "tenant-a", "customer", "customer-b")
    ) is None
    assert repository.get_for_identity(
        "1001", DemoIdentity("service-user", "tenant-a", "service")
    ).product == "Item"
    assert repository.get_for_identity(
        "1001", DemoIdentity("other-service", "tenant-a", "service")
    ) is None
    assert repository.get_for_identity(
        "1001", DemoIdentity("some-admin", "tenant-a", "admin")
    ) is None
    assert repository.get_for_identity(
        "1001", DemoIdentity("approver-user", "tenant-a", "approver")
    ).product == "Item"
    assert repository.get_for_identity(
        "1001", DemoIdentity("someone-else", "tenant-a", "approver")
    ) is None


def test_postgres_approval_comment_and_resume_lifecycle_are_auditable(pg_schema_sqlite, monkeypatch):
    from support_agent import postgres_db

    monkeypatch.setattr(postgres_db, "get_session_factory", lambda: pg_schema_sqlite)
    with pg_schema_sqlite.begin() as session:
        session.execute(
            update(ApprovalTask).where(ApprovalTask.task_id == "task-a").values(thread_id="thread-a")
        )
    approver = DemoIdentity("approver-user", "tenant-a", "approver")

    decided = postgres_db.decide_approval_task(
        "task-a", approver, approved=True, comment="核对依据后同意演示继续。"
    )
    assert decided["resume_status"] == "recorded"
    attempt = postgres_db.begin_approval_resume("task-a", approver)
    assert attempt["resume_status"] == "running"
    assert postgres_db.finish_approval_resume(
        "task-a", attempt["resume_attempt_id"], approver, succeeded=True
    )

    events = postgres_db.list_approval_task_events("thread-a", approver)
    assert [event["type"] for event in events] == ["approved", "resume_started", "resume_completed"]
    assert events[0]["details"]["comment"] == "核对依据后同意演示继续。"
    assert postgres_db.begin_approval_resume("task-a", approver) is None


def test_legacy_order_api_adapter_can_read_postgres_without_changing_response_shape(
    pg_schema_sqlite, monkeypatch
):
    from support_agent import config, db
    from support_agent import postgres_db

    postgres_settings = replace(
        get_settings(),
        database_url="postgresql+psycopg://local:local@localhost/demo",
        v25_order_storage_backend="postgres",
    )
    monkeypatch.setattr(config, "get_settings", lambda: postgres_settings)
    monkeypatch.setattr(postgres_db, "get_session_factory", lambda: pg_schema_sqlite)

    identity = DemoIdentity("customer-user", "tenant-a", "customer", "customer-a")
    order = db.fetch_order(Path("unused.sqlite"), "1001", identity)
    assert order is not None
    assert order["order_id"] == "1001"
    assert order["tenant_id"] == "tenant-a"
    assert order["is_demo"] is True
    assert "refund_started_date" in order
    assert db.fetch_order(
        Path("unused.sqlite"),
        "1001",
        DemoIdentity("customer-user", "tenant-a", "customer", "customer-b"),
    ) is None

    listed = db.list_orders_for_identity(Path("unused.sqlite"), identity)
    assert [row["order_id"] for row in listed] == ["1001"]


def test_mockshop_authorization_dispatches_to_postgres_backend(monkeypatch):
    from support_agent import config, postgres_db
    from support_agent.integrations import permissions

    settings = replace(
        get_settings(),
        database_url="postgresql+psycopg://local:local@localhost/demo",
        v25_order_storage_backend="postgres",
    )
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    expected_identity = DemoIdentity("user-demo-a", "demo-a", "customer", "customer-demo-a")
    order = PlatformOrder(
        order_id="shop-order", platform="mock-shop", store_id="shop-demo-a",
        tenant_id="demo-a", customer_id="customer-demo-a", product_name="Item",
        quantity=1, status="delivered", returnable=True, amount_cents=1000,
    )
    calls = []
    monkeypatch.setattr(
        postgres_db, "can_access_platform_order",
        lambda identity, requested_order: calls.append((identity, requested_order)) or True,
    )
    monkeypatch.setattr(
        permissions, "connect",
        lambda *_args, **_kwargs: pytest.fail("PostgreSQL mode must not consult SQLite"),
    )

    assert permissions.can_access_order(expected_identity, order, Path("unused.sqlite"))
    assert calls == [(expected_identity, order)]


def test_postgres_ticket_repository_enforces_customer_service_and_approver_scope(
    pg_schema_sqlite, monkeypatch
):
    from support_agent import postgres_db

    monkeypatch.setattr(postgres_db, "get_session_factory", lambda: pg_schema_sqlite)
    customer = DemoIdentity("customer-user", "tenant-a", "customer", "customer-a")
    service = DemoIdentity("service-user", "tenant-a", "service")
    ungranted_service = DemoIdentity("other-service", "tenant-a", "service")
    approver = DemoIdentity("approver-user", "tenant-a", "approver")
    ticket = postgres_db.create_support_ticket(customer, subject="订单咨询")
    ticket_id = ticket["ticket_id"]

    assert postgres_db.fetch_support_ticket(ticket_id, customer)["customer_id"] == "customer-a"
    assert postgres_db.fetch_support_ticket(ticket_id, service) is not None
    assert postgres_db.fetch_support_ticket(ticket_id, ungranted_service) is None
    assert postgres_db.bind_support_ticket_thread(ticket_id, customer, "ticket-thread")
    assert postgres_db.append_support_ticket_message(
        ticket_id, customer, content="请帮我查询", run_id="run-1"
    )
    assert postgres_db.append_agent_ticket_message(
        ticket_id, "tenant-a", content="我来查询", thread_id="ticket-thread", run_id="run-1"
    )
    assert postgres_db.update_support_ticket_status(ticket_id, service, "in_progress")
    assert [message["sender_role"] for message in postgres_db.fetch_support_ticket(ticket_id, customer)["messages"]] == [
        "customer", "agent",
    ]

    with pg_schema_sqlite.begin() as session:
        task = session.get(ApprovalTask, "task-a")
        task.thread_id = "approver-thread"
        session.add(SupportTicket(
            ticket_id="assigned-ticket", tenant_id="tenant-a", customer_id="customer-a",
            order_source="internal", subject="审批上下文", status="open", priority="normal",
            thread_id="approver-thread",
        ))
    assert postgres_db.fetch_support_ticket("assigned-ticket", approver) is not None
    assert postgres_db.fetch_support_ticket(
        "assigned-ticket", DemoIdentity("other-approver", "tenant-a", "approver")
    ) is None


def test_alembic_initial_migration_up_and_down_is_reversible(tmp_path: Path):
    database_file = tmp_path / "migration.db"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    env["ALEMBIC_DATABASE_URL"] = f"sqlite:///{database_file.as_posix()}"
    root = Path(__file__).resolve().parents[1]

    for command in (("upgrade", "head"), ("downgrade", "base")):
        result = subprocess.run(
            [sys.executable, "-m", "alembic", *command],
            cwd=root,
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        if command[0] == "upgrade":
            import sqlite3

            with sqlite3.connect(database_file) as connection:
                names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            assert {"tenants", "orders", "support_tickets", "approval_tasks", "action_records"} <= names
        else:
            import sqlite3

            with sqlite3.connect(database_file) as connection:
                names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            assert "tenants" not in names
