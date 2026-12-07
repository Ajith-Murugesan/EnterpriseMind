"""Prevent duplicate active chunk positions across processing attempts."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0006"
down_revision: str | Sequence[str] | None = "20261207_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "uq_document_chunks_document_active_index",
        "document_chunks",
        ["document_id", "chunk_index"],
        unique=True,
        postgresql_where=sa.text("is_active"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_document_chunks_document_active_index",
        table_name="document_chunks",
    )
