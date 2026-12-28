"""daily attendance sheet: status, times, who filled and edited it, workday times (D-136)

Revision ID: 0052
Revises: 0051
Create Date: 2026-12-28 22:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0052"
down_revision: str | None = "0051"
branch_labels: str | None = None
depends_on: str | None = None

_WORKDAY = ("workday_start", "workday_end", "late_after")
_worker_role = postgresql.ENUM(name="worker_role", create_type=False)

# A day that already has rows gets its sheet; who filled it was not recorded.
_BACKFILL_DAYS = """
INSERT INTO attendance_day (id, farm_id, date, version)
SELECT gen_random_uuid(), farm_id, date, 1 FROM attendance GROUP BY farm_id, date
"""
_BACKFILL_STATUS = (
    "UPDATE attendance SET status = CASE WHEN present THEN 'present' ELSE 'absent' END"
)
# Same lookup as RateBook.wage: the person's own rate, else the rate of their job, on the day.
_BACKFILL_ROLE = """
UPDATE attendance AS a SET role = w.role FROM worker AS w
WHERE w.id = a.worker_id AND a.present
"""
_BACKFILL_WAGE = """
UPDATE attendance AS a
SET wage_dzd_per_h = COALESCE(
    (SELECT r.dzd_per_h FROM worker_rate AS r
     WHERE r.worker_id = a.worker_id AND r.valid_from <= a.date
     ORDER BY r.valid_from DESC LIMIT 1),
    (SELECT r.dzd_per_h FROM worker_rate AS r
     WHERE r.farm_id = a.farm_id AND r.role = a.role AND r.valid_from <= a.date
     ORDER BY r.valid_from DESC LIMIT 1)
)
WHERE a.present
"""


def upgrade() -> None:
    for name in _WORKDAY:
        op.add_column("farm", sa.Column(name, sa.Time(), nullable=True))
    op.create_table(
        "attendance_day",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "farm_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("farm.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("date", sa.Date(), nullable=False),
        *(sa.Column(name, sa.Time(), nullable=True) for name in _WORKDAY),
        sa.Column(
            "filled_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("filled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "edited_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.UniqueConstraint("farm_id", "date", name="uq_attendance_day_farm_date"),
    )
    op.execute(_BACKFILL_DAYS)

    op.add_column("attendance", sa.Column("status", sa.String(12), nullable=True))
    op.add_column("attendance", sa.Column("arrival_time", sa.Time(), nullable=True))
    op.add_column("attendance", sa.Column("departure_time", sa.Time(), nullable=True))
    op.add_column("attendance", sa.Column("role", _worker_role, nullable=True))
    op.add_column("attendance", sa.Column("wage_dzd_per_h", sa.Numeric(14, 2), nullable=True))
    op.execute(_BACKFILL_STATUS)
    op.execute(_BACKFILL_ROLE)
    op.execute(_BACKFILL_WAGE)
    op.alter_column("attendance", "status", nullable=False)
    op.drop_column("attendance", "present")
    op.create_check_constraint(
        "attendance_status_known",
        "attendance",
        "status IN ('present','absent','half_day','leave')",
    )
    op.create_check_constraint(
        "attendance_times_when_there",
        "attendance",
        "status IN ('present','half_day') OR (arrival_time IS NULL AND departure_time IS NULL)",
    )


def downgrade() -> None:
    # Half days become present and leave becomes absent: the old table knew only these two.
    op.add_column("attendance", sa.Column("present", sa.Boolean(), nullable=True))
    op.execute("UPDATE attendance SET present = status IN ('present','half_day')")
    op.alter_column("attendance", "present", nullable=False)
    op.drop_constraint("attendance_times_when_there", "attendance", type_="check")
    op.drop_constraint("attendance_status_known", "attendance", type_="check")
    for name in ("wage_dzd_per_h", "role", "departure_time", "arrival_time", "status"):
        op.drop_column("attendance", name)
    op.drop_table("attendance_day")
    for name in reversed(_WORKDAY):
        op.drop_column("farm", name)
