"""Add Thread/Run correlation to the existing ticket tables.

Revision ID: e4c281a8d2f0
Revises: d91f34b8c2a1
"""

from alembic import op
import sqlalchemy as sa


revision = "e4c281a8d2f0"
down_revision = "d91f34b8c2a1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "support_tickets",
        sa.Column("order_source", sa.String(length=40), server_default="internal", nullable=False),
    )
    op.add_column("support_tickets", sa.Column("thread_id", sa.String(length=160), nullable=True))
    op.create_index(
        "uq_tickets_tenant_thread",
        "support_tickets",
        ["tenant_id", "thread_id"],
        unique=True,
        postgresql_where=sa.text("thread_id IS NOT NULL"),
        sqlite_where=sa.text("thread_id IS NOT NULL"),
    )
    op.add_column("ticket_messages", sa.Column("run_id", sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column("ticket_messages", "run_id")
    op.drop_index("uq_tickets_tenant_thread", table_name="support_tickets")
    op.drop_column("support_tickets", "thread_id")
    op.drop_column("support_tickets", "order_source")
