"""Create identity and access tables."""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PERMISSIONS = {
    "document:read": "Read authorized enterprise documents.",
    "document:manage": "Upload and manage enterprise documents.",
    "tool:execute": "Execute approved business tools.",
    "approval:review": "Review and decide approval requests.",
    "analytics:read": "View operational and AI analytics.",
    "admin:manage": "Manage users, roles, and system configuration.",
}

ROLE_PERMISSIONS = {
    "ADMIN": set(PERMISSIONS),
    "MANAGER": {
        "document:read",
        "document:manage",
        "tool:execute",
        "approval:review",
        "analytics:read",
    },
    "EMPLOYEE": {"document:read", "tool:execute"},
    "SUPPORT_AGENT": {"document:read", "tool:execute", "approval:review"},
}


def upgrade() -> None:
    op.create_table(
        "permissions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("code", sa.String(100), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.UniqueConstraint("code", name="uq_permissions_code"),
    )
    op.create_index("ix_permissions_code", "permissions", ["code"])
    op.create_table(
        "roles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.UniqueConstraint("name", name="uq_roles_name"),
    )
    op.create_index("ix_roles_name", "roles", ["name"])
    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.String(36), nullable=False),
        sa.Column("permission_id", sa.String(36), nullable=False),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["permission_id"], ["permissions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("role_id", "permission_id"),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("role_id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"]),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index("ix_users_email", "users", ["email"])
    op.create_table(
        "refresh_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("family_id", sa.String(36), nullable=False),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("user_agent", sa.String(500)),
        sa.Column("ip_address", sa.String(45)),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("token_hash", name="uq_refresh_sessions_token_hash"),
    )
    op.create_index("ix_refresh_sessions_family_id", "refresh_sessions", ["family_id"])
    op.create_index("ix_refresh_sessions_user_id", "refresh_sessions", ["user_id"])

    connection = op.get_bind()
    permission_ids = {code: str(uuid.uuid4()) for code in PERMISSIONS}
    role_ids = {name: str(uuid.uuid4()) for name in ROLE_PERMISSIONS}
    connection.execute(
        sa.text(
            "INSERT INTO permissions (id, code, description) VALUES (:id, :code, :description)"
        ),
        [
            {"id": permission_ids[code], "code": code, "description": description}
            for code, description in PERMISSIONS.items()
        ],
    )
    connection.execute(
        sa.text("INSERT INTO roles (id, name, description) VALUES (:id, :name, :description)"),
        [
            {"id": role_ids[name], "name": name, "description": f"{name.title()} role"}
            for name in ROLE_PERMISSIONS
        ],
    )
    connection.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "VALUES (:role_id, :permission_id)"
        ),
        [
            {"role_id": role_ids[role], "permission_id": permission_ids[permission]}
            for role, permissions in ROLE_PERMISSIONS.items()
            for permission in permissions
        ],
    )


def downgrade() -> None:
    op.drop_table("refresh_sessions")
    op.drop_table("users")
    op.drop_table("role_permissions")
    op.drop_table("roles")
    op.drop_table("permissions")
