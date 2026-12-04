"""Small SQLAlchemy repositories with tenant and role constraints in SQL."""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, sessionmaker

from support_agent.auth import DemoIdentity
from support_agent.persistence.models import (
    ApprovalTask,
    Order,
    ServiceCustomerGrant,
    Tenant,
    TenantMembership,
)


class OrderRepository:
    """Read-only scoped order access for the initial PostgreSQL migration slice."""

    def __init__(self, sessions: sessionmaker[Session]):
        self._sessions = sessions

    def get_for_identity(
        self,
        order_id: str,
        identity: DemoIdentity,
        *,
        store_id: str | None = None,
    ) -> Order | None:
        """Fetch only an order visible to this trusted identity.

        Customer ownership, service grants, or an assigned approval task are
        expressed as SQL predicates/joins so out-of-scope rows aren't loaded.
        Admins intentionally don't receive implicit order access.
        """
        statement = self._scope(identity, store_id=store_id).where(Order.order_id == order_id)
        with self._sessions() as session:
            row = session.execute(statement.limit(1)).first()
            if row is None:
                return None
            order, is_demo = row
            order.is_demo = is_demo
            return order

    def list_for_identity(
        self,
        identity: DemoIdentity,
        *,
        search: str = "",
        status: str = "",
        limit: int = 100,
    ) -> list[Order]:
        statement = self._scope(identity)
        if status:
            statement = statement.where(Order.status == status)
        if search:
            pattern = f"%{search}%"
            statement = statement.where(
                or_(Order.order_id.ilike(pattern), Order.product.ilike(pattern))
            )
        with self._sessions() as session:
            rows = session.execute(
                statement.order_by(Order.created_at.desc()).limit(max(1, min(limit, 200)))
            ).all()
        result = []
        for order, is_demo in rows:
            order.is_demo = is_demo
            result.append(order)
        return result

    @staticmethod
    def _scope(identity: DemoIdentity, *, store_id: str | None = None):
        statement = select(Order, Tenant.is_demo).join(
            Tenant, Tenant.tenant_id == Order.tenant_id
        ).where(Order.tenant_id == identity.tenant_id)
        if store_id is not None:
            statement = statement.where(Order.store_id == store_id)

        if identity.role == "customer":
            if not identity.customer_id:
                return statement.where(False)
            membership = select(TenantMembership.user_id).where(
                TenantMembership.tenant_id == identity.tenant_id,
                TenantMembership.user_id == identity.user_id,
                TenantMembership.role == "customer",
                TenantMembership.customer_id == identity.customer_id,
                TenantMembership.is_active.is_(True),
            ).exists()
            return statement.where(Order.customer_id == identity.customer_id, membership)
        if identity.role == "service":
            grant = select(ServiceCustomerGrant.customer_id).join(
                TenantMembership,
                (TenantMembership.tenant_id == ServiceCustomerGrant.tenant_id)
                & (TenantMembership.user_id == ServiceCustomerGrant.service_user_id),
            ).where(
                ServiceCustomerGrant.tenant_id == identity.tenant_id,
                ServiceCustomerGrant.service_user_id == identity.user_id,
                ServiceCustomerGrant.customer_id == Order.customer_id,
                ServiceCustomerGrant.is_active.is_(True),
                TenantMembership.role == "service",
                TenantMembership.is_active.is_(True),
            ).exists()
            return statement.where(grant)
        if identity.role == "approver":
            assigned_task = select(ApprovalTask.task_id).join(
                TenantMembership,
                (TenantMembership.tenant_id == ApprovalTask.tenant_id)
                & (TenantMembership.user_id == ApprovalTask.approver_id),
            ).where(
                ApprovalTask.tenant_id == identity.tenant_id,
                ApprovalTask.store_id == Order.store_id,
                ApprovalTask.order_id == Order.order_id,
                ApprovalTask.approver_id == identity.user_id,
                TenantMembership.role == "approver",
                TenantMembership.is_active.is_(True),
            ).exists()
            return statement.where(assigned_task)
        # Admins are intentionally not granted implicit business-order access.
        return statement.where(False)
