"""compliance records

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-01 17:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | None = None
depends_on: str | None = None

_UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "compliance_record",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("farm_id", _UUID, sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        sa.Column("record_type", sa.String(length=16), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("block_id", _UUID, sa.ForeignKey("block.id", ondelete="SET NULL"), nullable=True),
        sa.Column("record_date", sa.Date(), nullable=True),
        sa.Column("due_on", sa.Date(), nullable=True),
        sa.Column("result", sa.String(length=8), nullable=True),
        sa.Column("provider", sa.String(length=200), nullable=True),
        sa.Column("version_label", sa.String(length=40), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("file_path", sa.String(length=255), nullable=True),
        sa.Column("mime", sa.String(length=64), nullable=True),
        sa.Column("bytes", sa.Integer(), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "record_type IN ('document','lab_analysis','equipment_check')",
            name="compliance_record_type_known",
        ),
        sa.CheckConstraint("result IS NULL OR result IN ('pass','fail')", name="result_known"),
    )
    op.create_index("ix_compliance_record_farm_id", "compliance_record", ["farm_id"])
    op.create_index("ix_compliance_record_block_id", "compliance_record", ["block_id"])


def downgrade() -> None:
    op.drop_table("compliance_record")
