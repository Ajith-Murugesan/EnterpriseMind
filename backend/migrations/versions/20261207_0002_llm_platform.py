"""Create LLM configuration, prompt, and trace tables."""

import json
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import context, op

revision: str = "20261207_0002"
down_revision: str | Sequence[str] | None = "20261207_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PROMPTS = {
    "system": (
        "You are EnterpriseMind, a secure enterprise knowledge and operations assistant.",
        [],
    ),
    "chat": (
        "Respond to the user using authorized enterprise context.\nUser request: {user_input}",
        ["user_input"],
    ),
    "rag": (
        "Use only the supplied context to answer. Cite supporting evidence.\n"
        "Context:\n{context}\nQuestion: {question}",
        ["context", "question"],
    ),
    "supervisor": (
        "Plan a bounded workflow for this objective: {objective}\nAvailable tools: {tools}",
        ["objective", "tools"],
    ),
    "analysis": (
        "Analyze the supplied evidence and identify supported findings.\nEvidence: {evidence}",
        ["evidence"],
    ),
    "report": (
        "Create a structured enterprise report from these findings: {findings}",
        ["findings"],
    ),
}


def upgrade() -> None:
    op.create_table(
        "model_configurations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("default_model", sa.String(120), nullable=False),
        sa.Column("allowed_models", sa.JSON(), nullable=False),
        sa.Column("temperature", sa.Float(), nullable=False),
        sa.Column("max_tokens", sa.Integer(), nullable=False),
        sa.Column("timeout_seconds", sa.Float(), nullable=False),
        sa.Column("max_retries", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by_id", sa.String(36)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index(
        "uq_model_configurations_active",
        "model_configurations",
        ["is_active"],
        unique=True,
        postgresql_where=sa.text("is_active"),
    )
    op.create_table(
        "prompt_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("environment", sa.String(30), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("template", sa.Text(), nullable=False),
        sa.Column("required_variables", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by_id", sa.String(36)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint(
            "name",
            "environment",
            "version",
            name="uq_prompt_versions_name_environment_version",
        ),
    )
    op.create_index("ix_prompt_versions_name", "prompt_versions", ["name"])
    op.create_index("ix_prompt_versions_environment", "prompt_versions", ["environment"])
    op.create_index(
        "uq_prompt_versions_active",
        "prompt_versions",
        ["name", "environment"],
        unique=True,
        postgresql_where=sa.text("is_active"),
    )
    op.create_table(
        "model_traces",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36)),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("prompt_name", sa.String(100)),
        sa.Column("prompt_version", sa.Integer()),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("effective_settings", sa.JSON(), nullable=False),
        sa.Column("usage", sa.JSON()),
        sa.Column("error_code", sa.String(100)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_model_traces_status", "model_traces", ["status"])

    now = datetime.now(UTC)
    configuration_table = sa.table(
        "model_configurations",
        sa.column("id", sa.String),
        sa.column("provider", sa.String),
        sa.column("default_model", sa.String),
        sa.column("allowed_models", sa.JSON),
        sa.column("temperature", sa.Float),
        sa.column("max_tokens", sa.Integer),
        sa.column("timeout_seconds", sa.Float),
        sa.column("max_retries", sa.Integer),
        sa.column("is_active", sa.Boolean),
        sa.column("created_by_id", sa.String),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    configuration_id = str(uuid.uuid4())
    configuration_row = {
        "id": configuration_id,
        "provider": "fake",
        "default_model": "fake-enterprise-model",
        "allowed_models": ["fake-enterprise-model"],
        "temperature": 0.1,
        "max_tokens": 2048,
        "timeout_seconds": 30,
        "max_retries": 2,
        "is_active": True,
        "created_by_id": None,
        "created_at": now,
        "updated_at": now,
    }
    prompt_table = sa.table(
        "prompt_versions",
        sa.column("id", sa.String),
        sa.column("name", sa.String),
        sa.column("environment", sa.String),
        sa.column("version", sa.Integer),
        sa.column("template", sa.Text),
        sa.column("required_variables", sa.JSON),
        sa.column("is_active", sa.Boolean),
        sa.column("created_by_id", sa.String),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    prompt_rows = [
        {
            "id": str(uuid.uuid4()),
            "name": name,
            "environment": "development",
            "version": 1,
            "template": template,
            "required_variables": variables,
            "is_active": True,
            "created_by_id": None,
            "created_at": now,
        }
        for name, (template, variables) in PROMPTS.items()
    ]
    if context.is_offline_mode():
        op.execute(
            "INSERT INTO model_configurations "
            "(id, provider, default_model, allowed_models, temperature, max_tokens, "
            "timeout_seconds, max_retries, is_active, created_by_id, created_at, updated_at) "
            f"VALUES ('{configuration_id}', 'fake', 'fake-enterprise-model', "
            f"'{json.dumps(configuration_row['allowed_models'])}'::json, 0.1, 2048, 30, 2, "
            f"true, NULL, '{now.isoformat()}', '{now.isoformat()}')"
        )
        for row in prompt_rows:
            template = str(row["template"]).replace("'", "''")
            variables = json.dumps(row["required_variables"]).replace("'", "''")
            op.execute(
                "INSERT INTO prompt_versions "
                "(id, name, environment, version, template, required_variables, is_active, "
                "created_by_id, created_at) "
                f"VALUES ('{row['id']}', '{row['name']}', 'development', 1, "
                f"'{template}', '{variables}'::json, true, NULL, '{now.isoformat()}')"
            )
    else:
        op.bulk_insert(configuration_table, [configuration_row])
        op.bulk_insert(prompt_table, prompt_rows)


def downgrade() -> None:
    op.drop_table("model_traces")
    op.drop_table("prompt_versions")
    op.drop_table("model_configurations")
