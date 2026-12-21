"""add postgres full-text search index

Revision ID: 1c6f72f70fd6
Revises: a7b95f77973f
Create Date: 2026-12-21 16:52:15.492467

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1c6f72f70fd6"
down_revision: Union[str, Sequence[str], None] = "a7b95f77973f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    """Upgrade schema."""
    if not _is_postgres():
        return
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute(
        "CREATE INDEX ix_document_chunks_fts ON document_chunks "
        "USING gin (to_tsvector('english', text))"
    )


def downgrade() -> None:
    """Downgrade schema."""
    if not _is_postgres():
        return
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_fts")
