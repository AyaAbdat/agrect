"""pivot logs: irrigation/fertigation runs, their products, machine upkeep, genset problem (D-128)

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-25 10:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0043"
down_revision: str | None = "0042"
branch_labels: str | None = None
depends_on: str | None = None

pivot_log_kind = postgresql.ENUM(
    "irrigation", "fertigation", name="pivot_log_kind", create_type=False
)
pivot_direction = postgresql.ENUM("forward", "reverse", name="pivot_direction", create_type=False)


def _uuid(name: str, *args: object, **kw: object) -> sa.Column:
    return sa.Column(name, postgresql.UUID(as_uuid=True), *args, **kw)


def upgrade() -> None:
    # The new value is not used in this transaction, so ADD VALUE is safe here.
    op.execute("ALTER TYPE capture_category ADD VALUE IF NOT EXISTS 'genset_problem'")
    pivot_log_kind.create(op.get_bind(), checkfirst=False)

    op.create_table(
        "pivot_log",
        _uuid("id", primary_key=True),
        _uuid("farm_id", sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        _uuid("pivot_id", sa.ForeignKey("pivot.id", ondelete="CASCADE"), nullable=False),
        _uuid("block_id", sa.ForeignKey("block.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", pivot_log_kind, nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("speed_pct", sa.Integer(), nullable=False),
        sa.Column("direction", pivot_direction, nullable=False),
        sa.Column("entered", sa.String(8), nullable=False),
        sa.Column("hours", sa.Numeric(10, 3), nullable=True),
        sa.Column("circles", sa.Numeric(10, 4), nullable=True),
        sa.Column("hours_per_circle_used", sa.Numeric(12, 4), nullable=True),
        sa.Column("hours_label", sa.String(20), nullable=False),
        sa.Column("mm_applied", sa.Numeric(10, 2), nullable=True),
        sa.Column("tank_fill_l", sa.Numeric(10, 1), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        _uuid("done_by_worker_id", sa.ForeignKey("worker.id", ondelete="SET NULL"), nullable=True),
        _uuid("entered_by", sa.ForeignKey("app_user.id"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("speed_pct BETWEEN 1 AND 100", name="pivot_log_speed_pct_range"),
        sa.CheckConstraint("entered IN ('hours', 'circles')", name="pivot_log_entered_known"),
        sa.CheckConstraint(
            "hours_label IN ('calibrated', 'estimated', 'not_enough_data')",
            name="pivot_log_hours_label_known",
        ),
        sa.CheckConstraint("hours IS NULL OR hours > 0", name="pivot_log_hours_positive"),
        sa.CheckConstraint("circles IS NULL OR circles > 0", name="pivot_log_circles_positive"),
        sa.CheckConstraint("hours IS NOT NULL OR circles IS NOT NULL", name="pivot_log_has_amount"),
        sa.CheckConstraint(
            "tank_fill_l IS NULL OR tank_fill_l > 0", name="pivot_log_tank_positive"
        ),
    )
    for column in ("farm_id", "pivot_id", "block_id", "done_by_worker_id"):
        op.create_index(f"ix_pivot_log_{column}", "pivot_log", [column])

    op.create_table(
        "pivot_log_product",
        _uuid("id", primary_key=True),
        _uuid("farm_id", sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        _uuid("log_id", sa.ForeignKey("pivot_log.id", ondelete="CASCADE"), nullable=False),
        _uuid("product_id", sa.ForeignKey("product.id"), nullable=False),
        sa.Column("quantity", sa.Numeric(12, 3), nullable=False),
        sa.Column("unit", sa.String(4), nullable=False),
        sa.Column("sort", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint("quantity > 0", name="pivot_log_product_quantity_positive"),
        sa.CheckConstraint("unit IN ('kg', 'l')", name="pivot_log_product_unit_known"),
    )
    for column in ("farm_id", "log_id", "product_id"):
        op.create_index(f"ix_pivot_log_product_{column}", "pivot_log_product", [column])

    op.add_column(
        "stock_move",
        _uuid("pivot_log_id", sa.ForeignKey("pivot_log.id", ondelete="CASCADE"), nullable=True),
    )
    op.create_index("ix_stock_move_pivot_log_id", "stock_move", ["pivot_log_id"])

    op.create_table(
        "machine_upkeep",
        _uuid("id", primary_key=True),
        _uuid("farm_id", sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        _uuid("machine_id", sa.ForeignKey("machine.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("fuel_l", sa.Numeric(10, 1), nullable=True),
        sa.Column("engine_hours", sa.Numeric(12, 1), nullable=True),
        sa.Column("parts", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        _uuid("done_by_worker_id", sa.ForeignKey("worker.id", ondelete="SET NULL"), nullable=True),
        _uuid("entered_by", sa.ForeignKey("app_user.id"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "kind IN ('refuel', 'oil_change', 'parts', 'repair')", name="upkeep_kind_known"
        ),
        sa.CheckConstraint("fuel_l IS NULL OR fuel_l > 0", name="upkeep_fuel_positive"),
        sa.CheckConstraint(
            "engine_hours IS NULL OR engine_hours >= 0", name="upkeep_engine_hours_non_negative"
        ),
        sa.CheckConstraint(
            "kind <> 'refuel' OR fuel_l IS NOT NULL", name="upkeep_refuel_has_litres"
        ),
    )
    for column in ("farm_id", "machine_id", "done_by_worker_id"):
        op.create_index(f"ix_machine_upkeep_{column}", "machine_upkeep", [column])


def downgrade() -> None:
    for column in ("farm_id", "machine_id", "done_by_worker_id"):
        op.drop_index(f"ix_machine_upkeep_{column}", table_name="machine_upkeep")
    op.drop_table("machine_upkeep")
    op.drop_index("ix_stock_move_pivot_log_id", table_name="stock_move")
    # Stock used by pivot logs goes with them (the log is the record of that use).
    op.execute("DELETE FROM stock_move WHERE pivot_log_id IS NOT NULL")
    op.drop_column("stock_move", "pivot_log_id")
    for column in ("farm_id", "log_id", "product_id"):
        op.drop_index(f"ix_pivot_log_product_{column}", table_name="pivot_log_product")
    op.drop_table("pivot_log_product")
    for column in ("farm_id", "pivot_id", "block_id", "done_by_worker_id"):
        op.drop_index(f"ix_pivot_log_{column}", table_name="pivot_log")
    op.drop_table("pivot_log")
    pivot_log_kind.drop(op.get_bind(), checkfirst=True)
    # Postgres cannot drop enum values: genset_problem stays on capture_category; notes that use
    # it become equipment notes so older code reads them.
    op.execute("UPDATE capture SET category = 'equipment' WHERE category::text = 'genset_problem'")
