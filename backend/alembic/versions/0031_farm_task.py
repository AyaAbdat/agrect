"""team tasks

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-01 15:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | None = None
depends_on: str | None = None

_UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "farm_task",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("farm_id", _UUID, sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("block_id", _UUID, sa.ForeignKey("block.id", ondelete="SET NULL"), nullable=True),
        sa.Column(
            "worker_id", _UUID, sa.ForeignKey("worker.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("due_on", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", _UUID, sa.ForeignKey("app_user.id"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("status IN ('todo','doing','done')", name="task_status_known"),
    )
    op.create_index("ix_farm_task_farm_id", "farm_task", ["farm_id"])
    op.create_index("ix_farm_task_block_id", "farm_task", ["block_id"])
    op.create_index("ix_farm_task_worker_id", "farm_task", ["worker_id"])


def downgrade() -> None:
    op.drop_table("farm_task")
