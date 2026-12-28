"""cost settings: count switches, machine category and rates, wage rates, job details (D-129)

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-26 14:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0046"
down_revision: str | None = "0045"
branch_labels: str | None = None
depends_on: str | None = None

worker_role = postgresql.ENUM(name="worker_role", create_type=False)

_MACHINE_COLUMNS = (
    "category",
    "fuel_type",
    "assigned_block_id",
    "working_width_m",
    "wear_parts",
    "next_service_h",
    "purchase_dzd",
    "purchase_date",
    "reading_set_at",
)
_MACHINE_CHECKS = (
    ("machine_category_known", "category IN ('powered', 'implement')"),
    (
        "machine_fuel_type_known",
        "fuel_type IS NULL OR fuel_type IN ('diesel', 'petrol', 'gas', 'electric')",
    ),
    ("machine_working_width_positive", "working_width_m IS NULL OR working_width_m > 0"),
    ("machine_next_service_non_negative", "next_service_h IS NULL OR next_service_h >= 0"),
    ("machine_purchase_non_negative", "purchase_dzd IS NULL OR purchase_dzd >= 0"),
    (
        "machine_implement_no_engine",
        "category <> 'implement' OR (engine_hours_reading IS NULL AND reading_date IS NULL "
        "AND fuel_type IS NULL AND next_service_h IS NULL)",
    ),
)


def _uuid(name: str, *args: object, **kw: object) -> sa.Column:
    return sa.Column(name, postgresql.UUID(as_uuid=True), *args, **kw)


def _stamps() -> list[sa.Column]:
    return [
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    # The new value is not used in this transaction, so ADD VALUE is safe here.
    op.execute("ALTER TYPE cost_ref_kind ADD VALUE IF NOT EXISTS 'task'")

    for column in ("count_labour", "count_equipment"):
        op.add_column(
            "farm",
            sa.Column(column, sa.Boolean(), server_default=sa.text("true"), nullable=False),
        )

    # Existing machines are powered.
    op.add_column(
        "machine",
        sa.Column("category", sa.String(12), server_default=sa.text("'powered'"), nullable=False),
    )
    op.add_column("machine", sa.Column("fuel_type", sa.String(12), nullable=True))
    op.add_column(
        "machine",
        _uuid("assigned_block_id", sa.ForeignKey("block.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("machine", sa.Column("working_width_m", sa.Numeric(6, 2), nullable=True))
    op.add_column("machine", sa.Column("wear_parts", sa.Text(), nullable=True))
    op.add_column("machine", sa.Column("next_service_h", sa.Numeric(12, 1), nullable=True))
    op.add_column("machine", sa.Column("purchase_dzd", sa.Numeric(14, 2), nullable=True))
    op.add_column("machine", sa.Column("purchase_date", sa.Date(), nullable=True))
    op.add_column("machine", sa.Column("reading_set_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_machine_assigned_block_id", "machine", ["assigned_block_id"])
    for name, condition in _MACHINE_CHECKS:
        op.create_check_constraint(op.f(name), "machine", condition)

    op.create_table(
        "machine_rate",
        _uuid("id", primary_key=True),
        _uuid("farm_id", sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        _uuid("machine_id", sa.ForeignKey("machine.id", ondelete="CASCADE"), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("dzd_per_h", sa.Numeric(14, 2), nullable=False),
        *_stamps(),
        sa.CheckConstraint("dzd_per_h > 0", name=op.f("machine_rate_positive")),
        sa.UniqueConstraint("machine_id", "valid_from", name="uq_machine_rate_machine_valid_from"),
    )
    op.create_index("ix_machine_rate_farm_id", "machine_rate", ["farm_id"])

    op.create_table(
        "worker_rate",
        _uuid("id", primary_key=True),
        _uuid("farm_id", sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        _uuid("worker_id", sa.ForeignKey("worker.id", ondelete="CASCADE"), nullable=True),
        sa.Column("role", worker_role, nullable=True),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("dzd_per_h", sa.Numeric(14, 2), nullable=False),
        *_stamps(),
        sa.CheckConstraint("dzd_per_h > 0", name=op.f("worker_rate_positive")),
        sa.CheckConstraint(
            "(worker_id IS NULL) <> (role IS NULL)", name=op.f("worker_rate_person_or_job")
        ),
        sa.UniqueConstraint("worker_id", "valid_from", name="uq_worker_rate_worker_valid_from"),
        sa.UniqueConstraint("farm_id", "role", "valid_from", name="uq_worker_rate_role_valid_from"),
    )
    op.create_index("ix_worker_rate_farm_id", "worker_rate", ["farm_id"])

    # A job on a finished task: when, how long, tractor and implement.
    op.add_column("farm_task", sa.Column("job_date", sa.Date(), nullable=True))
    op.add_column("farm_task", sa.Column("hours", sa.Numeric(6, 2), nullable=True))
    for column in ("tractor_id", "implement_id"):
        op.add_column("farm_task", _uuid(column, sa.ForeignKey("machine.id"), nullable=True))
        op.create_index(f"ix_farm_task_{column}", "farm_task", [column])
    op.create_check_constraint(
        op.f("task_hours_positive"), "farm_task", "hours IS NULL OR hours > 0"
    )
    op.create_check_constraint(
        op.f("task_job_complete"),
        "farm_task",
        "(hours IS NULL AND job_date IS NULL AND tractor_id IS NULL AND implement_id IS NULL) "
        "OR (hours IS NOT NULL AND job_date IS NOT NULL AND status = 'done')",
    )

    # A job may have no block: its cost then belongs to the farm.
    op.alter_column("cost_line", "block_id", existing_type=postgresql.UUID(), nullable=True)


def downgrade() -> None:
    # Cost lines of jobs go with the job details they were calculated from. Postgres cannot
    # drop enum values: 'task' stays on cost_ref_kind, unused.
    op.execute("DELETE FROM cost_line WHERE ref_kind::text = 'task' OR block_id IS NULL")
    op.alter_column("cost_line", "block_id", existing_type=postgresql.UUID(), nullable=False)
    op.drop_constraint(op.f("task_job_complete"), "farm_task", type_="check")
    op.drop_constraint(op.f("task_hours_positive"), "farm_task", type_="check")
    for column in ("implement_id", "tractor_id"):
        op.drop_index(f"ix_farm_task_{column}", table_name="farm_task")
        op.drop_column("farm_task", column)
    op.drop_column("farm_task", "hours")
    op.drop_column("farm_task", "job_date")
    op.drop_table("worker_rate")
    op.drop_table("machine_rate")
    for name, _condition in reversed(_MACHINE_CHECKS):
        op.drop_constraint(op.f(name), "machine", type_="check")
    op.drop_index("ix_machine_assigned_block_id", table_name="machine")
    for column in reversed(_MACHINE_COLUMNS):
        op.drop_column("machine", column)
    for column in ("count_equipment", "count_labour"):
        op.drop_column("farm", column)
