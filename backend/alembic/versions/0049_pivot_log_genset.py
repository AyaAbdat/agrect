"""pivot logs keep the genset and its running cost used when they were saved (D-132)

Revision ID: 0049
Revises: 0048
Create Date: 2026-12-26 21:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0049"
down_revision: str | None = "0048"
branch_labels: str | None = None
depends_on: str | None = None

# Existing logs take the pivot's current genset and its rate valid on the log's day.
_BACKFILL = """
UPDATE pivot_log AS l
SET genset_machine_id = p.genset_machine_id,
    genset_dzd_per_h = (
        SELECT r.dzd_per_h FROM machine_rate AS r
        WHERE r.machine_id = p.genset_machine_id AND r.valid_from <= l.date
        ORDER BY r.valid_from DESC LIMIT 1)
FROM pivot AS p
WHERE p.id = l.pivot_id AND p.genset_machine_id IS NOT NULL
"""


def upgrade() -> None:
    op.add_column(
        "pivot_log",
        sa.Column(
            "genset_machine_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("machine.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("pivot_log", sa.Column("genset_dzd_per_h", sa.Numeric(), nullable=True))
    op.create_index("ix_pivot_log_genset_machine_id", "pivot_log", ["genset_machine_id"])
    op.execute(_BACKFILL)


def downgrade() -> None:
    op.drop_index("ix_pivot_log_genset_machine_id", table_name="pivot_log")
    op.drop_column("pivot_log", "genset_dzd_per_h")
    op.drop_column("pivot_log", "genset_machine_id")
