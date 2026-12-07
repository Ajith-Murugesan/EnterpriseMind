"""Add versioned guardrail policies and decision audit records."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0011"
down_revision: str | Sequence[str] | None = "20261207_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DECISIONS = ("allow", "sanitize", "restrict", "block", "require_review")


def upgrade() -> None:
    op.create_table(
        "guardrail_policies",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("change_note", sa.String(length=500), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version"),
    )
    for column in ("version", "is_active", "created_at"):
        op.create_index(
            op.f(f"ix_guardrail_policies_{column}"),
            "guardrail_policies",
            [column],
        )

    op.create_table(
        "guardrail_decisions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("policy_id", sa.String(length=36), nullable=True),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("boundary", sa.String(length=30), nullable=False),
        sa.Column("decision", sa.String(length=30), nullable=False),
        sa.Column("reason_codes", sa.JSON(), nullable=False),
        sa.Column("matched_rules", sa.JSON(), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("sanitized", sa.Boolean(), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("workflow_id", sa.String(length=36), nullable=True),
        sa.Column("trace_id", sa.String(length=36), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            f"decision IN {DECISIONS}",
            name="ck_guardrail_decisions_decision",
        ),
        sa.ForeignKeyConstraint(
            ["policy_id"],
            ["guardrail_policies.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "policy_id",
        "boundary",
        "decision",
        "user_id",
        "workflow_id",
        "trace_id",
        "created_at",
    ):
        op.create_index(
            op.f(f"ix_guardrail_decisions_{column}"),
            "guardrail_decisions",
            [column],
        )

    op.bulk_insert(
        sa.table(
            "guardrail_policies",
            sa.column("id", sa.String()),
            sa.column("version", sa.Integer()),
            sa.column("config", sa.JSON()),
            sa.column("change_note", sa.String()),
            sa.column("created_by_user_id", sa.String()),
            sa.column("is_active", sa.Boolean()),
            sa.column("created_at", sa.DateTime(timezone=True)),
        ),
        [
            {
                "id": str(uuid.uuid4()),
                "version": 1,
                "config": {
                    "prompt_injection_detection": True,
                    "sensitive_data_redaction": True,
                    "citation_enforcement": True,
                    "unsupported_claim_handling": True,
                    "strict_tool_allowlist": True,
                    "development_trace_payloads": False,
                    "max_input_characters": 20000,
                    "max_output_characters": 12000,
                },
                "change_note": "Protected platform defaults.",
                "created_by_user_id": None,
                "is_active": True,
                "created_at": datetime.now(UTC),
            }
        ],
    )


def downgrade() -> None:
    for column in (
        "created_at",
        "trace_id",
        "workflow_id",
        "user_id",
        "decision",
        "boundary",
        "policy_id",
    ):
        op.drop_index(
            op.f(f"ix_guardrail_decisions_{column}"),
            table_name="guardrail_decisions",
        )
    op.drop_table("guardrail_decisions")
    for column in ("created_at", "is_active", "version"):
        op.drop_index(
            op.f(f"ix_guardrail_policies_{column}"),
            table_name="guardrail_policies",
        )
    op.drop_table("guardrail_policies")
