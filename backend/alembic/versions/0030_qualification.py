"""people qualifications

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-01 14:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | None = None
depends_on: str | None = None

_UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "qualification",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("farm_id", _UUID, sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "worker_id", _UUID, sa.ForeignKey("worker.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=True),
        sa.Column("obtained_on", sa.Date(), nullable=False),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "kind IN ('spray_applicator','first_aid','hygiene','health_safety','other')",
            name="qualification_kind_known",
        ),
        sa.CheckConstraint(
            "expires_on IS NULL OR expires_on >= obtained_on", name="expiry_after_obtained"
        ),
    )
    op.create_index("ix_qualification_farm_id", "qualification", ["farm_id"])
    op.create_index("ix_qualification_worker_id", "qualification", ["worker_id"])


def downgrade() -> None:
    op.drop_table("qualification")
