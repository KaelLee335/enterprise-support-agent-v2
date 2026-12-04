"""PostgreSQL implementations for the legacy database function contract.

The public functions in ``db.py`` dispatch here only when the explicit
V25_ORDER_STORAGE_BACKEND=postgres switch is enabled. Writes are scoped and
transactional; SQLite remains the default compatibility backend.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import and_, case, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from support_agent.db import AftersaleIdempotencyConflict, WebhookEventConflict
from support_agent.persistence.database import get_session_factory
from support_agent.persistence.models import (
    ActionRecord,
    AftersaleRequest,
    AgentRun,
    ApprovalTask,
    ApprovalTaskEvent,
    ApprovalResumeAttempt,
    Customer,
    Order,
    OrderCustomerOwnership,
    PlatformOrderState,
    ServiceCustomerGrant,
    Store,
    SupportTicket,
    TicketMessage,
    Tenant,
    TenantMembership,
    User,
    WebhookEvent,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _row(model: Any) -> dict[str, Any]:
    return {
        column.name: (
            value.isoformat() if isinstance(value := getattr(model, column.name), datetime) else value
        )
        for column in model.__table__.columns
    }


def _order_dict(order: Order) -> dict[str, Any]:
    values = {
        "order_id": order.order_id,
        "tenant_id": order.tenant_id,
        "customer_id": order.customer_id,
        "owner_customer_id": order.customer_id,
        "product": order.product,
        "product_type": order.product_type,
        "is_customized": order.is_customized,
        "quantity": order.quantity,
        "amount_cents": order.amount_minor,
        "currency": order.currency,
        "status": order.status,
        "created_date": order.created_at.isoformat() if order.created_at else None,
        "paid_date": order.paid_at.isoformat() if order.paid_at else None,
        "shipped_date": order.shipped_at.isoformat() if order.shipped_at else None,
        "received_date": order.received_at.isoformat() if order.received_at else None,
        "feedback_date": order.feedback_at.isoformat() if order.feedback_at else None,
        "issue_description": order.issue_description,
        "refund_started_date": order.refund_started_at.isoformat() if order.refund_started_at else None,
        "refund_completed_date": order.refund_completed_at.isoformat() if order.refund_completed_at else None,
        "is_demo": bool(order.is_demo),
    }
    return values


def fetch_tenant_user(tenant_id: str, user_id: str) -> dict[str, Any] | None:
    with get_session_factory()() as session:
        row = session.execute(
            select(
                TenantMembership.tenant_id,
                TenantMembership.user_id,
                TenantMembership.role,
                TenantMembership.customer_id,
                (TenantMembership.is_active & User.is_active).label("is_active"),
            )
            .join(User, User.user_id == TenantMembership.user_id)
            .where(TenantMembership.tenant_id == tenant_id, TenantMembership.user_id == user_id)
        ).mappings().first()
        return dict(row) if row else None


def list_tenant_users(admin: Any) -> list[dict[str, Any]] | None:
    with get_session_factory()() as session:
        allowed = session.scalar(
            select(TenantMembership.user_id).where(
                TenantMembership.tenant_id == admin.tenant_id,
                TenantMembership.user_id == admin.user_id,
                TenantMembership.role == "admin",
                TenantMembership.is_active.is_(True),
            ).exists()
        )
        if not allowed:
            return None
        rows = session.execute(
            select(TenantMembership.user_id, TenantMembership.role,
                   TenantMembership.customer_id,
                   (TenantMembership.is_active & User.is_active).label("is_active"))
            .join(User, User.user_id == TenantMembership.user_id)
            .where(TenantMembership.tenant_id == admin.tenant_id)
            .order_by(TenantMembership.user_id)
        ).mappings().all()
        return [dict(row) for row in rows]


def find_customer_user(tenant_id: str, customer_id: str) -> str | None:
    with get_session_factory()() as session:
        return session.scalar(
            select(TenantMembership.user_id).join(
                User, User.user_id == TenantMembership.user_id
            ).where(
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.customer_id == customer_id,
                TenantMembership.role == "customer",
                TenantMembership.is_active.is_(True),
                User.is_active.is_(True),
            ).order_by(TenantMembership.user_id).limit(1)
        )


def find_tenant_approver(tenant_id: str) -> str | None:
    with get_session_factory()() as session:
        return session.scalar(
            select(TenantMembership.user_id).join(
                User, User.user_id == TenantMembership.user_id
            ).where(
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.role == "approver",
                TenantMembership.is_active.is_(True),
                User.is_active.is_(True),
            ).order_by(TenantMembership.user_id).limit(1)
        )


def set_tenant_user_role(admin: Any, user_id: str, role: str, customer_id: str | None = None) -> bool:
    if role not in {"customer", "service", "approver", "admin"}:
        return False
    if (role == "customer") != bool(customer_id):
        return False
    with get_session_factory()() as session, session.begin():
        admin_ok = session.scalar(select(TenantMembership.user_id).where(
            TenantMembership.tenant_id == admin.tenant_id,
            TenantMembership.user_id == admin.user_id,
            TenantMembership.role == "admin",
            TenantMembership.is_active.is_(True),
        ).exists())
        target = session.get(TenantMembership, (admin.tenant_id, user_id))
        if not admin_ok or target is None:
            return False
        if customer_id and session.get(Customer, (admin.tenant_id, customer_id)) is None:
            return False
        if role != "approver" and session.scalar(select(ApprovalTask.task_id).where(
            ApprovalTask.tenant_id == admin.tenant_id,
            ApprovalTask.approver_id == user_id,
            ApprovalTask.status == "pending",
        ).limit(1)):
            return False
        target.role = role
        target.customer_id = customer_id
        return True


def set_service_customer_grant(
    admin: Any, service_user_id: str, customer_id: str, *, allowed: bool
) -> bool:
    with get_session_factory()() as session, session.begin():
        admin_role = session.scalar(select(TenantMembership.role).where(
            TenantMembership.tenant_id == admin.tenant_id,
            TenantMembership.user_id == admin.user_id,
            TenantMembership.is_active.is_(True),
        ))
        service_role = session.scalar(select(TenantMembership.role).where(
            TenantMembership.tenant_id == admin.tenant_id,
            TenantMembership.user_id == service_user_id,
            TenantMembership.is_active.is_(True),
        ))
        customer = session.get(Customer, (admin.tenant_id, customer_id))
        if admin_role != "admin" or service_role != "service" or customer is None or not customer.is_active:
            return False
        grant = session.get(ServiceCustomerGrant, (admin.tenant_id, service_user_id, customer_id))
        if allowed:
            if grant is None:
                session.add(ServiceCustomerGrant(
                    tenant_id=admin.tenant_id, service_user_id=service_user_id,
                    customer_id=customer_id, is_active=True, granted_by=admin.user_id,
                ))
            else:
                grant.is_active = True
                grant.granted_by = admin.user_id
            return True
        if grant is None:
            return False
        grant.is_active = False
        return True


def _identity_order_scope(identity: Any):
    if identity.role == "customer":
        if not identity.customer_id:
            return None
        return (Order.customer_id == identity.customer_id) & select(
            TenantMembership.user_id
        ).where(
            TenantMembership.tenant_id == identity.tenant_id,
            TenantMembership.user_id == identity.user_id,
            TenantMembership.role == "customer",
            TenantMembership.customer_id == identity.customer_id,
            TenantMembership.is_active.is_(True),
        ).exists()
    if identity.role == "service":
        return select(ServiceCustomerGrant.customer_id).join(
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
    if identity.role == "approver":
        return select(ApprovalTask.task_id).join(
            TenantMembership,
            (TenantMembership.tenant_id == ApprovalTask.tenant_id)
            & (TenantMembership.user_id == ApprovalTask.approver_id),
        ).where(
            ApprovalTask.tenant_id == identity.tenant_id,
            ApprovalTask.order_id == Order.order_id,
            ApprovalTask.store_id == Order.store_id,
            ApprovalTask.approver_id == identity.user_id,
            TenantMembership.role == "approver",
            TenantMembership.is_active.is_(True),
        ).exists()
    return None


def fetch_order(order_id: str, identity: Any) -> dict[str, Any] | None:
    scope = _identity_order_scope(identity)
    if scope is None:
        return None
    with get_session_factory()() as session:
        order = session.scalar(select(Order).where(
            Order.tenant_id == identity.tenant_id,
            Order.order_id == order_id,
            scope,
        ).limit(1))
        return _order_dict(order) if order else None


def list_orders_for_identity(
    identity: Any, *, search: str = "", status: str = "", limit: int = 100
) -> list[dict[str, Any]]:
    scope = _identity_order_scope(identity)
    if scope is None:
        return []
    statement = select(Order).where(Order.tenant_id == identity.tenant_id, scope)
    if search.strip():
        term = f"%{search.strip()[:100]}%"
        statement = statement.where(or_(Order.order_id.ilike(term), Order.product.ilike(term),
                                        func.coalesce(Order.issue_description, "").ilike(term)))
    if status.strip():
        statement = statement.where(Order.status == status.strip()[:40])
    with get_session_factory()() as session:
        rows = session.scalars(statement.order_by(Order.created_at.desc(), Order.order_id)
                               .limit(max(1, min(limit, 200)))).all()
        return [_order_dict(row) for row in rows]


def dashboard_for_identity(identity: Any) -> dict[str, Any]:
    with get_session_factory()() as session:
        counts = session.execute(select(
            func.count().label("total"),
            func.sum(case((AgentRun.status == "completed", 1), else_=0)).label("completed"),
            func.sum(case((AgentRun.status == "failed", 1), else_=0)).label("failed"),
            func.sum(case((AgentRun.status.in_(("running", "pending")), 1), else_=0)).label("active"),
        ).where(AgentRun.tenant_id == identity.tenant_id, AgentRun.user_id == identity.user_id)).mappings().one()
        rows = session.scalars(select(AgentRun).where(
            AgentRun.tenant_id == identity.tenant_id, AgentRun.user_id == identity.user_id
        ).order_by(AgentRun.started_at.desc()).limit(8)).all()
        pending = session.scalar(select(func.count()).select_from(ApprovalTask).where(
            ApprovalTask.tenant_id == identity.tenant_id,
            ApprovalTask.approver_id == identity.user_id,
            ApprovalTask.status == "pending",
        )) if identity.role == "approver" else 0
    return {
        "runs": {key: int(counts[key] or 0) for key in ("total", "completed", "failed", "active")},
        "pending_approvals": int(pending or 0),
        "average_duration_ms": None,
        "token_usage": None,
        "recent_runs": [{
            "run_id": row.run_id, "trace_id": row.trace_id, "intent": row.intent,
            "status": row.status, "error_type": row.error_type,
            "started_at": row.started_at.isoformat(),
            "finished_at": row.finished_at.isoformat() if row.finished_at else None,
        } for row in rows],
        "scope": "current_user_and_tenant",
    }


def list_approval_history(identity: Any) -> list[dict[str, Any]]:
    if identity.role != "approver":
        return []
    with get_session_factory()() as session:
        tasks = session.scalars(select(ApprovalTask).where(
            ApprovalTask.tenant_id == identity.tenant_id,
            ApprovalTask.approver_id == identity.user_id,
        ).order_by(ApprovalTask.created_at.desc()).limit(100)).all()
        return [_row(task) for task in tasks]


def _task_row(task: ApprovalTask) -> dict[str, Any]:
    result = _row(task)
    result.update(source=task.source)
    return result


def create_approval_task(
    *, task_id: str, tenant_id: str, order_id: str, customer_id: str,
    requester_id: str, actor_id: str, approver_id: str, thread_id: str,
) -> dict[str, Any]:
    with get_session_factory()() as session, session.begin():
        memberships = session.scalars(select(TenantMembership).where(
            TenantMembership.tenant_id == tenant_id,
            TenantMembership.user_id.in_((requester_id, actor_id, approver_id)),
            TenantMembership.is_active.is_(True),
        )).all()
        by_id = {membership.user_id: membership for membership in memberships}
        requester, actor, approver = by_id.get(requester_id), by_id.get(actor_id), by_id.get(approver_id)
        if approver is None or approver.role != "approver":
            raise PermissionError("assigned approver is not active in this tenant")
        if actor is None or actor.role not in {"customer", "service"}:
            raise PermissionError("only customer or service can request approval")
        if requester is None or requester.role != "customer" or requester.customer_id != customer_id:
            raise PermissionError("requesting customer does not own the requested order")
        if requester_id == approver_id or actor_id == approver_id:
            raise PermissionError("self approval is not allowed")
        if actor.role == "customer" and actor.customer_id != customer_id:
            raise PermissionError("customer cannot request another customer's approval")
        if actor.role == "service":
            grant = session.get(ServiceCustomerGrant, (tenant_id, actor_id, customer_id))
            if grant is None or not grant.is_active:
                raise PermissionError("service user lacks customer grant")
        order = session.scalar(select(Order).where(
            Order.tenant_id == tenant_id, Order.order_id == order_id,
            Order.customer_id == customer_id,
        ).limit(1))
        if order is None:
            raise PermissionError("order ownership is not authorized")
        existing = session.scalar(select(ApprovalTask).where(
            ApprovalTask.tenant_id == tenant_id, ApprovalTask.thread_id == thread_id
        ))
        if existing:
            return _task_row(existing)
        now = _now()
        task = ApprovalTask(
            task_id=task_id, tenant_id=tenant_id, source="sqlite", store_id=order.store_id,
            order_id=order_id, customer_id=customer_id, requester_id=requester_id,
            actor_id=actor_id, approver_id=approver_id, thread_id=thread_id, action_id=task_id,
            idempotency_key=f"approval:{thread_id}", status="pending",
            created_at=now, updated_at=now,
        )
        session.add(task)
        session.flush()
        session.add(ApprovalTaskEvent(
            event_id=uuid4().hex, tenant_id=tenant_id, task_id=task_id,
            actor_id=actor_id, event_type="assigned", created_at=now,
        ))
        return _task_row(task)


def fetch_approval_task_for_identity(thread_id: str, identity: Any) -> dict[str, Any] | None:
    with get_session_factory()() as session:
        task = session.scalar(select(ApprovalTask).join(
            TenantMembership,
            (TenantMembership.tenant_id == ApprovalTask.tenant_id)
            & (TenantMembership.user_id == identity.user_id),
        ).where(
            ApprovalTask.thread_id == thread_id,
            ApprovalTask.tenant_id == identity.tenant_id,
            TenantMembership.is_active.is_(True),
            or_(ApprovalTask.approver_id == identity.user_id,
                ApprovalTask.requester_id == identity.user_id,
                ApprovalTask.actor_id == identity.user_id),
        ))
        return _task_row(task) if task else None


def list_assigned_approval_tasks(identity: Any) -> list[dict[str, Any]]:
    if identity.role != "approver":
        return []
    with get_session_factory()() as session:
        tasks = session.scalars(select(ApprovalTask).join(
            TenantMembership,
            (TenantMembership.tenant_id == ApprovalTask.tenant_id)
            & (TenantMembership.user_id == ApprovalTask.approver_id),
        ).where(
            ApprovalTask.tenant_id == identity.tenant_id,
            ApprovalTask.approver_id == identity.user_id,
            ApprovalTask.status == "pending",
            TenantMembership.role == "approver",
            TenantMembership.is_active.is_(True),
        ).order_by(ApprovalTask.created_at)).all()
        return [{key: value for key, value in _task_row(task).items() if key in {
            "task_id", "tenant_id", "order_id", "customer_id", "requester_id",
            "actor_id", "status", "created_at", "thread_id", "source", "store_id",
            "action_id", "decision", "updated_at", "resume_status", "resume_attempts",
            "resume_error_type",
        }} for task in tasks]


def decide_approval_task(task_id: str, identity: Any, *, approved: bool, comment: str = "") -> dict[str, Any] | None:
    if identity.role != "approver":
        return None
    now = _now()
    next_status = "approved" if approved else "rejected"
    next_decision = "approve" if approved else "reject"
    with get_session_factory()() as session, session.begin():
        result = session.execute(update(ApprovalTask).where(
            ApprovalTask.task_id == task_id,
            ApprovalTask.tenant_id == identity.tenant_id,
            ApprovalTask.approver_id == identity.user_id,
            ApprovalTask.status == "pending",
            ApprovalTask.requester_id != identity.user_id,
            ApprovalTask.actor_id != identity.user_id,
            select(TenantMembership.user_id).where(
                TenantMembership.tenant_id == identity.tenant_id,
                TenantMembership.user_id == identity.user_id,
                TenantMembership.role == "approver",
                TenantMembership.is_active.is_(True),
            ).exists(),
        ).values(status=next_status, decision=next_decision, decision_by=identity.user_id,
                 decision_at=now, updated_at=now, resume_status="recorded", resume_error_type=None))
        if result.rowcount != 1:
            return None
        session.add(ApprovalTaskEvent(
            event_id=uuid4().hex, tenant_id=identity.tenant_id, task_id=task_id,
            actor_id=identity.user_id, event_type="approved" if approved else "rejected",
            created_at=now, details_json=json.dumps({"comment": comment} if comment else {}, ensure_ascii=False),
        ))
        return _task_row(session.get(ApprovalTask, task_id))


def begin_approval_resume(task_id: str, identity: Any, *, stale_after_seconds: int = 60) -> dict[str, Any] | None:
    if identity.role != "approver":
        return None
    now = _now()
    with get_session_factory()() as session, session.begin():
        task = session.scalar(select(ApprovalTask).join(
            TenantMembership,
            (TenantMembership.tenant_id == ApprovalTask.tenant_id)
            & (TenantMembership.user_id == ApprovalTask.approver_id),
        ).where(
            ApprovalTask.task_id == task_id,
            ApprovalTask.tenant_id == identity.tenant_id,
            ApprovalTask.approver_id == identity.user_id,
            ApprovalTask.decision.is_not(None),
            TenantMembership.role == "approver",
            TenantMembership.is_active.is_(True),
        ).with_for_update())
        if task is None or task.resume_status == "completed":
            return None
        active = session.scalar(select(ApprovalResumeAttempt).where(
            ApprovalResumeAttempt.tenant_id == identity.tenant_id,
            ApprovalResumeAttempt.task_id == task_id,
            ApprovalResumeAttempt.status == "running",
        ).order_by(ApprovalResumeAttempt.started_at.desc()).with_for_update())
        if active is not None:
            started = active.started_at
            if started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            if (now - started).total_seconds() < stale_after_seconds:
                return None
            active.status = "failed"
            active.error_type = "interrupted"
            active.finished_at = now
        attempt_id = uuid4().hex
        task.resume_status = "running"
        task.resume_attempts = (task.resume_attempts or 0) + 1
        task.resume_error_type = None
        task.updated_at = now
        session.add(ApprovalResumeAttempt(
            attempt_id=attempt_id, tenant_id=identity.tenant_id, task_id=task_id,
            actor_id=identity.user_id, status="running", started_at=now,
        ))
        result = _task_row(task)
        result["resume_attempt_id"] = attempt_id
        return result


def finish_approval_resume(
    task_id: str, attempt_id: str, identity: Any, *, succeeded: bool, error_type: str | None = None,
) -> bool:
    status = "completed" if succeeded else "failed"
    now = _now()
    with get_session_factory()() as session, session.begin():
        attempt = session.scalar(select(ApprovalResumeAttempt).where(
            ApprovalResumeAttempt.attempt_id == attempt_id,
            ApprovalResumeAttempt.task_id == task_id,
            ApprovalResumeAttempt.tenant_id == identity.tenant_id,
            ApprovalResumeAttempt.actor_id == identity.user_id,
            ApprovalResumeAttempt.status == "running",
        ).with_for_update())
        task = session.scalar(select(ApprovalTask).where(
            ApprovalTask.task_id == task_id,
            ApprovalTask.tenant_id == identity.tenant_id,
            ApprovalTask.approver_id == identity.user_id,
        ).with_for_update())
        if attempt is None or task is None:
            return False
        attempt.status = status
        attempt.error_type = error_type
        attempt.finished_at = now
        task.resume_status = status
        task.resume_error_type = error_type
        task.updated_at = now
        return True


def recover_approval_resume_completion(task_id: str, identity: Any) -> bool:
    if identity.role != "approver":
        return False
    now = _now()
    with get_session_factory()() as session, session.begin():
        task = session.scalar(select(ApprovalTask).join(
            TenantMembership,
            (TenantMembership.tenant_id == ApprovalTask.tenant_id)
            & (TenantMembership.user_id == ApprovalTask.approver_id),
        ).where(
            ApprovalTask.task_id == task_id,
            ApprovalTask.tenant_id == identity.tenant_id,
            ApprovalTask.approver_id == identity.user_id,
            ApprovalTask.decision.is_not(None),
            TenantMembership.role == "approver",
            TenantMembership.is_active.is_(True),
        ).with_for_update())
        if task is None:
            return False
        attempts = session.scalars(select(ApprovalResumeAttempt).where(
            ApprovalResumeAttempt.tenant_id == identity.tenant_id,
            ApprovalResumeAttempt.task_id == task_id,
            ApprovalResumeAttempt.status == "running",
        ).with_for_update()).all()
        for attempt in attempts:
            attempt.status = "completed"
            attempt.error_type = None
            attempt.finished_at = now
        task.resume_status = "completed"
        task.resume_error_type = None
        task.updated_at = now
        return True


def list_approval_task_events(thread_id: str, identity: Any) -> list[dict[str, Any]] | None:
    if identity.role != "approver":
        return None
    with get_session_factory()() as session:
        task = session.scalar(select(ApprovalTask).where(
            ApprovalTask.thread_id == thread_id,
            ApprovalTask.tenant_id == identity.tenant_id,
            ApprovalTask.approver_id == identity.user_id,
        ))
        if task is None:
            return None
        events = session.scalars(select(ApprovalTaskEvent).where(
            ApprovalTaskEvent.tenant_id == identity.tenant_id,
            ApprovalTaskEvent.task_id == task.task_id,
        )).all()
        attempts = session.scalars(select(ApprovalResumeAttempt).where(
            ApprovalResumeAttempt.tenant_id == identity.tenant_id,
            ApprovalResumeAttempt.task_id == task.task_id,
        )).all()
    result = [
        {"id": event.event_id, "type": event.event_type, "actor_id": event.actor_id,
         "created_at": event.created_at.isoformat(), "details": json.loads(event.details_json or "{}")}
        for event in events
    ]
    for item in attempts:
        common = {"actor_id": item.actor_id, "attempt_id": item.attempt_id}
        result.append({"id": f"{item.attempt_id}:started", "type": "resume_started",
                       "actor_id": item.actor_id, "created_at": item.started_at.isoformat(),
                       "details": common})
        if item.finished_at:
            result.append({"id": f"{item.attempt_id}:finished", "type": "resume_" + item.status,
                           "actor_id": item.actor_id, "created_at": item.finished_at.isoformat(),
                           "details": {**common, "error_type": item.error_type}})
    return sorted(result, key=lambda event: (event["created_at"], event["id"]))


def assign_approval_task(task_id: str, admin: Any, approver_id: str) -> bool:
    now = _now()
    with get_session_factory()() as session, session.begin():
        admin_ok = session.scalar(select(TenantMembership.user_id).where(
            TenantMembership.tenant_id == admin.tenant_id,
            TenantMembership.user_id == admin.user_id,
            TenantMembership.role == "admin",
            TenantMembership.is_active.is_(True),
        ).exists())
        approver_ok = session.scalar(select(TenantMembership.user_id).where(
            TenantMembership.tenant_id == admin.tenant_id,
            TenantMembership.user_id == approver_id,
            TenantMembership.role == "approver",
            TenantMembership.is_active.is_(True),
        ).exists())
        if not admin_ok or not approver_ok:
            return False
        result = session.execute(update(ApprovalTask).where(
            ApprovalTask.task_id == task_id,
            ApprovalTask.tenant_id == admin.tenant_id,
            ApprovalTask.status == "pending",
            ApprovalTask.requester_id != approver_id,
            ApprovalTask.actor_id != approver_id,
        ).values(approver_id=approver_id, updated_at=now))
        if result.rowcount != 1:
            return False
        session.add(ApprovalTaskEvent(
            event_id=uuid4().hex, tenant_id=admin.tenant_id, task_id=task_id,
            actor_id=admin.user_id, event_type="assigned", created_at=now,
            details_json=json.dumps({"approver_id": approver_id}),
        ))
        return True


def create_agent_run(run_id: str, trace_id: str, user_id: str, tenant_id: str) -> None:
    with get_session_factory()() as session, session.begin():
        session.add(AgentRun(
            run_id=run_id, trace_id=trace_id, user_id=user_id, tenant_id=tenant_id,
            status="running", started_at=_now(), is_demo=True,
        ))


def update_agent_run(run_id: str, identity: Any, *, status: str,
                     intent: str | None = None, error_type: str | None = None) -> bool:
    if status not in {"running", "pending", "completed", "failed"}:
        raise ValueError("invalid demo run status")
    now = _now()
    with get_session_factory()() as session, session.begin():
        result = session.execute(update(AgentRun).where(
            AgentRun.run_id == run_id, AgentRun.tenant_id == identity.tenant_id,
            AgentRun.user_id == identity.user_id,
        ).values(status=status, intent=func.coalesce(intent, AgentRun.intent),
                 error_type=error_type, finished_at=None if status == "running" else now))
        return result.rowcount == 1


def update_agent_run_system(run_id: str, tenant_id: str, *, status: str,
                            intent: str | None = None, error_type: str | None = None) -> bool:
    if status not in {"running", "pending", "completed", "failed"}:
        raise ValueError("invalid demo run status")
    now = _now()
    with get_session_factory()() as session, session.begin():
        result = session.execute(update(AgentRun).where(
            AgentRun.run_id == run_id, AgentRun.tenant_id == tenant_id,
        ).values(status=status, intent=func.coalesce(intent, AgentRun.intent),
                 error_type=error_type, finished_at=None if status == "running" else now))
        return result.rowcount == 1


def fetch_agent_run(run_id: str, identity: Any) -> dict[str, Any] | None:
    with get_session_factory()() as session:
        run = session.scalar(select(AgentRun).where(
            AgentRun.run_id == run_id, AgentRun.tenant_id == identity.tenant_id,
            AgentRun.user_id == identity.user_id,
        ))
        return _row(run) if run else None


def list_agent_runs(identity: Any, *, limit: int = 50) -> list[dict[str, Any]]:
    with get_session_factory()() as session:
        runs = session.scalars(select(AgentRun).where(
            AgentRun.tenant_id == identity.tenant_id, AgentRun.user_id == identity.user_id,
        ).order_by(AgentRun.started_at.desc()).limit(max(1, min(limit, 200)))).all()
        return [_row(run) for run in runs]


def delete_agent_run(run_id: str, tenant_id: str) -> bool:
    with get_session_factory()() as session, session.begin():
        result = session.execute(delete(AgentRun).where(
            AgentRun.run_id == run_id, AgentRun.tenant_id == tenant_id,
            AgentRun.is_demo.is_(True),
        ))
        return result.rowcount == 1


def reserve_aftersale_request(*, request_id: str, tenant_id: str, user_id: str,
                              actor_id: str, customer_id: str, order_id: str,
                              platform: str, reason: str, idempotency_key: str):
    now = _now()
    with get_session_factory()() as session, session.begin():
        statement = pg_insert(AftersaleRequest).values(
            request_id=request_id, tenant_id=tenant_id, user_id=user_id,
            actor_id=actor_id, customer_id=customer_id, order_id=order_id,
            platform=platform, reason=reason, idempotency_key=idempotency_key,
            status="submitting", created_at=now, updated_at=now,
        ).on_conflict_do_nothing(constraint="uq_aftersale_tenant_idempotency").returning(
            AftersaleRequest.request_id
        )
        created = session.execute(statement).scalar_one_or_none() is not None
        request = session.scalar(select(AftersaleRequest).where(
            AftersaleRequest.tenant_id == tenant_id,
            AftersaleRequest.idempotency_key == idempotency_key,
        ))
        if request is None:
            raise RuntimeError("aftersale request reservation failed")
        result = _row(request)
        strict = {"user_id": user_id, "order_id": order_id,
                  "platform": platform, "reason": reason}
        nullable = {"actor_id": actor_id, "customer_id": customer_id}
        conflict = any(result[field] != expected for field, expected in strict.items())
        conflict |= any(result[field] is not None and result[field] != expected
                        for field, expected in nullable.items())
        if conflict:
            raise AftersaleIdempotencyConflict("Idempotency key already used for another request")
        return result, created


def update_aftersale_request(request_id: str, identity: Any, *, status: str,
                             platform_aftersale_id: str | None = None) -> bool:
    if status not in {"submitting", "pending_demo", "failed"}:
        raise ValueError("invalid demo aftersale status")
    with get_session_factory()() as session, session.begin():
        result = session.execute(update(AftersaleRequest).where(
            AftersaleRequest.request_id == request_id,
            AftersaleRequest.tenant_id == identity.tenant_id,
            AftersaleRequest.actor_id == identity.user_id,
        ).values(status=status,
                 platform_aftersale_id=func.coalesce(platform_aftersale_id,
                                                      AftersaleRequest.platform_aftersale_id),
                 updated_at=_now()))
        return result.rowcount == 1


def fetch_aftersale_request(request_id: str, identity: Any) -> dict[str, Any] | None:
    with get_session_factory()() as session:
        membership = session.get(TenantMembership, (identity.tenant_id, identity.user_id))
        if membership is None or not membership.is_active:
            return None
        request = session.scalar(select(AftersaleRequest).where(
            AftersaleRequest.request_id == request_id,
            AftersaleRequest.tenant_id == identity.tenant_id,
            or_(AftersaleRequest.user_id == identity.user_id,
                and_(membership.role == "customer",
                     AftersaleRequest.customer_id == membership.customer_id),
                and_(membership.role == "service",
                     select(ServiceCustomerGrant.customer_id).where(
                         ServiceCustomerGrant.tenant_id == identity.tenant_id,
                         ServiceCustomerGrant.service_user_id == identity.user_id,
                         ServiceCustomerGrant.customer_id == AftersaleRequest.customer_id,
                         ServiceCustomerGrant.is_active.is_(True),
                     ).exists())),
        ))
        return _row(request) if request else None


def can_access_platform_order(identity: Any, order: Any) -> bool:
    if identity.tenant_id != order.tenant_id:
        return False
    role = "customer" if identity.role == "requester" else identity.role
    with get_session_factory()() as session:
        membership = session.get(TenantMembership, (identity.tenant_id, identity.user_id))
        if membership is None or not membership.is_active or membership.role != role:
            return False
        ownership = select(OrderCustomerOwnership.order_id).where(
            OrderCustomerOwnership.tenant_id == identity.tenant_id,
            OrderCustomerOwnership.source == "mock-shop",
            OrderCustomerOwnership.store_id == order.store_id,
            OrderCustomerOwnership.order_id == order.order_id,
            OrderCustomerOwnership.customer_id == order.customer_id,
            OrderCustomerOwnership.is_active.is_(True),
        ).exists()
        if role == "customer":
            return membership.customer_id == order.customer_id and bool(session.scalar(select(ownership)))
        if role == "service":
            grant = select(ServiceCustomerGrant.customer_id).where(
                ServiceCustomerGrant.tenant_id == identity.tenant_id,
                ServiceCustomerGrant.service_user_id == identity.user_id,
                ServiceCustomerGrant.customer_id == order.customer_id,
                ServiceCustomerGrant.is_active.is_(True),
            ).exists()
            return bool(session.scalar(select(ownership & grant)))
        if role == "approver":
            internal_store_id = _internal_store_id(session, identity.tenant_id, order.store_id)
            if internal_store_id is None:
                return False
            assigned = select(ApprovalTask.task_id).where(
                ApprovalTask.tenant_id == identity.tenant_id,
                ApprovalTask.approver_id == identity.user_id,
                ApprovalTask.source == "mock-shop",
                ApprovalTask.store_id == internal_store_id,
                ApprovalTask.order_id == order.order_id,
                ApprovalTask.status == "pending",
            ).exists()
            return bool(session.scalar(select(assigned)))
        return False


def _internal_store_id(session: Session, tenant_id: str, external_store_id: str) -> str | None:
    return session.scalar(select(Store.store_id).where(
        Store.tenant_id == tenant_id,
        Store.external_store_id == external_store_id,
        Store.is_active.is_(True),
    ))


def process_mockshop_webhook(*, event_id: str, event_type: str, tenant_id: str,
                             store_id: str, order_id: str, customer_id: str,
                             platform_status: str, occurred_at: str, payload_sha256: str):
    now = _now()
    occurred = datetime.fromisoformat(occurred_at.replace("Z", "+00:00"))
    with get_session_factory()() as session, session.begin():
        internal_store_id = _internal_store_id(session, tenant_id, store_id)
        if internal_store_id is None:
            raise ValueError("unknown MockShop store for tenant")
        owned_order = session.scalar(select(Order.order_id).where(
            Order.tenant_id == tenant_id,
            Order.store_id == internal_store_id,
            Order.order_id == order_id,
            Order.customer_id == customer_id,
        ))
        if owned_order is None:
            raise ValueError("MockShop webhook order ownership does not match the stored order")
        inserted = session.execute(pg_insert(WebhookEvent).values(
            platform="mock-shop", event_id=event_id, event_type=event_type,
            tenant_id=tenant_id, store_id=internal_store_id, order_id=order_id,
            payload_sha256=payload_sha256, status="processed", received_at=now,
        ).on_conflict_do_nothing(index_elements=[
            WebhookEvent.platform, WebhookEvent.tenant_id,
            WebhookEvent.store_id, WebhookEvent.event_id,
        ]).returning(WebhookEvent.event_id)).scalar_one_or_none()
        if inserted is None:
            existing = session.get(WebhookEvent, ("mock-shop", tenant_id, internal_store_id, event_id))
            if existing.payload_sha256 != payload_sha256:
                raise WebhookEventConflict("Event id was already used for a different payload")
            state = session.get(PlatformOrderState, ("mock-shop", tenant_id, internal_store_id, order_id))
            result = _row(state) if state else _row(existing)
            result["store_id"] = store_id
            return result, False

        session.execute(pg_insert(PlatformOrderState).values(
            platform="mock-shop", tenant_id=tenant_id, store_id=internal_store_id,
            order_id=order_id, customer_id=customer_id,
            platform_status=platform_status, source_event_id=event_id,
            occurred_at=occurred, updated_at=now,
        ).on_conflict_do_update(
            index_elements=[PlatformOrderState.platform, PlatformOrderState.tenant_id,
                            PlatformOrderState.store_id, PlatformOrderState.order_id],
            set_={"customer_id": customer_id, "platform_status": platform_status,
                  "source_event_id": event_id, "occurred_at": occurred, "updated_at": now},
            where=occurred >= PlatformOrderState.occurred_at,
        ))
        state = session.get(PlatformOrderState, ("mock-shop", tenant_id, internal_store_id, order_id))
        result = _row(state)
        result["store_id"] = store_id
        return result, True


def fetch_platform_order_state(order_id: str, tenant_id: str, store_id: str) -> dict[str, Any] | None:
    with get_session_factory()() as session:
        internal_store_id = _internal_store_id(session, tenant_id, store_id)
        if internal_store_id is None:
            return None
        state = session.get(PlatformOrderState, ("mock-shop", tenant_id, internal_store_id, order_id))
        if state is None:
            return None
        result = _row(state)
        result["store_id"] = store_id
        return result


def fetch_webhook_event(event_id: str, tenant_id: str, store_id: str) -> dict[str, Any] | None:
    with get_session_factory()() as session:
        internal_store_id = _internal_store_id(session, tenant_id, store_id)
        if internal_store_id is None:
            return None
        event = session.get(WebhookEvent, ("mock-shop", tenant_id, internal_store_id, event_id))
        if event is None:
            return None
        result = _row(event)
        result["store_id"] = store_id
        return result


def _ticket_scope_condition(identity: Any):
    role = {"requester": "customer"}.get(identity.role, identity.role)
    if role == "customer" and identity.customer_id:
        return SupportTicket.customer_id == identity.customer_id
    if role == "service":
        return select(ServiceCustomerGrant.customer_id).where(
            ServiceCustomerGrant.tenant_id == SupportTicket.tenant_id,
            ServiceCustomerGrant.service_user_id == identity.user_id,
            ServiceCustomerGrant.customer_id == SupportTicket.customer_id,
            ServiceCustomerGrant.is_active.is_(True),
        ).exists()
    if role == "approver":
        return select(ApprovalTask.task_id).where(
            ApprovalTask.tenant_id == SupportTicket.tenant_id,
            ApprovalTask.thread_id == SupportTicket.thread_id,
            ApprovalTask.approver_id == identity.user_id,
            ApprovalTask.status.in_(("pending", "approved", "approved_demo", "rejected")),
        ).exists()
    return None


def create_support_ticket(
    identity: Any, *, subject: str, first_message: str | None = None,
    customer_id: str | None = None,
) -> dict[str, Any]:
    role = {"requester": "customer"}.get(identity.role, identity.role)
    if role == "customer":
        if customer_id not in (None, identity.customer_id) or not identity.customer_id:
            raise PermissionError("Customer can only create a ticket for themselves")
        resolved_customer = identity.customer_id
    elif role == "service" and customer_id:
        resolved_customer = customer_id
    else:
        raise PermissionError("This role cannot create support tickets")
    now = _now()
    ticket = SupportTicket(
        ticket_id=uuid4().hex, tenant_id=identity.tenant_id,
        customer_id=resolved_customer, order_source="internal", subject=subject,
        status="open", priority="normal", created_at=now, updated_at=now,
    )
    with get_session_factory()() as session, session.begin():
        membership = session.scalar(select(TenantMembership).where(
            TenantMembership.tenant_id == identity.tenant_id,
            TenantMembership.user_id == identity.user_id,
            TenantMembership.role == role,
            TenantMembership.is_active.is_(True),
        ))
        customer = session.scalar(select(Customer).where(
            Customer.tenant_id == identity.tenant_id,
            Customer.customer_id == resolved_customer,
            Customer.is_active.is_(True),
        ))
        if membership is None:
            raise PermissionError("Active tenant membership required")
        if customer is None:
            raise LookupError("Customer not found")
        if role == "service" and session.scalar(select(ServiceCustomerGrant).where(
            ServiceCustomerGrant.tenant_id == identity.tenant_id,
            ServiceCustomerGrant.service_user_id == identity.user_id,
            ServiceCustomerGrant.customer_id == resolved_customer,
            ServiceCustomerGrant.is_active.is_(True),
        )) is None:
            raise PermissionError("Customer access grant required")
        session.add(ticket)
        if first_message:
            session.add(TicketMessage(
                message_id=uuid4().hex, tenant_id=identity.tenant_id,
                ticket_id=ticket.ticket_id, sender_id=identity.user_id,
                sender_role=role, content=first_message, created_at=now,
            ))
        session.flush()
        return _row(ticket)


def list_support_tickets(
    identity: Any, *, status: str | None = None, limit: int = 50
) -> list[dict[str, Any]]:
    scope = _ticket_scope_condition(identity)
    if scope is None:
        raise PermissionError("This role cannot list support tickets")
    statement = select(SupportTicket).where(
        SupportTicket.tenant_id == identity.tenant_id, scope
    )
    if status:
        statement = statement.where(SupportTicket.status == status)
    statement = statement.order_by(SupportTicket.updated_at.desc()).limit(max(1, min(limit, 100)))
    with get_session_factory()() as session:
        return [_row(item) for item in session.scalars(statement).all()]


def fetch_support_ticket(ticket_id: str, identity: Any) -> dict[str, Any] | None:
    scope = _ticket_scope_condition(identity)
    if scope is None:
        return None
    with get_session_factory()() as session:
        ticket = session.scalar(select(SupportTicket).where(
            SupportTicket.tenant_id == identity.tenant_id,
            SupportTicket.ticket_id == ticket_id, scope,
        ))
        if ticket is None:
            return None
        result = _row(ticket)
        result["messages"] = [
            _row(message) for message in session.scalars(select(TicketMessage).where(
                TicketMessage.tenant_id == identity.tenant_id,
                TicketMessage.ticket_id == ticket_id,
            ).order_by(TicketMessage.created_at, TicketMessage.message_id)).all()
        ]
        return result


def ticket_metrics(identity: Any, *, now: datetime | None = None) -> dict[str, Any]:
    """PostgreSQL counterpart of ``db.ticket_metrics`` — same scope, same definitions."""
    scope = _ticket_scope_condition(identity)
    if scope is None:
        raise PermissionError("This role cannot list support tickets")

    def _first_message_at(*roles: str):
        return (
            select(func.min(TicketMessage.created_at))
            .where(
                TicketMessage.tenant_id == SupportTicket.tenant_id,
                TicketMessage.ticket_id == SupportTicket.ticket_id,
                TicketMessage.sender_role.in_(roles),
            )
            .correlate(SupportTicket)
            .scalar_subquery()
        )

    statement = select(
        SupportTicket.ticket_id,
        SupportTicket.status,
        SupportTicket.created_at,
        _first_message_at("customer"),
        _first_message_at("service", "agent"),
    ).where(SupportTicket.tenant_id == identity.tenant_id, scope)

    rows: list[dict[str, Any]] = []
    with get_session_factory()() as session:
        for ticket_id, status, created_at, first_customer, first_response in session.execute(
            statement
        ).all():
            rows.append({
                "ticket_id": ticket_id,
                "status": status,
                "created_at": created_at.isoformat() if created_at else None,
                "first_customer_message_at": first_customer.isoformat() if first_customer else None,
                "first_response_at": first_response.isoformat() if first_response else None,
            })

    from support_agent.ticket_metrics import compute_ticket_metrics

    return compute_ticket_metrics(rows, now=now)


def ticket_run_links(ticket_id: str, identity: Any) -> dict[str, Any] | None:
    """PostgreSQL counterpart of ``db.ticket_run_links`` — same scope, same verdicts."""
    scope = _ticket_scope_condition(identity)
    if scope is None:
        return None
    with get_session_factory()() as session:
        visible = session.scalar(
            select(SupportTicket.ticket_id).where(
                SupportTicket.tenant_id == identity.tenant_id,
                SupportTicket.ticket_id == ticket_id,
                scope,
            )
        )
        if visible is None:
            return None
        statement = (
            select(
                TicketMessage.message_id,
                TicketMessage.sender_role,
                TicketMessage.run_id,
                TicketMessage.created_at.label("message_created_at"),
                AgentRun.run_id.label("resolved_run_id"),
                AgentRun.user_id.label("run_user_id"),
                AgentRun.trace_id.label("run_trace_id"),
                AgentRun.intent.label("run_intent"),
                AgentRun.status.label("run_status"),
                AgentRun.started_at.label("run_started_at"),
                AgentRun.finished_at.label("run_finished_at"),
            )
            .select_from(TicketMessage)
            .outerjoin(
                AgentRun,
                and_(
                    AgentRun.run_id == TicketMessage.run_id,
                    AgentRun.tenant_id == TicketMessage.tenant_id,
                ),
            )
            .where(
                TicketMessage.tenant_id == identity.tenant_id,
                TicketMessage.ticket_id == ticket_id,
            )
            .order_by(TicketMessage.created_at, TicketMessage.message_id)
        )
        rows = [
            {
                key: (value.isoformat() if isinstance(value, datetime) else value)
                for key, value in row.items()
            }
            for row in session.execute(statement).mappings().all()
        ]

    from support_agent.ticket_runs import summarize_ticket_runs

    return summarize_ticket_runs(
        rows, ticket_id=ticket_id, caller_user_id=identity.user_id
    )


def bind_support_ticket_thread(ticket_id: str, identity: Any, thread_id: str) -> bool:
    scope = _ticket_scope_condition(identity)
    if scope is None or identity.role not in {"customer", "requester", "service"}:
        return False
    with get_session_factory()() as session, session.begin():
        cursor = session.execute(update(SupportTicket).where(
            SupportTicket.tenant_id == identity.tenant_id,
            SupportTicket.ticket_id == ticket_id, scope,
            or_(SupportTicket.thread_id.is_(None), SupportTicket.thread_id == thread_id),
        ).values(thread_id=thread_id, updated_at=_now()))
        return cursor.rowcount == 1


def append_support_ticket_message(
    ticket_id: str, identity: Any, *, content: str, run_id: str | None = None
) -> bool:
    scope = _ticket_scope_condition(identity)
    role = {"requester": "customer"}.get(identity.role, identity.role)
    if scope is None or role not in {"customer", "service"}:
        return False
    now = _now()
    with get_session_factory()() as session, session.begin():
        ticket = session.scalar(select(SupportTicket).where(
            SupportTicket.tenant_id == identity.tenant_id,
            SupportTicket.ticket_id == ticket_id, scope,
        ).with_for_update())
        if ticket is None or ticket.status in {"resolved", "closed"}:
            return False
        session.add(TicketMessage(
            message_id=uuid4().hex, tenant_id=identity.tenant_id,
            ticket_id=ticket_id, sender_id=identity.user_id,
            sender_role=role, content=content, run_id=run_id, created_at=now,
        ))
        ticket.updated_at = now
        return True


def append_agent_ticket_message(
    ticket_id: str, tenant_id: str, *, content: str, thread_id: str, run_id: str
) -> bool:
    now = _now()
    with get_session_factory()() as session, session.begin():
        ticket = session.scalar(select(SupportTicket).where(
            SupportTicket.tenant_id == tenant_id,
            SupportTicket.ticket_id == ticket_id, SupportTicket.thread_id == thread_id,
        ).with_for_update())
        if ticket is None:
            return False
        session.add(TicketMessage(
            message_id=uuid4().hex, tenant_id=tenant_id, ticket_id=ticket_id,
            sender_role="agent", content=content, run_id=run_id, created_at=now,
        ))
        ticket.updated_at = now
        return True


def update_support_ticket_status(ticket_id: str, identity: Any, status: str) -> bool:
    transitions = {
        "open": {"in_progress", "waiting_customer", "waiting_approval", "resolved", "closed"},
        "in_progress": {"waiting_customer", "waiting_approval", "resolved", "closed"},
        "waiting_customer": {"in_progress", "resolved", "closed"},
        "waiting_approval": {"in_progress", "resolved", "closed"},
        "resolved": {"open"}, "closed": set(),
    }
    if identity.role != "service" or status not in transitions:
        return False
    scope = _ticket_scope_condition(identity)
    if scope is None:
        return False
    with get_session_factory()() as session, session.begin():
        ticket = session.scalar(select(SupportTicket).where(
            SupportTicket.tenant_id == identity.tenant_id,
            SupportTicket.ticket_id == ticket_id, scope,
        ).with_for_update())
        if ticket is None or status not in transitions.get(ticket.status, set()):
            return False
        ticket.status = status
        ticket.updated_at = _now()
        return True


def set_agent_support_ticket_status(
    ticket_id: str, tenant_id: str, thread_id: str, status: str
) -> bool:
    """Trusted graph/approval callback; caller already validated identity and thread."""
    if status not in {"waiting_approval", "in_progress"}:
        raise ValueError("invalid agent Ticket status")
    with get_session_factory()() as session, session.begin():
        cursor = session.execute(update(SupportTicket).where(
            SupportTicket.tenant_id == tenant_id,
            SupportTicket.ticket_id == ticket_id,
            SupportTicket.thread_id == thread_id,
            SupportTicket.status.in_(("open", "in_progress", "waiting_approval")),
        ).values(status=status, updated_at=_now()))
        return cursor.rowcount == 1
