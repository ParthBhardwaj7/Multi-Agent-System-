"""add tool_audit_logs and advanced memory columns

Revision ID: f3a8b2c1d0e5
Revises: e2d9d763748e
Create Date: 2026-11-05 07:19:00.000000

Adds:
- tool_audit_logs table for enterprise tool execution auditability
- memories.content_hash, memories.expires_at, memories.is_deleted,
  memories.access_count, memories.last_accessed_at for advanced memory management
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f3a8b2c1d0e5"
down_revision: str | None = "e2d9d763748e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JsonType = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    # 1. Update memories table
    op.add_column("memories", sa.Column("content_hash", sa.String(length=64), nullable=True))
    op.create_index("ix_memories_content_hash", "memories", ["content_hash"], unique=False)
    op.add_column("memories", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "memories",
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "memories",
        sa.Column("access_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "memories",
        sa.Column("last_accessed_at", sa.DateTime(timezone=True), nullable=True),
    )

    # 2. Create tool_audit_logs table
    op.create_table(
        "tool_audit_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("tool_name", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("input_payload", JsonType, nullable=False),
        sa.Column("output_payload", JsonType, nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_tool_audit_logs_tool_created",
        "tool_audit_logs",
        ["tool_name", "created_at"],
        unique=False,
    )
    op.create_index("ix_tool_audit_logs_tool_name", "tool_audit_logs", ["tool_name"], unique=False)
    op.create_index(
        "ix_tool_audit_logs_conversation_id", "tool_audit_logs", ["conversation_id"], unique=False
    )
    op.create_index("ix_tool_audit_logs_user_id", "tool_audit_logs", ["user_id"], unique=False)
    op.create_index(
        "ix_tool_audit_logs_idempotency_key", "tool_audit_logs", ["idempotency_key"], unique=False
    )


def downgrade() -> None:
    op.drop_table("tool_audit_logs")
    op.drop_index("ix_memories_content_hash", table_name="memories")
    op.drop_column("memories", "last_accessed_at")
    op.drop_column("memories", "access_count")
    op.drop_column("memories", "is_deleted")
    op.drop_column("memories", "expires_at")
    op.drop_column("memories", "content_hash")
