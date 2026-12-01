"""block map patches

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-01 16:00:00.000000

"""

import geoalchemy2
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | None = None
depends_on: str | None = None

_UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "map_patch",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("farm_id", _UUID, sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        sa.Column("block_id", _UUID, sa.ForeignKey("block.id", ondelete="CASCADE"), nullable=False),
        sa.Column("layer", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column(
            "geom",
            geoalchemy2.types.Geometry(
                geometry_type="POLYGON", srid=4326, from_text="ST_GeomFromEWKT", name="geometry"
            ),
            nullable=False,
        ),
        sa.Column("area_ha", sa.Numeric(12, 4), nullable=False),
        sa.Column("observed_on", sa.Date(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("layer IN ('weeds')", name="map_patch_layer_known"),
        sa.CheckConstraint(
            "status IN ('infested','controlled','partial','not_controlled')",
            name="map_patch_status_known",
        ),
    )
    op.create_index("ix_map_patch_farm_id", "map_patch", ["farm_id"])
    op.create_index("ix_map_patch_block_id", "map_patch", ["block_id"])


def downgrade() -> None:
    op.drop_table("map_patch")
