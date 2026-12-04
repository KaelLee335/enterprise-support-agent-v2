"""Load deterministic fictional fixtures into the configured V2.5 database.

Usage: set DATABASE_URL to an isolated development database, run Alembic first,
then execute ``python scripts/seed_v25_demo.py``. This never reads the V2.1
SQLite database or the Chroma directory.
"""

from __future__ import annotations

from sqlalchemy.orm import sessionmaker

from support_agent.config import get_settings
from support_agent.persistence.database import create_database_engine
from support_agent.persistence.models import (
    ApprovalTask,
    Customer,
    Order,
    OrderCustomerOwnership,
    ServiceCustomerGrant,
    Store,
    Tenant,
    TenantMembership,
    User,
)


def seed_demo_data() -> None:
    engine = create_database_engine()
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as session:
        session.merge(Tenant(tenant_id="demo-a", display_name="Demo Tenant A", is_demo=True))
        session.merge(Tenant(tenant_id="demo-b", display_name="Demo Tenant B", is_demo=True))
        for user_id, name in (
            ("user-demo-a", "Demo Customer A"),
            ("user-demo-a-service", "Demo Service A"),
            ("user-demo-a-service-other", "Demo Service A without grants"),
            ("user-demo-a-approver", "Demo Approver A"),
            ("user-demo-a-admin", "Demo Admin A"),
            ("user-demo-b", "Demo Customer B"),
        ):
            session.merge(User(user_id=user_id, display_name=name, is_active=True))
        for customer_id, tenant_id, name in (
            ("customer-demo-a", "demo-a", "Fictional Customer A"),
            ("customer-demo-b", "demo-a", "Fictional Customer A2"),
            ("customer-demo-c", "demo-b", "Fictional Customer B2"),
        ):
            session.merge(
                Customer(tenant_id=tenant_id, customer_id=customer_id, display_name=name, is_active=True)
            )
        session.merge(
            Store(
                tenant_id="demo-a", store_id="store-demo-a", platform="mock-shop",
                external_store_id="shop-demo-a", display_name="Fictional Store A", is_active=True,
            )
        )
        session.merge(
            Store(
                tenant_id="demo-b", store_id="store-demo-b", platform="mock-shop",
                external_store_id="shop-demo-b", display_name="Fictional Store B", is_active=True,
            )
        )
        memberships = (
            ("demo-a", "user-demo-a", "customer", "customer-demo-a"),
            ("demo-a", "user-demo-a-service", "service", None),
            ("demo-a", "user-demo-a-service-other", "service", None),
            ("demo-a", "user-demo-a-approver", "approver", None),
            ("demo-a", "user-demo-a-admin", "admin", None),
            ("demo-b", "user-demo-b", "customer", "customer-demo-c"),
        )
        for tenant_id, user_id, role, customer_id in memberships:
            session.merge(
                TenantMembership(
                    tenant_id=tenant_id, user_id=user_id, role=role,
                    customer_id=customer_id, is_active=True,
                )
            )
        session.merge(
            ServiceCustomerGrant(
                tenant_id="demo-a", service_user_id="user-demo-a-service",
                customer_id="customer-demo-a", is_active=True,
                granted_by="user-demo-a-admin",
            )
        )
        session.merge(
            ServiceCustomerGrant(
                tenant_id="demo-a", service_user_id="user-demo-a-service",
                customer_id="customer-demo-b", is_active=True,
                granted_by="user-demo-a-admin",
            )
        )
        for tenant_id, store_id, order_id, customer_id, product in (
            ("demo-a", "store-demo-a", "1001", "customer-demo-a", "Fictional customized mug"),
            ("demo-b", "store-demo-b", "2001", "customer-demo-c", "Fictional desk lamp"),
        ):
            session.merge(
                Order(
                    tenant_id=tenant_id, store_id=store_id, order_id=order_id,
                    customer_id=customer_id, platform="mock-shop", product=product,
                    is_customized=(order_id == "1001"), quantity=1,
                    currency="CNY", status="completed",
                )
            )
            session.merge(
                OrderCustomerOwnership(
                    tenant_id=tenant_id,
                    source="sqlite" if order_id == "1001" else "mock-shop",
                    store_id="" if order_id == "1001" else (
                        "shop-demo-a" if tenant_id == "demo-a" else "shop-demo-b"
                    ),
                    order_id=order_id,
                    customer_id=customer_id,
                    is_active=True,
                )
            )
        for tenant_id, store_id, order_id, customer_id, product, status, amount in (
            ("demo-a", "store-demo-a", "2001", "customer-demo-a", "Fictional mug", "pending_shipment", 5900),
            ("demo-a", "store-demo-a", "2002", "customer-demo-a", "Fictional backpack", "shipped", 12900),
            ("demo-a", "store-demo-a", "2003", "customer-demo-a", "Fictional headphones", "delivered", 19900),
            ("demo-a", "store-demo-a", "2004", "customer-demo-b", "Fictional keyboard", "aftersale_pending", 25900),
            ("demo-a", "store-demo-a", "2005", "customer-demo-b", "Fictional mouse", "refunded", 8900),
            ("demo-b", "store-demo-b", "2006", "customer-demo-c", "Fictional desk lamp", "delivered", 4500),
        ):
            session.merge(
                Order(
                    tenant_id=tenant_id, store_id=store_id, order_id=order_id,
                    customer_id=customer_id, platform="mock-shop", product=product,
                    quantity=1, amount_minor=amount, currency="CNY", status=status,
                )
            )
        for order_id, customer_id in (
            ("2001", "customer-demo-a"),
            ("2002", "customer-demo-a"),
            ("2003", "customer-demo-a"),
            ("2004", "customer-demo-b"),
            ("2005", "customer-demo-b"),
        ):
            session.merge(
                OrderCustomerOwnership(
                    tenant_id="demo-a", source="mock-shop", store_id="shop-demo-a",
                    order_id=order_id, customer_id=customer_id, is_active=True,
                )
            )
        session.merge(
            OrderCustomerOwnership(
                tenant_id="demo-b", source="mock-shop", store_id="shop-demo-b",
                order_id="2006", customer_id="customer-demo-c", is_active=True,
            )
        )
        session.merge(
            ApprovalTask(
                task_id="task-demo-a-1001",
                tenant_id="demo-a",
                store_id="store-demo-a",
                order_id="1001",
                customer_id="customer-demo-a",
                requester_id="user-demo-a",
                actor_id="user-demo-a",
                approver_id="user-demo-a-approver",
                thread_id="thread-demo-a-1001",
                action_id="action-demo-a-1001",
                idempotency_key="approval-demo-a-1001",
                status="pending",
            )
        )
    engine.dispose()


if __name__ == "__main__":
    if not get_settings().database_url:
        raise SystemExit("DATABASE_URL is required; no database was modified")
    seed_demo_data()
