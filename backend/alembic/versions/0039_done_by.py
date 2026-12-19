"""done by: the person who did the work on each record

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-19 21:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | None = None
depends_on: str | None = None

TABLES = (
    "operation",
    "irrigation_event",
    "soil_check",
    "farm_task",
    "capture",
    "trap_count",
    "harvest_entry",
    "maintenance",
)


def upgrade() -> None:
    for table in TABLES:
        op.add_column(
            table,
            sa.Column(
                "done_by_worker_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("worker.id", ondelete="SET NULL"),
                nullable=True,
            ),
        )
        op.create_index(f"ix_{table}_done_by_worker_id", table, ["done_by_worker_id"])
    # soil checks and maintenance had no "entered by" yet.
    for table in ("soil_check", "maintenance"):
        op.add_column(
            table,
            sa.Column(
                "entered_by",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("app_user.id", ondelete="SET NULL"),
                nullable=True,
            ),
        )


def downgrade() -> None:
    for table in ("soil_check", "maintenance"):
        op.drop_column(table, "entered_by")
    for table in TABLES:
        op.drop_index(f"ix_{table}_done_by_worker_id", table_name=table)
        op.drop_column(table, "done_by_worker_id")
