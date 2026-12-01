"""crop plan target yield, protocols and sign-offs

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-01 18:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | None = None
depends_on: str | None = None

_UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.add_column("crop_plan", sa.Column("target_yield_kg_ha", sa.Numeric(), nullable=True))
    op.create_table(
        "protocol",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("farm_id", _UUID, sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        sa.Column("block_id", _UUID, sa.ForeignKey("block.id", ondelete="SET NULL"), nullable=True),
        sa.Column("job", sa.String(length=200), nullable=False),
        sa.Column("rules", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_protocol_farm_id", "protocol", ["farm_id"])
    op.create_index("ix_protocol_block_id", "protocol", ["block_id"])
    op.create_table(
        "protocol_signoff",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column(
            "protocol_id",
            _UUID,
            sa.ForeignKey("protocol.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "worker_id", _UUID, sa.ForeignKey("worker.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("signed_on", sa.Date(), nullable=False),
        sa.UniqueConstraint("protocol_id", "worker_id"),
    )
    op.create_index("ix_protocol_signoff_protocol_id", "protocol_signoff", ["protocol_id"])


def downgrade() -> None:
    op.drop_table("protocol_signoff")
    op.drop_table("protocol")
    op.drop_column("crop_plan", "target_yield_kg_ha")
