"""add isolated Embedding experiment namespaces

Revision ID: c7d4129a5ef0
Revises: a82051f36e91
Create Date: 2026-11-29
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "c7d4129a5ef0"
down_revision: Union[str, None] = "a82051f36e91"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index(
        "uq_knowledge_document_active_source_model", table_name="knowledge_documents"
    )
    with op.batch_alter_table("knowledge_documents") as batch:
        batch.add_column(
            sa.Column("experiment_id", sa.String(120), server_default="default", nullable=False)
        )
        batch.drop_constraint("uq_knowledge_document_revision", type_="unique")
        batch.create_unique_constraint(
            "uq_knowledge_document_revision",
            [
                "scope_key", "experiment_id", "source_id", "content_sha256",
                "embedding_model", "chunker_version",
            ],
        )
    op.create_index(
        "uq_knowledge_document_active_source_model",
        "knowledge_documents",
        ["scope_key", "experiment_id", "source_id", "embedding_model"],
        unique=True,
        postgresql_where=sa.text("is_active"),
        sqlite_where=sa.text("is_active"),
    )

    with op.batch_alter_table("knowledge_chunks") as batch:
        batch.add_column(sa.Column("experiment_id", sa.String(120), nullable=True))
        batch.add_column(sa.Column("embedding_model", sa.String(160), nullable=True))
        batch.add_column(sa.Column("embedding_dimension", sa.Integer(), nullable=True))
    bind = op.get_bind()
    bind.execute(
        sa.text(
            "UPDATE knowledge_chunks SET "
            "experiment_id=(SELECT experiment_id FROM knowledge_documents "
            "WHERE knowledge_documents.document_id=knowledge_chunks.document_id), "
            "embedding_model=(SELECT embedding_model FROM knowledge_documents "
            "WHERE knowledge_documents.document_id=knowledge_chunks.document_id), "
            "embedding_dimension=(SELECT embedding_dimension FROM knowledge_documents "
            "WHERE knowledge_documents.document_id=knowledge_chunks.document_id)"
        )
    )
    with op.batch_alter_table("knowledge_chunks") as batch:
        batch.alter_column("experiment_id", existing_type=sa.String(120), nullable=False)
        batch.alter_column("embedding_model", existing_type=sa.String(160), nullable=False)
        batch.alter_column("embedding_dimension", existing_type=sa.Integer(), nullable=False)


def downgrade() -> None:
    bind = op.get_bind()
    non_default = bind.execute(
        sa.text(
            "SELECT COUNT(*) FROM knowledge_documents "
            "WHERE experiment_id <> 'default'"
        )
    ).scalar_one()
    if non_default:
        raise RuntimeError(
            "Cannot downgrade: experiment-specific policy vectors exist; export/preserve them first."
        )
    with op.batch_alter_table("knowledge_chunks") as batch:
        batch.drop_column("embedding_dimension")
        batch.drop_column("embedding_model")
        batch.drop_column("experiment_id")
    op.drop_index(
        "uq_knowledge_document_active_source_model", table_name="knowledge_documents"
    )
    with op.batch_alter_table("knowledge_documents") as batch:
        batch.drop_constraint("uq_knowledge_document_revision", type_="unique")
        batch.drop_column("experiment_id")
        batch.create_unique_constraint(
            "uq_knowledge_document_revision",
            ["scope_key", "source_id", "content_sha256", "embedding_model", "chunker_version"],
        )
    op.create_index(
        "uq_knowledge_document_active_source_model",
        "knowledge_documents",
        ["scope_key", "source_id", "embedding_model"],
        unique=True,
        postgresql_where=sa.text("is_active"),
        sqlite_where=sa.text("is_active"),
    )
