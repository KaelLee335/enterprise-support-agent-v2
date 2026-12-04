"""track approval comments and graph resume attempts

Revision ID: d91f34b8c2a1
Revises: c7d4129a5ef0
Create Date: 2026-11-30
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "d91f34b8c2a1"
down_revision: Union[str, None] = "c7d4129a5ef0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("approval_tasks") as batch:
        batch.add_column(sa.Column("resume_status", sa.String(20), server_default="not_started", nullable=False))
        batch.add_column(sa.Column("resume_attempts", sa.Integer(), server_default="0", nullable=False))
        batch.add_column(sa.Column("resume_error_type", sa.String(120), nullable=True))
        batch.create_check_constraint("ck_approval_resume_status", "resume_status IN ('not_started','recorded','running','failed','completed')")
    op.create_table(
        "approval_resume_attempts",
        sa.Column("attempt_id", sa.String(100), primary_key=True),
        sa.Column("tenant_id", sa.String(80), nullable=False),
        sa.Column("task_id", sa.String(100), nullable=False),
        sa.Column("actor_id", sa.String(100), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error_type", sa.String(120), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('running','failed','completed')", name="ck_approval_resume_attempt_status"),
        sa.ForeignKeyConstraint(["tenant_id", "task_id"], ["approval_tasks.tenant_id", "approval_tasks.task_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id", "actor_id"], ["tenant_memberships.tenant_id", "tenant_memberships.user_id"]),
    )
    op.create_index("ix_approval_resume_task_started", "approval_resume_attempts", ["tenant_id", "task_id", "started_at"])


def downgrade() -> None:
    op.drop_index("ix_approval_resume_task_started", table_name="approval_resume_attempts")
    op.drop_table("approval_resume_attempts")
    with op.batch_alter_table("approval_tasks") as batch:
        batch.drop_constraint("ck_approval_resume_status", type_="check")
        batch.drop_column("resume_error_type")
        batch.drop_column("resume_attempts")
        batch.drop_column("resume_status")
