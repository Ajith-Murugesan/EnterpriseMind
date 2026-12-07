"""Add cross-layer observability correlation identifiers."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0014"
down_revision: str | Sequence[str] | None = "20261207_0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("model_traces", sa.Column("trace_id", sa.String(length=64)))
    op.add_column("model_traces", sa.Column("request_id", sa.String(length=128)))
    op.add_column("model_traces", sa.Column("workflow_id", sa.String(length=36)))
    op.add_column("tool_executions", sa.Column("trace_id", sa.String(length=64)))
    op.add_column("agent_executions", sa.Column("trace_id", sa.String(length=64)))
    for table, columns in (
        ("model_traces", ("trace_id", "request_id", "workflow_id")),
        ("tool_executions", ("trace_id",)),
        ("agent_executions", ("trace_id",)),
    ):
        for column in columns:
            op.create_index(op.f(f"ix_{table}_{column}"), table, [column])


def downgrade() -> None:
    for table, columns in (
        ("agent_executions", ("trace_id",)),
        ("tool_executions", ("trace_id",)),
        ("model_traces", ("workflow_id", "request_id", "trace_id")),
    ):
        for column in columns:
            op.drop_index(op.f(f"ix_{table}_{column}"), table_name=table)
            op.drop_column(table, column)
