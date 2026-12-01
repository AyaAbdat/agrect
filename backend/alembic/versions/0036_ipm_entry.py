"""block IPM plan entries

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-01 23:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | None = None
depends_on: str | None = None

_UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "ipm_entry",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("farm_id", _UUID, sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        sa.Column("block_id", _UUID, sa.ForeignKey("block.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("recognition", sa.Text(), nullable=True),
        sa.Column("trigger", sa.Text(), nullable=True),
        sa.Column("step1", sa.Text(), nullable=True),
        sa.Column("step2", sa.Text(), nullable=True),
        sa.Column("step3", sa.Text(), nullable=True),
        sa.Column("beneficials", sa.Text(), nullable=True),
        sa.Column(
            "product_ids",
            postgresql.ARRAY(_UUID),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("budget_dzd", sa.Numeric(14, 2), nullable=True),
        sa.Column("reviewed_on", sa.Date(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("kind IN ('pest','disease')", name="ipm_entry_kind_known"),
        sa.CheckConstraint("budget_dzd IS NULL OR budget_dzd >= 0", name="ipm_budget_non_negative"),
    )
    op.create_index("ix_ipm_entry_farm_id", "ipm_entry", ["farm_id"])
    op.create_index("ix_ipm_entry_block_id", "ipm_entry", ["block_id"])


def downgrade() -> None:
    op.drop_table("ipm_entry")
