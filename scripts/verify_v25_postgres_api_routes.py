"""Exercise FastAPI route contracts while business persistence uses PostgreSQL."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
from pathlib import Path

from sqlalchemy import delete, select
from dotenv import load_dotenv


def verify() -> None:
    load_dotenv()
    if not os.getenv("DATABASE_URL"):
        raise SystemExit("DATABASE_URL is required for PostgreSQL API route checks")
    os.environ["V25_ORDER_STORAGE_BACKEND"] = "postgres"
    temp_dir = tempfile.TemporaryDirectory(prefix="esa-v25-routes-")
    root = Path(temp_dir.name)
    os.environ["DATABASE_PATH"] = str(root / "auth-only.sqlite")
    os.environ["CHECKPOINT_DB_PATH"] = str(root / "checkpoint-only.sqlite")

    from fastapi.testclient import TestClient

    from support_agent.auth import DemoIdentity
    from support_agent.config import get_settings
    from support_agent.integrations.models import (
        AftersaleApplication,
        AftersaleEligibility,
        PlatformOrder,
    )
    from support_agent.integrations.mock_shop import MockShopOrderScope
    from support_agent.main import app
    from support_agent.persistence.database import get_session_factory
    from support_agent.persistence.models import (
        AgentRun,
        ApprovalTask,
        ApprovalTaskEvent,
        TenantMembership,
        User,
        AftersaleRequest,
        PlatformOrderState,
        WebhookEvent,
    )

    class DemoAdapter:
        platform_name = "mock-shop"

        def get_order_scope(self, order_id: str):
            return MockShopOrderScope(
                order_id=order_id, shop_id="shop-demo-a", customer_id="customer-demo-a"
            )

        def get_order(self, order_id: str):
            return PlatformOrder(
                order_id=order_id, platform="mock-shop", store_id="shop-demo-a",
                tenant_id="demo-a", customer_id="customer-demo-a",
                product_name="Fictional headphones", quantity=1, status="delivered",
                returnable=True, amount_cents=19900,
            )

        def check_aftersale_eligibility(self, order_id: str, reason: str):
            return AftersaleEligibility(
                order_id=order_id, eligible=True, reason_code="DEMO_ELIGIBLE",
                explanation="Synthetic integration fixture is eligible.",
            )

        def create_aftersale(self, order_id: str, reason: str, idempotency_key: str):
            return AftersaleApplication(
                aftersale_id="api-route-demo-aftersale", order_id=order_id,
                status="pending_demo", message="Synthetic pending application.",
            )

        def close(self):
            pass

    app_module = __import__("support_agent.main", fromlist=["_new_mock_shop_adapter"])
    original_adapter_factory = app_module._new_mock_shop_adapter
    app_module._new_mock_shop_adapter = DemoAdapter

    sessions = get_session_factory()
    aftersale_key = "api-route-v25-aftersale-2003"
    webhook_event_id = "api-route-v25-webhook-2003"
    temporary_approver_id = "user-demo-a-approver-alt"
    temporary_approver_created = False
    with sessions.begin() as session:
        session.execute(delete(AftersaleRequest).where(
            AftersaleRequest.tenant_id == "demo-a",
            AftersaleRequest.idempotency_key == aftersale_key,
        ))
        session.execute(delete(PlatformOrderState).where(
            PlatformOrderState.platform == "mock-shop",
            PlatformOrderState.tenant_id == "demo-a",
            PlatformOrderState.store_id == "store-demo-a",
            PlatformOrderState.order_id == "2003",
            PlatformOrderState.source_event_id == webhook_event_id,
        ))
        session.execute(delete(WebhookEvent).where(
            WebhookEvent.platform == "mock-shop",
            WebhookEvent.tenant_id == "demo-a",
            WebhookEvent.store_id == "store-demo-a",
            WebhookEvent.event_id == webhook_event_id,
        ))
        existing_membership = session.get(TenantMembership, ("demo-a", temporary_approver_id))
        if existing_membership is None:
            session.merge(User(
                user_id=temporary_approver_id,
                display_name="Temporary route verifier approver",
                is_active=True,
            ))
            session.flush()
            session.add(TenantMembership(
                tenant_id="demo-a", user_id=temporary_approver_id,
                role="approver", customer_id=None, is_active=True,
            ))
            temporary_approver_created = True

    customer_headers = {"Authorization": "Bearer demo-a-local-token"}
    approver_headers = {"Authorization": "Bearer demo-a-approver-local-token"}
    stranger_headers = {"Authorization": "Bearer demo-b-local-token"}
    created_request_id: str | None = None
    approval_thread_id: str | None = None
    approval_run_id: str | None = None
    try:
        with TestClient(app) as client:
            dashboard = client.get("/dashboard", headers=customer_headers)
            assert dashboard.status_code == 200 and dashboard.json()["scope"] == "current_user_and_tenant"
            orders = client.get("/orders", headers=customer_headers)
            assert orders.status_code == 200 and "2003" in {row["order_id"] for row in orders.json()}
            runs = client.get("/agent-runs", headers=customer_headers)
            assert runs.status_code == 200 and isinstance(runs.json(), list)
            tasks = client.get("/approvals", headers=approver_headers)
            assert tasks.status_code == 200 and "task-demo-a-1001" in {row["task_id"] for row in tasks.json()}
            history = client.get("/approvals/history", headers=approver_headers)
            assert history.status_code == 200 and isinstance(history.json(), list)

            approval_request = client.post(
                "/chat",
                json={"question": "帮我申请订单 1001 退款"},
                headers=customer_headers,
            )
            assert approval_request.status_code == 200, approval_request.text
            approval_payload = approval_request.json()
            assert approval_payload["approval_status"] == "pending"
            approval_thread_id = approval_payload["thread_id"]
            approval_run_id = approval_payload["run_id"]
            task_snapshot = client.get(
                f"/approvals/{approval_thread_id}", headers=approver_headers
            )
            assert task_snapshot.status_code == 200
            wrong_approver = client.post(
                f"/approvals/{approval_thread_id}/decision",
                json={"approved": True},
                headers={"Authorization": "Bearer demo-a-approver-alt-local-token"},
            )
            assert wrong_approver.status_code == 404
            resumed = client.post(
                f"/approvals/{approval_thread_id}/decision",
                json={"approved": True},
                headers=approver_headers,
            )
            assert resumed.status_code == 200, resumed.text
            assert resumed.json()["approval_status"] == "approved_demo"
            assert "未执行真实退款" in resumed.json()["answer"]
            duplicate_decision = client.post(
                f"/approvals/{approval_thread_id}/decision",
                json={"approved": True},
                headers=approver_headers,
            )
            # Replaying the same decision is idempotent by design (a lost HTTP response
            # must be retryable), so the duplicate returns the recorded outcome rather
            # than a conflict. The conflicting case is what must be rejected.
            assert duplicate_decision.status_code == 200, duplicate_decision.text
            duplicate_payload = duplicate_decision.json()
            assert duplicate_payload["resume_status"] == "completed"
            assert duplicate_payload["approval_status"] == "approved_demo"
            assert duplicate_payload["answer"] == resumed.json()["answer"]
            conflicting_decision = client.post(
                f"/approvals/{approval_thread_id}/decision",
                json={"approved": False},
                headers=approver_headers,
            )
            assert conflicting_decision.status_code == 409

            visible = client.get("/ecommerce/orders/2003", headers=customer_headers)
            hidden = client.get("/ecommerce/orders/2003", headers=stranger_headers)
            assert visible.status_code == 200 and hidden.status_code == 404

            payload = {
                "reason": "synthetic PG route smoke",
                "idempotency_key": aftersale_key,
                "confirmed": True,
            }
            applied = client.post(
                "/ecommerce/orders/2003/aftersales", json=payload, headers=customer_headers
            )
            assert applied.status_code == 200 and applied.json()["status"] == "pending_demo"
            created_request_id = applied.json()["request_id"]
            retry = client.post(
                "/ecommerce/orders/2003/aftersales", json=payload, headers=customer_headers
            )
            assert retry.status_code == 200 and retry.json()["request_id"] == created_request_id
            hidden_request = client.get(
                f"/ecommerce/aftersales/{created_request_id}", headers=stranger_headers
            )
            visible_request = client.get(
                f"/ecommerce/aftersales/{created_request_id}", headers=customer_headers
            )
            assert hidden_request.status_code == 404 and visible_request.status_code == 200

            event_payload = {
                "event_id": webhook_event_id,
                "event_type": "order.shipped",
                "occurred_at": "2026-11-29T00:00:00Z",
                "order_id": "2003",
                "shop_id": "shop-demo-a",
                "customer_id": "customer-demo-a",
                "platform_status": "WAIT_BUYER_RECEIVE",
            }
            raw = json.dumps(event_payload, separators=(",", ":")).encode()
            signature = "sha256=" + hmac.new(
                get_settings().mock_shop_webhook_secret.encode(), raw, hashlib.sha256
            ).hexdigest()
            headers = {"X-MockShop-Signature": signature}
            first = client.post("/webhooks/mock-shop", content=raw, headers=headers)
            duplicate = client.post("/webhooks/mock-shop", content=raw, headers=headers)
            assert first.status_code == 200 and first.json()["duplicate"] is False
            assert duplicate.status_code == 200 and duplicate.json()["duplicate"] is True
            event_read = client.get(
                f"/webhooks/mock-shop/events/{webhook_event_id}?store_id=shop-demo-a",
                headers=customer_headers,
            )
            assert event_read.status_code == 200 and event_read.json()["demo_only"] is True
            invalid_signature = client.post(
                "/webhooks/mock-shop", content=raw, headers={"X-MockShop-Signature": "invalid"}
            )
            assert invalid_signature.status_code == 401

        print(
            "FastAPI PostgreSQL routes: dashboard/orders/runs/approval-resume/"
            "aftersale/webhook all passed"
        )
    finally:
        app_module._new_mock_shop_adapter = original_adapter_factory
        with sessions.begin() as session:
            if approval_thread_id:
                task_ids = select(ApprovalTask.task_id).where(
                    ApprovalTask.thread_id == approval_thread_id,
                    ApprovalTask.tenant_id == "demo-a",
                )
                session.execute(delete(ApprovalTaskEvent).where(
                    ApprovalTaskEvent.task_id.in_(task_ids)
                ))
                session.execute(delete(ApprovalTask).where(
                    ApprovalTask.thread_id == approval_thread_id,
                    ApprovalTask.tenant_id == "demo-a",
                ))
            if approval_run_id:
                session.execute(delete(AgentRun).where(
                    AgentRun.run_id == approval_run_id,
                    AgentRun.tenant_id == "demo-a",
                ))
            if temporary_approver_created:
                session.execute(delete(TenantMembership).where(
                    TenantMembership.tenant_id == "demo-a",
                    TenantMembership.user_id == temporary_approver_id,
                ))
                session.execute(delete(User).where(User.user_id == temporary_approver_id))
            if created_request_id:
                session.execute(delete(AftersaleRequest).where(
                    AftersaleRequest.request_id == created_request_id,
                    AftersaleRequest.tenant_id == "demo-a",
                ))
            session.execute(delete(PlatformOrderState).where(
                PlatformOrderState.platform == "mock-shop",
                PlatformOrderState.tenant_id == "demo-a",
                PlatformOrderState.store_id == "store-demo-a",
                PlatformOrderState.order_id == "2003",
                PlatformOrderState.source_event_id == webhook_event_id,
            ))
            session.execute(delete(WebhookEvent).where(
                WebhookEvent.platform == "mock-shop",
                WebhookEvent.tenant_id == "demo-a",
                WebhookEvent.store_id == "store-demo-a",
                WebhookEvent.event_id == webhook_event_id,
            ))
        temp_dir.cleanup()


if __name__ == "__main__":
    verify()
