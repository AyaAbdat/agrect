"""traps and trap counts

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-01 22:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | None = None
depends_on: str | None = None

_UUID = postgresql.UUID(as_uuid=True)


def _stamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "trap",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("farm_id", _UUID, sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        sa.Column("block_id", _UUID, sa.ForeignKey("block.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("pest", sa.String(length=120), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("threshold", sa.Numeric(10, 2), nullable=True),
        sa.Column("lat", sa.Numeric(9, 6), nullable=True),
        sa.Column("lon", sa.Numeric(9, 6), nullable=True),
        sa.Column("lure_replaced_on", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        *_stamps(),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "kind IN ('pheromone','sticky','light','camera','other')", name="trap_kind_known"
        ),
        sa.CheckConstraint(
            "threshold IS NULL OR threshold >= 0", name="trap_threshold_non_negative"
        ),
    )
    op.create_index("ix_trap_farm_id", "trap", ["farm_id"])
    op.create_index("ix_trap_block_id", "trap", ["block_id"])
    op.create_table(
        "trap_count",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("farm_id", _UUID, sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        sa.Column("trap_id", _UUID, sa.ForeignKey("trap.id", ondelete="CASCADE"), nullable=False),
        sa.Column("observed_on", sa.Date(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_by", _UUID, sa.ForeignKey("app_user.id", ondelete="SET NULL"), nullable=True
        ),
        *_stamps(),
        sa.UniqueConstraint("trap_id", "observed_on", name="trap_count_one_per_day"),
        sa.CheckConstraint("count >= 0", name="trap_count_non_negative"),
    )
    op.create_index("ix_trap_count_farm_id", "trap_count", ["farm_id"])
    op.create_index("ix_trap_count_trap_id", "trap_count", ["trap_id"])


def downgrade() -> None:
    op.drop_table("trap_count")
    op.drop_table("trap")
