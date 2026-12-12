"""M10: add optional conversation_id to documents and document_chunks for private chat attachments

Revision ID: 0006_m10_conversation_docs
Revises: 0005_m7_audit_logs
Create Date: 2026-12-12
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0006_m10_conversation_docs"
down_revision: Union[str, Sequence[str], None] = "0005_m7_audit_logs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("conversation_id", sa.String(length=36), nullable=True),
    )
    op.create_index("ix_documents_conversation_id", "documents", ["conversation_id"])

    op.add_column(
        "document_chunks",
        sa.Column("conversation_id", sa.String(length=36), nullable=True),
    )
    op.create_index("ix_document_chunks_conversation_id", "document_chunks", ["conversation_id"])


def downgrade() -> None:
    op.drop_index("ix_document_chunks_conversation_id", table_name="document_chunks")
    op.drop_column("document_chunks", "conversation_id")
    op.drop_index("ix_documents_conversation_id", table_name="documents")
    op.drop_column("documents", "conversation_id")
