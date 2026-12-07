"""Add durable reports and model latency measurements."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0013"
down_revision: str | Sequence[str] | None = "20261207_0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "model_traces",
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "model_traces",
        sa.Column("duration_ms", sa.Float(), nullable=True),
    )
    op.create_index(
        op.f("ix_model_traces_created_at"),
        "model_traces",
        ["created_at"],
    )
    op.create_index(
        op.f("ix_model_traces_model"),
        "model_traces",
        ["model"],
    )

    op.create_table(
        "reports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("display_id", sa.String(length=20), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), nullable=True),
        sa.Column("workflow_id", sa.String(length=36), nullable=True),
        sa.Column("report_type", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("current_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["workflow_id"],
            ["agent_executions.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("display_id"),
    )
    for column in (
        "display_id",
        "owner_user_id",
        "workflow_id",
        "report_type",
        "status",
        "created_at",
        "updated_at",
    ):
        op.create_index(op.f(f"ix_reports_{column}"), "reports", [column])

    op.create_table(
        "report_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("report_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("source_state_version", sa.Integer(), nullable=True),
        sa.Column("sections", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("quality", sa.JSON(), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["reports.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "report_id",
            "version",
            name="uq_report_versions_report_version",
        ),
    )
    op.create_index(
        op.f("ix_report_versions_report_id"),
        "report_versions",
        ["report_id"],
    )
    op.create_index(
        op.f("ix_report_versions_created_at"),
        "report_versions",
        ["created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_report_versions_created_at"),
        table_name="report_versions",
    )
    op.drop_index(
        op.f("ix_report_versions_report_id"),
        table_name="report_versions",
    )
    op.drop_table("report_versions")
    for column in (
        "updated_at",
        "created_at",
        "status",
        "report_type",
        "workflow_id",
        "owner_user_id",
        "display_id",
    ):
        op.drop_index(op.f(f"ix_reports_{column}"), table_name="reports")
    op.drop_table("reports")
    op.drop_index(op.f("ix_model_traces_model"), table_name="model_traces")
    op.drop_index(op.f("ix_model_traces_created_at"), table_name="model_traces")
    op.drop_column("model_traces", "duration_ms")
    op.drop_column("model_traces", "completed_at")
