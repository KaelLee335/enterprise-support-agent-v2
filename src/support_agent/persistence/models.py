"""SQLAlchemy 2.x domain schema for the V2.5 business database.

Tables are tenant-scoped. SQLite and Chroma remain the active V2.1 stores until
the repository/API migration is completed and accepted.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
    true,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.ext.compiler import compiles
from pgvector.sqlalchemy import Vector


class Base(DeclarativeBase):
    pass


# SQLite is used by the model/repository unit tests, while this column is only
# persisted as a pgvector in PostgreSQL. Compile it as JSON for SQLite fixtures.
@compiles(Vector, "sqlite")
def _compile_vector_for_sqlite(_type, _compiler, **_kw):
    return "JSON"


class Tenant(Base):
    __tablename__ = "tenants"

    tenant_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TenantMembership(Base):
    __tablename__ = "tenant_memberships"
    __table_args__ = (
        CheckConstraint(
            "role IN ('customer','service','approver','admin')", name="ck_membership_role"
        ),
        CheckConstraint(
            "(role = 'customer' AND customer_id IS NOT NULL) OR "
            "(role <> 'customer' AND customer_id IS NULL)",
            name="ck_membership_customer_binding",
        ),
        ForeignKeyConstraint(["tenant_id"], ["tenants.tenant_id"]),
        ForeignKeyConstraint(["user_id"], ["users.user_id"]),
        ForeignKeyConstraint(
            ["tenant_id", "customer_id"], ["customers.tenant_id", "customers.customer_id"]
        ),
        Index("ix_memberships_tenant_role_active", "tenant_id", "role", "is_active"),
    )

    tenant_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    customer_id: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ServiceCustomerGrant(Base):
    __tablename__ = "service_customer_grants"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "service_user_id"],
            ["tenant_memberships.tenant_id", "tenant_memberships.user_id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "customer_id"], ["customers.tenant_id", "customers.customer_id"]
        ),
        CheckConstraint("is_active IN (true, false)", name="ck_service_grant_active"),
        Index("ix_service_grants_actor_customer", "tenant_id", "service_user_id", "is_active"),
    )

    tenant_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    service_user_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    granted_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Customer(Base):
    __tablename__ = "customers"

    tenant_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("tenants.tenant_id"), primary_key=True
    )
    customer_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Store(Base):
    __tablename__ = "stores"
    __table_args__ = (UniqueConstraint("tenant_id", "platform", "external_store_id"),)

    tenant_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("tenants.tenant_id"), primary_key=True
    )
    store_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    platform: Mapped[str] = mapped_column(String(40), nullable=False)
    external_store_id: Mapped[str] = mapped_column(String(160), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "customer_id"], ["customers.tenant_id", "customers.customer_id"]),
        ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.store_id"]),
        CheckConstraint("quantity > 0", name="ck_order_quantity_positive"),
        Index("ix_orders_scope_customer_created", "tenant_id", "customer_id", "created_at"),
    )

    tenant_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    store_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    order_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(100), nullable=False)
    platform: Mapped[str] = mapped_column(String(40), nullable=False)
    product: Mapped[str] = mapped_column(String(300), nullable=False)
    product_type: Mapped[str | None] = mapped_column(String(100))
    is_customized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    amount_minor: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    issue_description: Mapped[str | None] = mapped_column(Text)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    feedback_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refund_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refund_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "store_id", "order_id"],
            ["orders.tenant_id", "orders.store_id", "orders.order_id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("quantity > 0", name="ck_order_item_quantity_positive"),
    )

    item_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), nullable=False)
    store_id: Mapped[str] = mapped_column(String(100), nullable=False)
    order_id: Mapped[str] = mapped_column(String(120), nullable=False)
    product_code: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_amount_minor: Mapped[int | None] = mapped_column(BigInteger)


class SupportTicket(Base):
    __tablename__ = "support_tickets"
    __table_args__ = (
        UniqueConstraint("tenant_id", "ticket_id", name="uq_ticket_tenant_id"),
        ForeignKeyConstraint(["tenant_id", "customer_id"], ["customers.tenant_id", "customers.customer_id"]),
        ForeignKeyConstraint(
            ["tenant_id", "store_id", "order_id"],
            ["orders.tenant_id", "orders.store_id", "orders.order_id"],
        ),
        Index("ix_tickets_tenant_status_updated", "tenant_id", "status", "updated_at"),
        Index("ix_tickets_customer_created", "tenant_id", "customer_id", "created_at"),
        Index(
            "uq_tickets_tenant_thread",
            "tenant_id",
            "thread_id",
            unique=True,
            postgresql_where=text("thread_id IS NOT NULL"),
            sqlite_where=text("thread_id IS NOT NULL"),
        ),
    )

    ticket_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), ForeignKey("tenants.tenant_id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(String(100), nullable=False)
    store_id: Mapped[str | None] = mapped_column(String(100))
    order_id: Mapped[str | None] = mapped_column(String(120))
    order_source: Mapped[str] = mapped_column(
        String(40), nullable=False, default="internal", server_default="internal"
    )
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="open")
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="normal")
    thread_id: Mapped[str | None] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class TicketMessage(Base):
    __tablename__ = "ticket_messages"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "ticket_id"], ["support_tickets.tenant_id", "support_tickets.ticket_id"], ondelete="CASCADE"),
        Index("ix_ticket_messages_ticket_created", "tenant_id", "ticket_id", "created_at"),
    )

    message_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), nullable=False)
    ticket_id: Mapped[str] = mapped_column(String(100), nullable=False)
    sender_id: Mapped[str | None] = mapped_column(String(100))
    sender_role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    run_id: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ApprovalTask(Base):
    __tablename__ = "approval_tasks"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "customer_id"], ["customers.tenant_id", "customers.customer_id"]),
        ForeignKeyConstraint(["tenant_id", "requester_id"], ["tenant_memberships.tenant_id", "tenant_memberships.user_id"]),
        ForeignKeyConstraint(["tenant_id", "actor_id"], ["tenant_memberships.tenant_id", "tenant_memberships.user_id"]),
        ForeignKeyConstraint(["tenant_id", "approver_id"], ["tenant_memberships.tenant_id", "tenant_memberships.user_id"]),
        ForeignKeyConstraint(["tenant_id", "decision_by"], ["tenant_memberships.tenant_id", "tenant_memberships.user_id"]),
        ForeignKeyConstraint(
            ["tenant_id", "store_id", "order_id"],
            ["orders.tenant_id", "orders.store_id", "orders.order_id"],
        ),
        UniqueConstraint("tenant_id", "task_id", name="uq_approval_tenant_task"),
        ForeignKeyConstraint(["tenant_id", "ticket_id"], ["support_tickets.tenant_id", "support_tickets.ticket_id"]),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_approval_idempotency"),
        CheckConstraint("status IN ('pending','approved','rejected','cancelled')", name="ck_approval_status"),
        CheckConstraint("resume_status IN ('not_started','recorded','running','failed','completed')", name="ck_approval_resume_status"),
        CheckConstraint("source IN ('sqlite','mock-shop')", name="ck_approval_source"),
        CheckConstraint("requester_id <> approver_id AND actor_id <> approver_id", name="ck_approval_no_self_approval"),
        Index("ix_approvals_assignee_status", "tenant_id", "approver_id", "status", "created_at"),
    )

    task_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), ForeignKey("tenants.tenant_id"), nullable=False)
    ticket_id: Mapped[str | None] = mapped_column(String(100))
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="sqlite", server_default="sqlite")
    store_id: Mapped[str | None] = mapped_column(String(100))
    order_id: Mapped[str | None] = mapped_column(String(120))
    customer_id: Mapped[str] = mapped_column(String(100), nullable=False)
    requester_id: Mapped[str] = mapped_column(String(100), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(100), nullable=False)
    approver_id: Mapped[str] = mapped_column(String(100), nullable=False)
    thread_id: Mapped[str | None] = mapped_column(String(160), unique=True)
    action_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    decision: Mapped[str | None] = mapped_column(String(20))
    decision_by: Mapped[str | None] = mapped_column(String(100))
    decision_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resume_status: Mapped[str] = mapped_column(String(20), nullable=False, default="not_started", server_default="not_started")
    resume_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    resume_error_type: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ApprovalTaskEvent(Base):
    __tablename__ = "approval_task_events"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "task_id"], ["approval_tasks.tenant_id", "approval_tasks.task_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["tenant_id", "actor_id"], ["tenant_memberships.tenant_id", "tenant_memberships.user_id"]),
        Index("ix_approval_events_task_created", "tenant_id", "task_id", "created_at"),
    )

    event_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), nullable=False)
    task_id: Mapped[str] = mapped_column(String(100), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(100), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class ApprovalResumeAttempt(Base):
    __tablename__ = "approval_resume_attempts"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "task_id"], ["approval_tasks.tenant_id", "approval_tasks.task_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["tenant_id", "actor_id"], ["tenant_memberships.tenant_id", "tenant_memberships.user_id"]),
        Index("ix_approval_resume_task_started", "tenant_id", "task_id", "started_at"),
        CheckConstraint("status IN ('running','failed','completed')", name="ck_approval_resume_attempt_status"),
    )

    attempt_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), nullable=False)
    task_id: Mapped[str] = mapped_column(String(100), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    error_type: Mapped[str | None] = mapped_column(String(120))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AftersaleRequest(Base):
    __tablename__ = "aftersale_requests"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "user_id"], ["tenant_memberships.tenant_id", "tenant_memberships.user_id"]),
        ForeignKeyConstraint(["tenant_id", "actor_id"], ["tenant_memberships.tenant_id", "tenant_memberships.user_id"]),
        ForeignKeyConstraint(["tenant_id", "customer_id"], ["customers.tenant_id", "customers.customer_id"]),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_aftersale_tenant_idempotency"),
        CheckConstraint("status IN ('submitting','pending_demo','failed')", name="ck_aftersale_status"),
        Index("ix_aftersale_scope", "tenant_id", "user_id", "order_id"),
    )

    request_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), ForeignKey("tenants.tenant_id"), nullable=False)
    user_id: Mapped[str] = mapped_column(String(100), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(100))
    customer_id: Mapped[str | None] = mapped_column(String(100))
    order_id: Mapped[str] = mapped_column(String(120), nullable=False)
    platform: Mapped[str] = mapped_column(String(40), nullable=False)
    platform_aftersale_id: Mapped[str | None] = mapped_column(String(160))
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="submitting")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class OrderCustomerOwnership(Base):
    __tablename__ = "order_customer_ownership"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "customer_id"], ["customers.tenant_id", "customers.customer_id"]),
        CheckConstraint("source IN ('sqlite','mock-shop')", name="ck_order_ownership_source"),
        Index("ix_order_ownership_customer_active", "tenant_id", "customer_id", "is_active"),
    )

    tenant_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    source: Mapped[str] = mapped_column(String(20), primary_key=True)
    store_id: Mapped[str] = mapped_column(String(100), primary_key=True, default="")
    order_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ActionRecord(Base):
    __tablename__ = "action_records"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "approval_task_id"], ["approval_tasks.tenant_id", "approval_tasks.task_id"]),
        ForeignKeyConstraint(["tenant_id", "actor_id"], ["tenant_memberships.tenant_id", "tenant_memberships.user_id"]),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_action_idempotency"),
        CheckConstraint("status IN ('requested','pending_approval','approved','rejected','executing','succeeded','failed','cancelled')", name="ck_action_status"),
        Index("ix_actions_tenant_status_created", "tenant_id", "status", "created_at"),
    )

    action_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), ForeignKey("tenants.tenant_id"), nullable=False)
    approval_task_id: Mapped[str | None] = mapped_column(String(100))
    actor_id: Mapped[str] = mapped_column(String(100), nullable=False)
    action_type: Mapped[str] = mapped_column(String(80), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    request_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    result_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class WebhookEvent(Base):
    __tablename__ = "webhook_events"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.store_id"]),
    )

    platform: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), ForeignKey("tenants.tenant_id"), primary_key=True)
    store_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(180), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    order_id: Mapped[str] = mapped_column(String(120), nullable=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PlatformOrderState(Base):
    __tablename__ = "platform_order_states"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "store_id", "order_id"],
            ["orders.tenant_id", "orders.store_id", "orders.order_id"],
        ),
    )

    platform: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    store_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    order_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(100), nullable=False)
    platform_status: Mapped[str] = mapped_column(String(80), nullable=False)
    source_event_id: Mapped[str] = mapped_column(String(180), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class AgentRun(Base):
    __tablename__ = "agent_runs"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "user_id"], ["tenant_memberships.tenant_id", "tenant_memberships.user_id"]),
        Index("ix_agent_runs_tenant_started", "tenant_id", "started_at"),
    )

    run_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), nullable=False)
    user_id: Mapped[str] = mapped_column(String(100), nullable=False)
    thread_id: Mapped[str | None] = mapped_column(String(160))
    trace_id: Mapped[str] = mapped_column(String(100), nullable=False)
    intent: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    error_type: Mapped[str | None] = mapped_column(String(100))
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class KnowledgeDocument(Base):
    """Immutable policy source revision and its embedding configuration."""

    __tablename__ = "knowledge_documents"
    __table_args__ = (
        UniqueConstraint(
            "scope_key", "experiment_id", "source_id", "content_sha256", "embedding_model", "chunker_version",
            name="uq_knowledge_document_revision",
        ),
        CheckConstraint(
            "(tenant_id IS NULL AND scope_key = 'public') OR "
            "(tenant_id IS NOT NULL AND scope_key = 'tenant:' || tenant_id)",
            name="ck_knowledge_document_scope",
        ),
        Index(
            "uq_knowledge_document_active_source_model",
            "scope_key", "experiment_id", "source_id", "embedding_model",
            unique=True,
            postgresql_where=text("is_active"),
            sqlite_where=text("is_active"),
        ),
    )

    document_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    tenant_id: Mapped[str | None] = mapped_column(String(80), ForeignKey("tenants.tenant_id"))
    scope_key: Mapped[str] = mapped_column(String(100), nullable=False)
    experiment_id: Mapped[str] = mapped_column(String(120), nullable=False, default="default", server_default="default")
    source_id: Mapped[str] = mapped_column(String(80), nullable=False)
    source_version: Mapped[str] = mapped_column(String(40), nullable=False)
    source_file: Mapped[str] = mapped_column(String(240), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(160), nullable=False)
    embedding_dimension: Mapped[int] = mapped_column(Integer, nullable=False)
    chunker_version: Mapped[str] = mapped_column(String(80), nullable=False)
    chunk_size: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_overlap: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class KnowledgeChunk(Base):
    """Policy text and vector; tenant access is always filtered through document."""

    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["document_id"], ["knowledge_documents.document_id"], ondelete="CASCADE"
        ),
        UniqueConstraint("document_id", "chunk_index", name="uq_knowledge_chunk_position"),
        UniqueConstraint("document_id", "chunk_sha256", name="uq_knowledge_chunk_hash"),
        Index("ix_knowledge_chunks_document", "document_id", "chunk_index"),
    )

    chunk_id: Mapped[str] = mapped_column(String(140), primary_key=True)
    document_id: Mapped[str] = mapped_column(String(100), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    experiment_id: Mapped[str] = mapped_column(String(120), nullable=False, default="default", server_default="default")
    embedding_model: Mapped[str] = mapped_column(String(160), nullable=False)
    embedding_dimension: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(1024), nullable=False)

