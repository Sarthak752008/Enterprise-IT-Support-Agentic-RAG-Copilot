"""Store original document uploads in the database when configured."""

from alembic import op
import sqlalchemy as sa


revision = "0009_document_uploads"
down_revision = "0008_m12_enterprise_expansion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_uploads",
        sa.Column("storage_key", sa.String(500), primary_key=True),
        sa.Column(
            "organization_id", sa.String(36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("content", sa.LargeBinary(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("document_uploads")
