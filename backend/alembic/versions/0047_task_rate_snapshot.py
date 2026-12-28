"""finished tasks keep the job and the rates used when they were marked done (D-130)

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-26 16:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0047"
down_revision: str | None = "0046"
branch_labels: str | None = None
depends_on: str | None = None

worker_role = postgresql.ENUM(name="worker_role", create_type=False)

_RATES = ("wage_dzd_per_h", "tractor_dzd_per_h", "implement_dzd_per_h")
_CHECKS = (
    ("task_role_when_done", "done_role IS NULL OR status = 'done'"),
    (
        "task_rates_with_job",
        "(wage_dzd_per_h IS NULL OR hours IS NOT NULL) "
        "AND (tractor_dzd_per_h IS NULL OR tractor_id IS NOT NULL) "
        "AND (implement_dzd_per_h IS NULL OR implement_id IS NOT NULL)",
    ),
)

# Same lookup as RateBook: nobody named = the owner; the latest rate on or before the day.
_BACKFILL_ROLE = """
UPDATE farm_task AS t
SET done_role = COALESCE(
    (SELECT w.role FROM worker AS w WHERE w.id = t.done_by_worker_id), 'owner'
)
WHERE t.status = 'done'
"""
_BACKFILL_WAGE = """
UPDATE farm_task AS t
SET wage_dzd_per_h = COALESCE(
    (SELECT r.dzd_per_h FROM worker_rate AS r
     WHERE r.worker_id = t.done_by_worker_id AND r.valid_from <= t.job_date
     ORDER BY r.valid_from DESC LIMIT 1),
    (SELECT r.dzd_per_h FROM worker_rate AS r
     WHERE r.farm_id = t.farm_id AND r.role = t.done_role AND r.valid_from <= t.job_date
     ORDER BY r.valid_from DESC LIMIT 1)
)
WHERE t.hours IS NOT NULL
"""
_BACKFILL_MACHINE = """
UPDATE farm_task AS t
SET {item}_dzd_per_h = (
    SELECT r.dzd_per_h FROM machine_rate AS r
    WHERE r.machine_id = t.{item}_id AND r.valid_from <= t.job_date
    ORDER BY r.valid_from DESC LIMIT 1
)
WHERE t.hours IS NOT NULL AND t.{item}_id IS NOT NULL
"""


def upgrade() -> None:
    op.add_column("farm_task", sa.Column("done_role", worker_role, nullable=True))
    for column in _RATES:
        op.add_column("farm_task", sa.Column(column, sa.Numeric(14, 2), nullable=True))
    op.execute(_BACKFILL_ROLE)
    op.execute(_BACKFILL_WAGE)
    for item in ("tractor", "implement"):
        op.execute(_BACKFILL_MACHINE.format(item=item))
    for name, condition in _CHECKS:
        op.create_check_constraint(op.f(name), "farm_task", condition)


def downgrade() -> None:
    for name, _condition in reversed(_CHECKS):
        op.drop_constraint(op.f(name), "farm_task", type_="check")
    for column in reversed(_RATES):
        op.drop_column("farm_task", column)
    op.drop_column("farm_task", "done_role")
