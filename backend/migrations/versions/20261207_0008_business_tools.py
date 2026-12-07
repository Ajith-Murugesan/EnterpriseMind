"""Add governed business tool persistence."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0008"
down_revision: str | Sequence[str] | None = "20261207_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tool_executions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workflow_id", sa.String(length=36), nullable=True),
        sa.Column("conversation_id", sa.String(length=36), nullable=True),
        sa.Column("caller_user_id", sa.String(length=36), nullable=True),
        sa.Column("tool_name", sa.String(length=100), nullable=False),
        sa.Column("tool_version", sa.String(length=30), nullable=False),
        sa.Column("side_effect", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("sanitized_arguments", sa.JSON(), nullable=False),
        sa.Column("sanitized_result", sa.JSON(), nullable=True),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("error_detail", sa.String(length=500), nullable=True),
        sa.Column("idempotency_key", sa.String(length=100), nullable=True),
        sa.Column("approval_required", sa.Boolean(), nullable=False),
        sa.Column("approved_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["caller_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "caller_user_id",
            "tool_name",
            "idempotency_key",
            name="uq_tool_executions_caller_tool_idempotency",
        ),
    )
    for column in ("workflow_id", "conversation_id", "caller_user_id", "tool_name", "status"):
        op.create_index(op.f(f"ix_tool_executions_{column}"), "tool_executions", [column])

    op.create_table(
        "support_tickets",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("ticket_number", sa.String(length=30), nullable=False),
        sa.Column("issue", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("customer_id", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("idempotency_key", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ticket_number"),
        sa.UniqueConstraint(
            "created_by_user_id",
            "idempotency_key",
            name="uq_support_tickets_creator_idempotency",
        ),
    )
    for column in ("ticket_number", "priority", "customer_id", "status"):
        op.create_index(op.f(f"ix_support_tickets_{column}"), "support_tickets", [column])

    op.create_table(
        "email_drafts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("customer_id", sa.String(length=30), nullable=False),
        sa.Column("recipient_reference", sa.String(length=100), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_email_drafts_customer_id"), "email_drafts", ["customer_id"])
    op.create_index(op.f("ix_email_drafts_status"), "email_drafts", ["status"])

    op.create_table(
        "email_draft_revisions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("draft_id", sa.String(length=36), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("grounding_references", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["draft_id"], ["email_drafts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "draft_id",
            "revision",
            name="uq_email_draft_revisions_draft_revision",
        ),
    )
    op.create_index(
        op.f("ix_email_draft_revisions_draft_id"),
        "email_draft_revisions",
        ["draft_id"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_email_draft_revisions_draft_id"), table_name="email_draft_revisions")
    op.drop_table("email_draft_revisions")
    op.drop_index(op.f("ix_email_drafts_status"), table_name="email_drafts")
    op.drop_index(op.f("ix_email_drafts_customer_id"), table_name="email_drafts")
    op.drop_table("email_drafts")
    for column in ("status", "customer_id", "priority", "ticket_number"):
        op.drop_index(op.f(f"ix_support_tickets_{column}"), table_name="support_tickets")
    op.drop_table("support_tickets")
    for column in ("status", "tool_name", "caller_user_id", "conversation_id", "workflow_id"):
        op.drop_index(op.f(f"ix_tool_executions_{column}"), table_name="tool_executions")
    op.drop_table("tool_executions")
