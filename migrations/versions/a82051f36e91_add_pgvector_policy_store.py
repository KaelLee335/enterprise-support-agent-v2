"""add versioned policy documents and pgvector chunks

Revision ID: a82051f36e91
Revises: f99b3eb5dc6d
Create Date: 2026-11-29
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

revision: str = "a82051f36e91"
down_revision: Union[str, None] = "f99b3eb5dc6d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "knowledge_documents",
        sa.Column("document_id", sa.String(100), primary_key=True),
        sa.Column("tenant_id", sa.String(80), sa.ForeignKey("tenants.tenant_id"), nullable=True),
        sa.Column("scope_key", sa.String(100), nullable=False),
        sa.Column("source_id", sa.String(80), nullable=False),
        sa.Column("source_version", sa.String(40), nullable=False),
        sa.Column("source_file", sa.String(240), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("embedding_model", sa.String(160), nullable=False),
        sa.Column("embedding_dimension", sa.Integer(), nullable=False),
        sa.Column("chunker_version", sa.String(80), nullable=False),
        sa.Column("chunk_size", sa.Integer(), nullable=False),
        sa.Column("chunk_overlap", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("metadata_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "(tenant_id IS NULL AND scope_key = 'public') OR "
            "(tenant_id IS NOT NULL AND scope_key = 'tenant:' || tenant_id)",
            name="ck_knowledge_document_scope",
        ),
        sa.UniqueConstraint(
            "scope_key", "source_id", "content_sha256", "embedding_model", "chunker_version",
            name="uq_knowledge_document_revision",
        ),
    )
    op.create_index(
        "uq_knowledge_document_active_source_model",
        "knowledge_documents",
        ["scope_key", "source_id", "embedding_model"],
        unique=True,
        postgresql_where=sa.text("is_active"),
        sqlite_where=sa.text("is_active"),
    )
    op.create_table(
        "knowledge_chunks",
        sa.Column("chunk_id", sa.String(140), primary_key=True),
        sa.Column("document_id", sa.String(100), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("chunk_sha256", sa.String(64), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(1024), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["knowledge_documents.document_id"], ondelete="CASCADE"),
        sa.UniqueConstraint("document_id", "chunk_index", name="uq_knowledge_chunk_position"),
        sa.UniqueConstraint("document_id", "chunk_sha256", name="uq_knowledge_chunk_hash"),
    )
    op.create_index("ix_knowledge_chunks_document", "knowledge_chunks", ["document_id", "chunk_index"])


def downgrade() -> None:
    op.drop_index("ix_knowledge_chunks_document", table_name="knowledge_chunks")
    op.drop_table("knowledge_chunks")
    op.drop_index("uq_knowledge_document_active_source_model", table_name="knowledge_documents")
    op.drop_table("knowledge_documents")
