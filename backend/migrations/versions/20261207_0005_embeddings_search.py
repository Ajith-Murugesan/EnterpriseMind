"""Add pgvector embeddings and full-text indexes to document chunks."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "20261207_0005"
down_revision: str | Sequence[str] | None = "20261207_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.add_column("document_chunks", sa.Column("embedding", Vector(384)))
    op.add_column(
        "document_chunks",
        sa.Column("embedding_model", sa.String(255)),
    )
    op.add_column(
        "document_chunks",
        sa.Column("embedding_version", sa.String(100)),
    )
    op.add_column("document_chunks", sa.Column("embedding_dimension", sa.Integer()))
    op.add_column("document_chunks", sa.Column("embedding_normalized", sa.Boolean()))
    op.add_column(
        "document_chunks",
        sa.Column("embedded_at", sa.DateTime(timezone=True)),
    )
    op.create_index(
        "ix_document_chunks_embedding_hnsw",
        "document_chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
        postgresql_where=sa.text("is_active AND embedding IS NOT NULL"),
    )
    op.execute(
        """
        CREATE INDEX ix_document_chunks_content_fts
        ON document_chunks
        USING gin (to_tsvector('english', content))
        WHERE is_active
        """
    )
    op.create_check_constraint(
        "document_chunks_embedding_metadata",
        "document_chunks",
        """
        (embedding IS NULL AND embedding_model IS NULL
            AND embedding_version IS NULL AND embedding_dimension IS NULL
            AND embedding_normalized IS NULL AND embedded_at IS NULL)
        OR
        (embedding IS NOT NULL AND embedding_model IS NOT NULL
            AND embedding_version IS NOT NULL AND embedding_dimension = 384
            AND embedding_normalized IS NOT NULL AND embedded_at IS NOT NULL)
        """,
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_document_chunks_document_chunks_embedding_metadata",
        "document_chunks",
        type_="check",
    )
    op.drop_index("ix_document_chunks_content_fts", table_name="document_chunks")
    op.drop_index("ix_document_chunks_embedding_hnsw", table_name="document_chunks")
    op.drop_column("document_chunks", "embedded_at")
    op.drop_column("document_chunks", "embedding_normalized")
    op.drop_column("document_chunks", "embedding_dimension")
    op.drop_column("document_chunks", "embedding_version")
    op.drop_column("document_chunks", "embedding_model")
    op.drop_column("document_chunks", "embedding")
