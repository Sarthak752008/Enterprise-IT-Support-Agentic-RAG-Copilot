"""M11: action_approvals table and chat_messages.approval_id column

Revision ID: 0007_m11_action_approvals
Revises: 0006_m10_conversation_docs
Create Date: 2026-12-12
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0007_m11_action_approvals"
down_revision: Union[str, Sequence[str], None] = "0006_m10_conversation_docs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "action_approvals",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("action_name", sa.String(length=120), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("impact_summary", sa.Text(), nullable=False),
        sa.Column("parameters_json", sa.JSON(), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("verification_json", sa.JSON(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_action_approvals_organization_id", "action_approvals", ["organization_id"])
    op.create_index("ix_action_approvals_user_id", "action_approvals", ["user_id"])
    op.create_index("ix_action_approvals_conversation_id", "action_approvals", ["conversation_id"])
    op.create_index("ix_action_approvals_status", "action_approvals", ["status"])

    op.add_column(
        "chat_messages",
        sa.Column("approval_id", sa.String(length=36), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("chat_messages", "approval_id")
    op.drop_index("ix_action_approvals_status", table_name="action_approvals")
    op.drop_index("ix_action_approvals_conversation_id", table_name="action_approvals")
    op.drop_index("ix_action_approvals_user_id", table_name="action_approvals")
    op.drop_index("ix_action_approvals_organization_id", table_name="action_approvals")
    op.drop_table("action_approvals")
