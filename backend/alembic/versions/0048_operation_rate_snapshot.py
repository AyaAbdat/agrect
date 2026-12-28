"""journal operations keep the jobs and rates used when they were saved (D-131)

Revision ID: 0048
Revises: 0047
Create Date: 2026-12-26 18:30:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0048"
down_revision: str | None = "0047"
branch_labels: str | None = None
depends_on: str | None = None

worker_role = postgresql.ENUM(name="worker_role", create_type=False)

# The farm-wide price per hour valid on the operation's day (PriceBook rule: latest start,
# then latest created), for people and machines without a rate of their own.
_HOUR_PRICE = """
(SELECT p.dzd_per_unit FROM price AS p
 WHERE p.farm_id = o.farm_id AND p.product_id IS NULL AND p.resource = '{resource}'
   AND p.valid_from <= o.date
 ORDER BY p.valid_from DESC, p.created_at DESC LIMIT 1)
"""
_BACKFILL_WAGES = f"""
INSERT INTO operation_wage (id, farm_id, labour_log_id, worker_id, role, dzd_per_h)
SELECT gen_random_uuid(), l.farm_id, l.id, w.id, w.role, COALESCE(
    (SELECT r.dzd_per_h FROM worker_rate AS r
     WHERE r.worker_id = w.id AND r.valid_from <= o.date
     ORDER BY r.valid_from DESC LIMIT 1),
    (SELECT r.dzd_per_h FROM worker_rate AS r
     WHERE r.farm_id = o.farm_id AND r.role = w.role AND r.valid_from <= o.date
     ORDER BY r.valid_from DESC LIMIT 1),
    {_HOUR_PRICE.format(resource="labour_h")}
)
FROM labour_log AS l
JOIN operation AS o ON o.id = l.operation_id
JOIN worker AS w ON w.id = ANY (l.worker_ids) AND w.farm_id = l.farm_id
"""  # noqa: S608
_BACKFILL_HEADS = f"""
UPDATE labour_log AS l
SET heads_dzd_per_h = {_HOUR_PRICE.format(resource="labour_h")}
FROM operation AS o
WHERE o.id = l.operation_id AND cardinality(l.worker_ids) = 0
"""  # noqa: S608
_BACKFILL_MACHINES = f"""
UPDATE machine_use AS u
SET dzd_per_h = COALESCE(
    (SELECT r.dzd_per_h FROM machine_rate AS r
     WHERE r.machine_id = u.machine_id AND r.valid_from <= o.date
     ORDER BY r.valid_from DESC LIMIT 1),
    {_HOUR_PRICE.format(resource="machine_h")}
)
FROM operation AS o
WHERE o.id = u.operation_id
"""  # noqa: S608


def upgrade() -> None:
    op.create_table(
        "operation_wage",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "farm_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("farm.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "labour_log_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("labour_log.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "worker_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("worker.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", worker_role, nullable=False),
        sa.Column("dzd_per_h", sa.Numeric(), nullable=True),
        sa.UniqueConstraint("labour_log_id", "worker_id", name="uq_operation_wage_log_worker"),
    )
    op.create_index("ix_operation_wage_farm_id", "operation_wage", ["farm_id"])
    op.create_index("ix_operation_wage_worker_id", "operation_wage", ["worker_id"])
    op.add_column("labour_log", sa.Column("heads_dzd_per_h", sa.Numeric(), nullable=True))
    op.add_column("machine_use", sa.Column("dzd_per_h", sa.Numeric(), nullable=True))
    for statement in (_BACKFILL_WAGES, _BACKFILL_HEADS, _BACKFILL_MACHINES):
        op.execute(statement)


def downgrade() -> None:
    op.drop_column("machine_use", "dzd_per_h")
    op.drop_column("labour_log", "heads_dzd_per_h")
    op.drop_table("operation_wage")
