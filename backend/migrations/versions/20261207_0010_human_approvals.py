"""Add immutable human approval persistence."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0010"
down_revision: str | Sequence[str] | None = "20261207_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APPROVAL_STATUSES = (
    "pending",
    "approved",
    "rejected",
    "expired",
    "cancelled",
    "executed",
    "failed",
)


def upgrade() -> None:
    op.create_table(
        "approval_requests",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("display_id", sa.String(length=20), nullable=False),
        sa.Column("workflow_id", sa.String(length=36), nullable=True),
        sa.Column("tool_execution_id", sa.String(length=36), nullable=True),
        sa.Column("action_type", sa.String(length=80), nullable=False),
        sa.Column("action_description", sa.String(length=255), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("sanitized_payload", sa.JSON(), nullable=False),
        sa.Column("requester_user_id", sa.String(length=36), nullable=True),
        sa.Column("requester_name", sa.String(length=120), nullable=False),
        sa.Column("risk_level", sa.String(length=20), nullable=False),
        sa.Column("requires_separation", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decision_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("decision_by_name", sa.String(length=120), nullable=True),
        sa.Column("decision_comment", sa.String(length=1000), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_code", sa.String(length=100), nullable=True),
        sa.Column("failure_detail", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            f"status IN {APPROVAL_STATUSES}",
            name="ck_approval_requests_status",
        ),
        sa.ForeignKeyConstraint(
            ["decision_by_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["requester_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["tool_execution_id"],
            ["tool_executions.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["workflow_id"],
            ["agent_executions.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("display_id"),
        sa.UniqueConstraint(
            "tool_execution_id",
            name="uq_approval_requests_tool_execution",
        ),
    )
    for column in (
        "display_id",
        "workflow_id",
        "tool_execution_id",
        "action_type",
        "requester_user_id",
        "risk_level",
        "status",
        "expires_at",
        "created_at",
    ):
        op.create_index(
            op.f(f"ix_approval_requests_{column}"),
            "approval_requests",
            [column],
        )

    op.create_table(
        "approval_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("approval_id", sa.String(length=36), nullable=False),
        sa.Column("event_type", sa.String(length=30), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("actor_name", sa.String(length=120), nullable=False),
        sa.Column("detail", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["approval_id"],
            ["approval_requests.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("approval_id", "event_type", "created_at"):
        op.create_index(
            op.f(f"ix_approval_events_{column}"),
            "approval_events",
            [column],
        )


def downgrade() -> None:
    for column in ("created_at", "event_type", "approval_id"):
        op.drop_index(
            op.f(f"ix_approval_events_{column}"),
            table_name="approval_events",
        )
    op.drop_table("approval_events")
    for column in (
        "created_at",
        "expires_at",
        "status",
        "risk_level",
        "requester_user_id",
        "action_type",
        "tool_execution_id",
        "workflow_id",
        "display_id",
    ):
        op.drop_index(
            op.f(f"ix_approval_requests_{column}"),
            table_name="approval_requests",
        )
    op.drop_table("approval_requests")
