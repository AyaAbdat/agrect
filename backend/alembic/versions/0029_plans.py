"""crop plan, asset maintenance and plan change log

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-01 12:30:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | None = None
depends_on: str | None = None

_UUID = postgresql.UUID(as_uuid=True)


def _stamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "crop_plan",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("farm_id", _UUID, sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        sa.Column("block_id", _UUID, sa.ForeignKey("block.id", ondelete="CASCADE"), nullable=False),
        sa.Column("season_year", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        *_stamps(),
        sa.UniqueConstraint("block_id", "season_year"),
    )
    op.create_index("ix_crop_plan_farm_id", "crop_plan", ["farm_id"])
    op.create_index("ix_crop_plan_block_id", "crop_plan", ["block_id"])
    op.create_table(
        "crop_plan_week",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column(
            "plan_id", _UUID, sa.ForeignKey("crop_plan.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("stage_code", sa.String(length=16), nullable=True),
        sa.Column("irrigation_mm", sa.Numeric(), nullable=True),
        sa.Column("n_kg_ha", sa.Numeric(), nullable=True),
        sa.Column("p_kg_ha", sa.Numeric(), nullable=True),
        sa.Column("k_kg_ha", sa.Numeric(), nullable=True),
        sa.Column("treatments", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.UniqueConstraint("plan_id", "week_start"),
    )
    op.create_index("ix_crop_plan_week_plan_id", "crop_plan_week", ["plan_id"])
    op.create_table(
        "asset_maintenance",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("farm_id", _UUID, sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        sa.Column("block_id", _UUID, sa.ForeignKey("block.id", ondelete="SET NULL"), nullable=True),
        sa.Column("asset_kind", sa.String(length=16), nullable=False),
        sa.Column("asset_id", _UUID, nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("task", sa.Text(), nullable=False),
        sa.Column("interval_days", sa.Integer(), nullable=True),
        sa.Column("last_done_date", sa.Date(), nullable=True),
        sa.Column(
            "owner_user_id", _UUID, sa.ForeignKey("app_user.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        *_stamps(),
        sa.CheckConstraint(
            "asset_kind IN ('pump','filter','valve','sprayer','water_source','other')",
            name="asset_kind_known",
        ),
        sa.CheckConstraint("interval_days IS NULL OR interval_days > 0", name="interval_positive"),
    )
    op.create_index("ix_asset_maintenance_farm_id", "asset_maintenance", ["farm_id"])
    op.create_index("ix_asset_maintenance_block_id", "asset_maintenance", ["block_id"])
    op.create_table(
        "plan_change",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("farm_id", _UUID, sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_kind", sa.String(length=16), nullable=False),
        sa.Column("plan_id", _UUID, nullable=False),
        sa.Column("block_id", _UUID, nullable=True),
        sa.Column("week_start", sa.Date(), nullable=True),
        sa.Column("field", sa.String(length=32), nullable=False),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("user_id", _UUID, sa.ForeignKey("app_user.id"), nullable=False),
        sa.Column(
            "changed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_plan_change_farm_id", "plan_change", ["farm_id"])
    op.create_index("ix_plan_change_plan_id", "plan_change", ["plan_id"])
    op.create_index("ix_plan_change_block_id", "plan_change", ["block_id"])


def downgrade() -> None:
    op.drop_table("plan_change")
    op.drop_table("asset_maintenance")
    op.drop_table("crop_plan_week")
    op.drop_table("crop_plan")
