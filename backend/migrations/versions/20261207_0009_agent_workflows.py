"""Add durable agent workflow orchestration."""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0009"
down_revision: str | Sequence[str] | None = "20261207_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_executions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("display_id", sa.String(length=20), nullable=False),
        sa.Column("requester_user_id", sa.String(length=36), nullable=True),
        sa.Column("conversation_id", sa.String(length=36), nullable=True),
        sa.Column("workflow_type", sa.String(length=50), nullable=False),
        sa.Column("request_text", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("intent", sa.String(length=80), nullable=True),
        sa.Column("route", sa.JSON(), nullable=False),
        sa.Column("route_reason", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("current_node", sa.String(length=50), nullable=True),
        sa.Column("state_version", sa.Integer(), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.Column("final_output", sa.JSON(), nullable=True),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("error_detail", sa.String(length=500), nullable=True),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["requester_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("display_id"),
    )
    for column in (
        "display_id",
        "requester_user_id",
        "conversation_id",
        "workflow_type",
        "intent",
        "status",
        "current_node",
        "created_at",
    ):
        op.create_index(
            op.f(f"ix_agent_executions_{column}"),
            "agent_executions",
            [column],
        )

    op.create_table(
        "agent_checkpoints",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("execution_id", sa.String(length=36), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("node", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("state_version", sa.Integer(), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.Column("output", sa.JSON(), nullable=True),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("error_detail", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["execution_id"],
            ["agent_executions.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "execution_id",
            "sequence",
            name="uq_agent_checkpoints_execution_sequence",
        ),
    )
    op.create_index(
        op.f("ix_agent_checkpoints_execution_id"),
        "agent_checkpoints",
        ["execution_id"],
    )
    op.create_index(
        op.f("ix_agent_checkpoints_node"),
        "agent_checkpoints",
        ["node"],
    )

    permission_id = str(uuid.uuid4())
    permissions = sa.table(
        "permissions",
        sa.column("id", sa.String()),
        sa.column("code", sa.String()),
        sa.column("description", sa.String()),
    )
    op.bulk_insert(
        permissions,
        [
            {
                "id": permission_id,
                "code": "agent:execute",
                "description": "Start and inspect bounded agent workflows.",
            }
        ],
    )
    bind = op.get_bind()
    role_ids = bind.execute(
        sa.text(
            "SELECT id FROM roles "
            "WHERE name IN ('ADMIN', 'MANAGER', 'EMPLOYEE', 'SUPPORT_AGENT')"
        )
    ).scalars()
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.String()),
        sa.column("permission_id", sa.String()),
    )
    op.bulk_insert(
        role_permissions,
        [{"role_id": role_id, "permission_id": permission_id} for role_id in role_ids],
    )


def downgrade() -> None:
    bind = op.get_bind()
    permission_id = bind.execute(
        sa.text("SELECT id FROM permissions WHERE code = 'agent:execute'")
    ).scalar_one_or_none()
    if permission_id is not None:
        bind.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_id = :permission_id"),
            {"permission_id": permission_id},
        )
        bind.execute(
            sa.text("DELETE FROM permissions WHERE id = :permission_id"),
            {"permission_id": permission_id},
        )

    op.drop_index(op.f("ix_agent_checkpoints_node"), table_name="agent_checkpoints")
    op.drop_index(
        op.f("ix_agent_checkpoints_execution_id"),
        table_name="agent_checkpoints",
    )
    op.drop_table("agent_checkpoints")
    for column in (
        "created_at",
        "current_node",
        "status",
        "intent",
        "workflow_type",
        "conversation_id",
        "requester_user_id",
        "display_id",
    ):
        op.drop_index(
            op.f(f"ix_agent_executions_{column}"),
            table_name="agent_executions",
        )
    op.drop_table("agent_executions")
