"""Read-only check for PostgreSQL persistence using the fictional V2.5 seed."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from sqlalchemy.orm import sessionmaker

from support_agent.auth import DemoIdentity
from support_agent.config import get_settings
from support_agent import db
from support_agent.db import WebhookEventConflict, fetch_order, list_orders_for_identity
from support_agent.integrations.models import PlatformOrder
from support_agent.integrations.permissions import can_access_order
from support_agent.persistence.database import check_database_connection, create_database_engine
from support_agent.persistence.models import (
    AftersaleRequest,
    ApprovalTask,
    ApprovalTaskEvent,
    PlatformOrderState,
    WebhookEvent,
)
from support_agent.persistence.repositories import OrderRepository


def verify() -> None:
    settings = get_settings()
    if not settings.database_url:
        raise SystemExit("DATABASE_URL must point at the isolated V2.5 development database")
    engine = create_database_engine(settings)
    try:
        print("PostgreSQL connection:", check_database_connection(engine).splitlines()[0])
        sessions = sessionmaker(engine, expire_on_commit=False)
        repository = OrderRepository(sessions)
        owned = repository.get_for_identity(
            "1001", DemoIdentity("user-demo-a", "demo-a", "customer", "customer-demo-a")
        )
        assert owned is not None and owned.product == "Fictional customized mug"
        api_order = fetch_order(
            Path("unused.sqlite"),
            "1001",
            DemoIdentity("user-demo-a", "demo-a", "customer", "customer-demo-a"),
        )
        assert api_order is not None and api_order["is_demo"] is True
        api_orders = list_orders_for_identity(
            Path("unused.sqlite"),
            DemoIdentity("user-demo-a", "demo-a", "customer", "customer-demo-a"),
        )
        visible_ids = {order["order_id"] for order in api_orders}
        assert {"1001", "2001", "2002", "2003"} <= visible_ids
        assert not {"2004", "2005", "2006"} & visible_ids
        spoofed_owner = repository.get_for_identity(
            "1001", DemoIdentity("user-demo-a", "demo-a", "customer", "customer-demo-b")
        )
        assert spoofed_owner is None
        cross_tenant = repository.get_for_identity(
            "1001", DemoIdentity("user-demo-b", "demo-b", "customer", "customer-demo-b")
        )
        assert cross_tenant is None
        allowed_service = repository.get_for_identity(
            "1001", DemoIdentity("user-demo-a-service", "demo-a", "service")
        )
        assert allowed_service is not None
        denied_service = repository.get_for_identity(
            "1001", DemoIdentity("user-demo-a-service-other", "demo-a", "service")
        )
        assert denied_service is None
        print("PostgreSQL-backed order API adapter: owner, tenant, and service-grant checks passed")

        def mock_order(order_id: str, tenant_id: str, store_id: str, customer_id: str) -> PlatformOrder:
            return PlatformOrder(
                order_id=order_id, platform="mock-shop", store_id=store_id,
                tenant_id=tenant_id, customer_id=customer_id, product_name="Fictional item",
                quantity=1, status="delivered", returnable=True, amount_cents=1000,
            )

        owner = DemoIdentity("user-demo-a", "demo-a", "customer", "customer-demo-a")
        service = DemoIdentity("user-demo-a-service", "demo-a", "service")
        ungranted_service = DemoIdentity("user-demo-a-service-other", "demo-a", "service")
        assert can_access_order(owner, mock_order("2001", "demo-a", "shop-demo-a", "customer-demo-a"), Path("unused.sqlite"))
        assert not can_access_order(owner, mock_order("2004", "demo-a", "shop-demo-a", "customer-demo-b"), Path("unused.sqlite"))
        assert can_access_order(service, mock_order("2004", "demo-a", "shop-demo-a", "customer-demo-b"), Path("unused.sqlite"))
        assert not can_access_order(ungranted_service, mock_order("2001", "demo-a", "shop-demo-a", "customer-demo-a"), Path("unused.sqlite"))
        assert not can_access_order(
            DemoIdentity("user-demo-b", "demo-b", "customer", "customer-demo-c"),
            mock_order("2001", "demo-a", "shop-demo-a", "customer-demo-a"), Path("unused.sqlite"),
        )
        print("PostgreSQL-backed MockShop scope: owner, grant, ungranted service, and cross-tenant checks passed")

        with sessions.begin() as session:
            session.query(AftersaleRequest).filter_by(
                tenant_id="demo-a", idempotency_key="verify-v25-aftersale-2003-idem"
            ).delete()
        request, created = db.reserve_aftersale_request(
            Path("unused.sqlite"), request_id="verify-v25-aftersale-2003",
            tenant_id="demo-a", user_id="user-demo-a", actor_id="user-demo-a",
            customer_id="customer-demo-a", order_id="2003", platform="mock-shop",
            reason="deterministic PostgreSQL persistence smoke",
            idempotency_key="verify-v25-aftersale-2003-idem",
        )
        retry, retried_created = db.reserve_aftersale_request(
            Path("unused.sqlite"), request_id="verify-v25-aftersale-retry",
            tenant_id="demo-a", user_id="user-demo-a", actor_id="user-demo-a",
            customer_id="customer-demo-a", order_id="2003", platform="mock-shop",
            reason="deterministic PostgreSQL persistence smoke",
            idempotency_key="verify-v25-aftersale-2003-idem",
        )
        assert created and not retried_created and request["request_id"] == retry["request_id"]
        try:
            db.reserve_aftersale_request(
                Path("unused.sqlite"), request_id="verify-v25-aftersale-conflict",
                tenant_id="demo-a", user_id="user-demo-a", actor_id="user-demo-a",
                customer_id="customer-demo-a", order_id="2003", platform="mock-shop",
                reason="different payload must not replace the original",
                idempotency_key="verify-v25-aftersale-2003-idem",
            )
        except db.AftersaleIdempotencyConflict:
            pass
        else:
            raise AssertionError("After-sale idempotency key accepted a different request")
        assert db.update_aftersale_request(
            Path("unused.sqlite"), request["request_id"], owner, status="pending_demo"
        )
        assert db.fetch_aftersale_request(Path("unused.sqlite"), request["request_id"], owner)["status"] == "pending_demo"

        with sessions.begin() as session:
            session.query(PlatformOrderState).filter_by(
                platform="mock-shop", tenant_id="demo-a", store_id="store-demo-a", order_id="2003"
            ).delete()
            session.query(WebhookEvent).filter_by(
                platform="mock-shop", tenant_id="demo-a", store_id="store-demo-a",
                event_id="verify-v25-event-2003",
            ).delete()
        event = db.process_mockshop_webhook(
            Path("unused.sqlite"), event_id="verify-v25-event-2003", event_type="order.shipped",
            tenant_id="demo-a", store_id="shop-demo-a", order_id="2003",
            customer_id="customer-demo-a", platform_status="WAIT_BUYER_RECEIVE",
            occurred_at="2026-11-29T00:00:00+00:00", payload_sha256="a" * 64,
        )
        duplicate = db.process_mockshop_webhook(
            Path("unused.sqlite"), event_id="verify-v25-event-2003", event_type="order.shipped",
            tenant_id="demo-a", store_id="shop-demo-a", order_id="2003",
            customer_id="customer-demo-a", platform_status="WAIT_BUYER_RECEIVE",
            occurred_at="2026-11-29T00:00:00+00:00", payload_sha256="a" * 64,
        )
        assert event[1] is True and duplicate[1] is False
        assert db.fetch_platform_order_state(
            Path("unused.sqlite"), "2003", "demo-a", "shop-demo-a"
        )["store_id"] == "shop-demo-a"
        assert db.fetch_webhook_event(
            Path("unused.sqlite"), "verify-v25-event-2003", "demo-a", "shop-demo-a"
        )["store_id"] == "shop-demo-a"
        try:
            db.process_mockshop_webhook(
                Path("unused.sqlite"), event_id="verify-v25-event-2003", event_type="order.shipped",
                tenant_id="demo-a", store_id="shop-demo-a", order_id="2003",
                customer_id="customer-demo-a", platform_status="WAIT_BUYER_RECEIVE",
                occurred_at="2026-11-29T00:00:00+00:00", payload_sha256="b" * 64,
            )
        except WebhookEventConflict:
            pass
        else:
            raise AssertionError("Webhook event id reuse with a different payload was accepted")
        print("PostgreSQL after-sale idempotency and MockShop webhook persistence checks passed")

        task_suffix = uuid4().hex
        task_id = f"verify-v25-task-{task_suffix}"
        thread_id = f"verify-v25-thread-{task_suffix}"
        try:
            task = db.create_approval_task(
                Path("unused.sqlite"), task_id=task_id, tenant_id="demo-a", order_id="1001",
                customer_id="customer-demo-a", requester_id="user-demo-a", actor_id="user-demo-a",
                approver_id="user-demo-a-approver", thread_id=thread_id,
            )
            approver = DemoIdentity("user-demo-a-approver", "demo-a", "approver")
            other_approver = DemoIdentity("user-demo-a-approver-alt", "demo-a", "approver")
            assert db.fetch_approval_task_for_identity(Path("unused.sqlite"), thread_id, owner) is not None
            assert db.fetch_approval_task_for_identity(Path("unused.sqlite"), thread_id, other_approver) is None
            assert db.list_assigned_approval_tasks(Path("unused.sqlite"), approver)
            assert db.decide_approval_task(Path("unused.sqlite"), task_id, other_approver, approved=True) is None
            decision = db.decide_approval_task(Path("unused.sqlite"), task_id, approver, approved=True)
            assert decision is not None and decision["status"] == "approved"
            assert db.decide_approval_task(Path("unused.sqlite"), task_id, approver, approved=True) is None
        finally:
            with sessions.begin() as session:
                session.query(ApprovalTaskEvent).filter_by(task_id=task_id, tenant_id="demo-a").delete()
                session.query(ApprovalTask).filter_by(task_id=task_id, tenant_id="demo-a").delete()
        print("PostgreSQL assigned approval, unauthorized actor, and duplicate decision checks passed")

        run_id = f"verify-v25-run-{uuid4().hex}"
        try:
            db.create_agent_run(Path("unused.sqlite"), run_id, f"trace-{run_id}", owner.user_id, owner.tenant_id)
            assert db.update_agent_run(Path("unused.sqlite"), run_id, owner, status="completed", intent="order_lookup")
            assert db.fetch_agent_run(Path("unused.sqlite"), run_id, owner)["status"] == "completed"
            assert db.fetch_agent_run(
                Path("unused.sqlite"), run_id,
                DemoIdentity("user-demo-b", "demo-b", "customer", "customer-demo-c"),
            ) is None
        finally:
            db.delete_agent_run(Path("unused.sqlite"), run_id, owner.tenant_id)
        print("PostgreSQL Agent Run lifecycle and tenant-owner checks passed")

        with sessions() as session:
            pending = session.get(ApprovalTask, "task-demo-a-1001")
            assert pending is not None and pending.status == "pending"
            print("Synthetic approval fixture: present")
        with sessions.begin() as session:
            session.query(PlatformOrderState).filter_by(
                platform="mock-shop", tenant_id="demo-a", store_id="store-demo-a",
                order_id="2003", source_event_id="verify-v25-event-2003",
            ).delete()
            session.query(WebhookEvent).filter_by(
                platform="mock-shop", tenant_id="demo-a", store_id="store-demo-a",
                event_id="verify-v25-event-2003",
            ).delete()
            session.query(AftersaleRequest).filter_by(
                tenant_id="demo-a", idempotency_key="verify-v25-aftersale-2003-idem",
            ).delete()
    finally:
        engine.dispose()


if __name__ == "__main__":
    verify()
