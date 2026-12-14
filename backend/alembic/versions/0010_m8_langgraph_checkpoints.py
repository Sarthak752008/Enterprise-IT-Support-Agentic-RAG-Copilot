"""Add persistent LangGraph checkpoint and write tables."""

from alembic import op
import sqlalchemy as sa


revision = "0010_m8_langgraph_checkpoints"
down_revision = "0009_document_uploads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "langgraph_checkpoints",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("thread_id", sa.String(255), nullable=False),
        sa.Column("checkpoint_ns", sa.String(255), nullable=False, server_default=""),
        sa.Column("checkpoint_id", sa.String(255), nullable=False),
        sa.Column("parent_checkpoint_id", sa.String(255), nullable=True),
        sa.Column("checkpoint_type", sa.String(64), nullable=False),
        sa.Column("checkpoint_blob", sa.LargeBinary(), nullable=False),
        sa.Column("metadata_type", sa.String(64), nullable=False),
        sa.Column("metadata_blob", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "thread_id",
            "checkpoint_ns",
            "checkpoint_id",
            name="uq_lg_checkpoint_thread_ns_id",
        ),
    )
    op.create_index("ix_lg_checkpoints_thread_id", "langgraph_checkpoints", ["thread_id"])
    op.create_index("ix_lg_checkpoints_thread_ns", "langgraph_checkpoints", ["thread_id", "checkpoint_ns"])

    op.create_table(
        "langgraph_checkpoint_writes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("thread_id", sa.String(255), nullable=False),
        sa.Column("checkpoint_ns", sa.String(255), nullable=False, server_default=""),
        sa.Column("checkpoint_id", sa.String(255), nullable=False),
        sa.Column("task_id", sa.String(255), nullable=False),
        sa.Column("idx", sa.Integer(), nullable=False),
        sa.Column("channel", sa.String(255), nullable=False),
        sa.Column("value_type", sa.String(64), nullable=False),
        sa.Column("value_blob", sa.LargeBinary(), nullable=False),
        sa.Column("task_path", sa.String(255), nullable=False, server_default=""),
        sa.UniqueConstraint(
            "thread_id",
            "checkpoint_ns",
            "checkpoint_id",
            "task_id",
            "idx",
            name="uq_lg_write_key",
        ),
    )
    op.create_index("ix_lg_writes_thread_id", "langgraph_checkpoint_writes", ["thread_id"])
    op.create_index(
        "ix_lg_writes_lookup",
        "langgraph_checkpoint_writes",
        ["thread_id", "checkpoint_ns", "checkpoint_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_lg_writes_lookup", table_name="langgraph_checkpoint_writes")
    op.drop_index("ix_lg_writes_thread_id", table_name="langgraph_checkpoint_writes")
    op.drop_table("langgraph_checkpoint_writes")
    op.drop_index("ix_lg_checkpoints_thread_ns", table_name="langgraph_checkpoints")
    op.drop_index("ix_lg_checkpoints_thread_id", table_name="langgraph_checkpoints")
    op.drop_table("langgraph_checkpoints")
