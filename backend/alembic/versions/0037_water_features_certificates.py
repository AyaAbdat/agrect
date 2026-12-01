"""water permits, farm map features, qualification certificate files

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-01 23:30:00.000000

"""

import geoalchemy2
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | None = None
depends_on: str | None = None

_UUID = postgresql.UUID(as_uuid=True)


def _file_columns() -> list[sa.Column]:
    return [
        sa.Column("file_path", sa.String(length=255), nullable=True),
        sa.Column("mime", sa.String(length=64), nullable=True),
        sa.Column("bytes", sa.Integer(), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
    ]


def _tail() -> list[sa.Column]:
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
    for value in ("well", "canal", "other"):
        op.execute(f"ALTER TYPE water_source_kind ADD VALUE IF NOT EXISTS '{value}'")
    op.create_table(
        "water_permit",
        sa.Column(
            "water_source_id",
            _UUID,
            sa.ForeignKey("water_source.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("farm_id", _UUID, sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        sa.Column("permit_needed", sa.String(length=8), nullable=True),
        sa.Column("permit_expires_on", sa.Date(), nullable=True),
        sa.Column("allowed_m3", sa.Numeric(14, 2), nullable=True),
        sa.Column("allowed_per", sa.String(length=8), nullable=True),
        sa.Column("conditions", sa.Text(), nullable=True),
        *_file_columns(),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "permit_needed IS NULL OR permit_needed IN ('yes','no','unsure')",
            name="water_permit_needed_known",
        ),
        sa.CheckConstraint(
            "allowed_per IS NULL OR allowed_per IN ('year','season','month')",
            name="water_allowed_per_known",
        ),
        sa.CheckConstraint(
            "allowed_m3 IS NULL OR allowed_m3 >= 0", name="water_allowed_non_negative"
        ),
    )
    op.create_index("ix_water_permit_farm_id", "water_permit", ["farm_id"])
    op.create_table(
        "farm_feature",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("farm_id", _UUID, sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=True),
        sa.Column(
            "geom",
            geoalchemy2.types.Geometry(
                geometry_type="GEOMETRY", srid=4326, from_text="ST_GeomFromEWKT", name="geometry"
            ),
            nullable=False,
        ),
        sa.Column("area_ha", sa.Numeric(12, 4), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        *_file_columns(),
        *_tail(),
        sa.CheckConstraint(
            "kind IN ('water_source','chemical_store','fertiliser_store','fuel_tank','building',"
            "'worker_facilities','buffer_zone','non_crop_area')",
            name="farm_feature_kind_known",
        ),
    )
    op.create_index("ix_farm_feature_farm_id", "farm_feature", ["farm_id"])
    for column in _file_columns():
        op.add_column("qualification", column)


def downgrade() -> None:
    for name in ("sha256", "bytes", "mime", "file_path"):
        op.drop_column("qualification", name)
    op.drop_table("farm_feature")
    op.drop_table("water_permit")
    # Enum values added to water_source_kind stay (PostgreSQL cannot drop them).
