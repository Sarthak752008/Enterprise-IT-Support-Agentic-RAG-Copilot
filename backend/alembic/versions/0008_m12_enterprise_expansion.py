"""Add department scoping, document freshness, and ITSM integrations."""

from alembic import op
import sqlalchemy as sa

revision = "0008_m12_enterprise_expansion"
down_revision = "0007_m11_action_approvals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(
            sa.Column("department", sa.String(length=64), nullable=False, server_default="All")
        )

    with op.batch_alter_table("documents") as batch_op:
        batch_op.add_column(
            sa.Column("department", sa.String(length=64), nullable=False, server_default="All")
        )
        batch_op.add_column(
            sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True)
        )

    op.create_table(
        "itsm_integrations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("webhook_url", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("project_or_queue", sa.String(length=120), nullable=False, server_default="IT-DESK"),
        sa.Column("last_sync_status", sa.String(length=64), nullable=False, server_default="never"),
        sa.Column("last_sync_detail", sa.Text(), nullable=True),
        sa.Column("synced_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_itsm_integrations_organization_id", "itsm_integrations", ["organization_id"])


def downgrade() -> None:
    op.drop_index("ix_itsm_integrations_organization_id", table_name="itsm_integrations")
    op.drop_table("itsm_integrations")
    with op.batch_alter_table("documents") as batch_op:
        batch_op.drop_column("last_reviewed_at")
        batch_op.drop_column("department")
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("department")
