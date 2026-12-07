"""Add explicit memory preferences and observable retention cleanup."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0012"
down_revision: str | Sequence[str] | None = "20261207_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_memory_preferences",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("preference_key", sa.String(length=80), nullable=False),
        sa.Column("preference_value", sa.String(length=500), nullable=False),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "preference_key",
            name="uq_user_memory_preferences_user_key",
        ),
    )
    for column in ("user_id", "preference_key", "updated_at"):
        op.create_index(
            op.f(f"ix_user_memory_preferences_{column}"),
            "user_memory_preferences",
            [column],
        )

    op.create_table(
        "memory_cleanup_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("requested_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("dry_run", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("counts", sa.JSON(), nullable=False),
        sa.Column("error_detail", sa.String(length=500), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("requested_by_user_id", "status", "started_at"):
        op.create_index(
            op.f(f"ix_memory_cleanup_runs_{column}"),
            "memory_cleanup_runs",
            [column],
        )

    op.create_index(
        op.f("ix_conversation_summaries_created_at"),
        "conversation_summaries",
        ["created_at"],
    )
    op.create_index(
        op.f("ix_agent_checkpoints_created_at"),
        "agent_checkpoints",
        ["created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_agent_checkpoints_created_at"),
        table_name="agent_checkpoints",
    )
    op.drop_index(
        op.f("ix_conversation_summaries_created_at"),
        table_name="conversation_summaries",
    )
    for column in ("started_at", "status", "requested_by_user_id"):
        op.drop_index(
            op.f(f"ix_memory_cleanup_runs_{column}"),
            table_name="memory_cleanup_runs",
        )
    op.drop_table("memory_cleanup_runs")
    for column in ("updated_at", "preference_key", "user_id"):
        op.drop_index(
            op.f(f"ix_user_memory_preferences_{column}"),
            table_name="user_memory_preferences",
        )
    op.drop_table("user_memory_preferences")
