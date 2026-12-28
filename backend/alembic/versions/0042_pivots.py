"""pivots: circle blocks, pivot settings, speed calibration, record_version diff (D-127)

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-24 14:00:00.000000

"""

import sqlalchemy as sa
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0042"
down_revision: str | None = "0041"
branch_labels: str | None = None
depends_on: str | None = None

block_shape = postgresql.ENUM("polygon", "circle", name="block_shape", create_type=False)
irrigation_kind = postgresql.ENUM("drip", "pivot", name="irrigation_kind", create_type=False)
pivot_direction = postgresql.ENUM("forward", "reverse", name="pivot_direction", create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    block_shape.create(bind, checkfirst=False)
    irrigation_kind.create(bind, checkfirst=False)
    pivot_direction.create(bind, checkfirst=False)

    op.add_column(
        "block",
        sa.Column("shape", block_shape, server_default=sa.text("'polygon'"), nullable=False),
    )
    op.add_column(
        "block",
        sa.Column("center", Geometry("POINT", srid=4326, spatial_index=False), nullable=True),
    )
    op.add_column("block", sa.Column("radius_m", sa.Numeric(10, 2), nullable=True))
    op.add_column(
        "block",
        sa.Column(
            "irrigation_kind", irrigation_kind, server_default=sa.text("'drip'"), nullable=False
        ),
    )
    op.add_column("record_version", sa.Column("diff", postgresql.JSONB(), nullable=True))

    op.create_table(
        "pivot",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "farm_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("farm.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "block_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("block.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column(
            "default_direction",
            pivot_direction,
            server_default=sa.text("'forward'"),
            nullable=False,
        ),
        sa.Column("flow_l_s", sa.Numeric(10, 3), nullable=True),
        sa.Column("hour_meter_h", sa.Numeric(12, 2), nullable=True),
        sa.Column("hour_meter_set_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("nozzle_count", sa.Integer(), nullable=True),
        sa.Column("nozzle_type", sa.Text(), nullable=True),
        sa.Column("pressure_bar", sa.Numeric(6, 2), nullable=True),
        sa.Column("end_gun", sa.Boolean(), nullable=True),
        sa.Column("overhang_m", sa.Numeric(8, 2), nullable=True),
        sa.Column("fertigation_tank_l", sa.Numeric(10, 1), nullable=True),
        sa.Column(
            "genset_machine_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("machine.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("block_id", name="uq_pivot_block_id"),
        sa.CheckConstraint("flow_l_s IS NULL OR flow_l_s > 0", name="pivot_flow_positive"),
        sa.CheckConstraint(
            "hour_meter_h IS NULL OR hour_meter_h >= 0", name="pivot_hour_meter_non_negative"
        ),
    )
    op.create_index("ix_pivot_farm_id", "pivot", ["farm_id"])

    op.create_table(
        "pivot_speed_calibration",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "farm_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("farm.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "pivot_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("pivot.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("speed_pct", sa.Integer(), nullable=False),
        sa.Column("hours_per_circle", sa.Numeric(8, 3), nullable=False),
        sa.UniqueConstraint("pivot_id", "speed_pct", name="uq_pivot_speed_calibration_pct"),
        sa.CheckConstraint("speed_pct BETWEEN 1 AND 100", name="pivot_speed_pct_range"),
        sa.CheckConstraint("hours_per_circle > 0", name="pivot_hours_per_circle_positive"),
    )
    op.create_index("ix_pivot_speed_calibration_farm_id", "pivot_speed_calibration", ["farm_id"])
    op.create_index("ix_pivot_speed_calibration_pivot_id", "pivot_speed_calibration", ["pivot_id"])


def downgrade() -> None:
    op.drop_index("ix_pivot_speed_calibration_pivot_id", table_name="pivot_speed_calibration")
    op.drop_index("ix_pivot_speed_calibration_farm_id", table_name="pivot_speed_calibration")
    op.drop_table("pivot_speed_calibration")
    op.drop_index("ix_pivot_farm_id", table_name="pivot")
    op.drop_table("pivot")
    op.drop_column("record_version", "diff")
    op.drop_column("block", "irrigation_kind")
    op.drop_column("block", "radius_m")
    op.drop_column("block", "center")
    op.drop_column("block", "shape")
    bind = op.get_bind()
    pivot_direction.drop(bind, checkfirst=False)
    irrigation_kind.drop(bind, checkfirst=False)
    block_shape.drop(bind, checkfirst=False)
