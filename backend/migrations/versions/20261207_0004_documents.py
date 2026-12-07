"""Create document ingestion, lifecycle, chunk, and collection tables."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0004"
down_revision: str | Sequence[str] | None = "20261207_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "document_collections",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint(
            "owner_id",
            "name",
            name="uq_document_collections_owner_name",
        ),
    )
    op.create_index(
        "ix_document_collections_owner_id",
        "document_collections",
        ["owner_id"],
    )
    op.create_table(
        "collection_access",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("collection_id", sa.String(36), nullable=False),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("permission", sa.String(20), nullable=False),
        sa.Column("granted_by_user_id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "permission IN ('read', 'manage')",
            name="ck_collection_access_permission",
        ),
        sa.ForeignKeyConstraint(
            ["collection_id"],
            ["document_collections.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["granted_by_user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "collection_id",
            "user_id",
            name="uq_collection_access_collection_user",
        ),
    )
    op.create_index(
        "ix_collection_access_collection_id",
        "collection_access",
        ["collection_id"],
    )
    op.create_index(
        "ix_collection_access_user_id",
        "collection_access",
        ["user_id"],
    )
    op.create_table(
        "documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), nullable=False),
        sa.Column("collection_id", sa.String(36)),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("extension", sa.String(10), nullable=False),
        sa.Column("detected_mime_type", sa.String(120), nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=False, unique=True),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("checksum_sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("active_attempt_id", sa.String(36)),
        sa.Column("replaces_document_id", sa.String(36)),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('UPLOADED', 'PROCESSING', 'COMPLETED', 'FAILED', 'DELETED')",
            name="ck_documents_status",
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["collection_id"],
            ["document_collections.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["replaces_document_id"],
            ["documents.id"],
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_documents_owner_id", "documents", ["owner_id"])
    op.create_index("ix_documents_collection_id", "documents", ["collection_id"])
    op.create_index("ix_documents_checksum_sha256", "documents", ["checksum_sha256"])
    op.create_index("ix_documents_status", "documents", ["status"])
    op.create_index(
        "ix_documents_owner_status_created",
        "documents",
        ["owner_id", "status", "created_at"],
    )
    op.create_table(
        "document_processing_attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=False),
        sa.Column("extraction_metadata", sa.JSON(), nullable=False),
        sa.Column("chunk_count", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.String(100)),
        sa.Column("error_detail", sa.String(500)),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status IN ('PROCESSING', 'COMPLETED', 'FAILED')",
            name="ck_document_processing_attempts_status",
        ),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.UniqueConstraint(
            "document_id",
            "attempt_number",
            name="uq_document_processing_attempt_number",
        ),
    )
    op.create_index(
        "ix_document_processing_attempts_document_id",
        "document_processing_attempts",
        ["document_id"],
    )
    op.create_index(
        "ix_document_processing_attempts_status",
        "document_processing_attempts",
        ["status"],
    )
    op.create_foreign_key(
        "fk_documents_active_attempt_id",
        "documents",
        "document_processing_attempts",
        ["active_attempt_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_table(
        "document_chunks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36), nullable=False),
        sa.Column("attempt_id", sa.String(36), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("page_number", sa.Integer()),
        sa.Column("section", sa.String(255)),
        sa.Column("chunk_metadata", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["attempt_id"],
            ["document_processing_attempts.id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "attempt_id",
            "chunk_index",
            name="uq_document_chunks_attempt_index",
        ),
    )
    op.create_index(
        "ix_document_chunks_document_id",
        "document_chunks",
        ["document_id"],
    )
    op.create_index(
        "ix_document_chunks_attempt_id",
        "document_chunks",
        ["attempt_id"],
    )
    op.create_index("ix_document_chunks_is_active", "document_chunks", ["is_active"])
    op.create_index(
        "ix_document_chunks_document_active",
        "document_chunks",
        ["document_id", "is_active"],
    )
    op.create_table(
        "document_processing_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36), nullable=False),
        sa.Column("attempt_id", sa.String(36)),
        sa.Column("from_status", sa.String(20)),
        sa.Column("to_status", sa.String(20), nullable=False),
        sa.Column("error_code", sa.String(100)),
        sa.Column("detail", sa.String(500)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["attempt_id"],
            ["document_processing_attempts.id"],
            ondelete="SET NULL",
        ),
    )
    op.create_index(
        "ix_document_processing_events_document_id",
        "document_processing_events",
        ["document_id"],
    )


def downgrade() -> None:
    op.drop_table("document_processing_events")
    op.drop_table("document_chunks")
    op.drop_constraint(
        "fk_documents_active_attempt_id",
        "documents",
        type_="foreignkey",
    )
    op.drop_table("document_processing_attempts")
    op.drop_table("documents")
    op.drop_table("collection_access")
    op.drop_table("document_collections")
