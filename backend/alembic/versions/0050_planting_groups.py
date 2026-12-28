"""planting fields by crop group and the cuts log of perennial forage (D-134)

Revision ID: 0050
Revises: 0049
Create Date: 2026-12-27 20:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0050"
down_revision: str | None = "0049"
branch_labels: str | None = None
depends_on: str | None = None

# The catalogue had only these five crops; kind decides for any other row.
_BACKFILL_GROUP = """
UPDATE crop SET crop_group = CASE
    WHEN code IN ('table_grape', 'apple', 'olive') THEN 'tree_vine'
    WHEN code IN ('wheat', 'barley') THEN 'cereal'
    WHEN kind = 'perennial' THEN 'tree_vine'
    ELSE 'cereal'
END
"""

_PLANTING_COLUMNS = (
    ("sowing_date", sa.Date()),
    ("seeding_rate_kg_ha", sa.Numeric(8, 2)),
    ("planting_date_mode", sa.String(8)),
    ("planting_date", sa.Date()),
    ("forage_cycle", sa.String(12)),
    ("establishment_year", sa.Integer()),
    ("vegetable_setting", sa.String(12)),
    ("establishment", sa.String(16)),
    ("transplant_date", sa.Date()),
    ("plants_per_ha", sa.Integer()),
    ("plant_spacing_m", sa.Numeric(6, 3)),
    ("plant_density_plants_ha", sa.Numeric(12, 2)),
)

_PLANTING_CHECKS = (
    (
        "ck_planting_date_mode_known",
        "planting_date_mode IS NULL OR planting_date_mode IN ('season', 'exact')",
    ),
    (
        "ck_planting_forage_cycle_known",
        "forage_cycle IS NULL OR forage_cycle IN ('annual', 'perennial')",
    ),
    (
        "ck_planting_vegetable_setting_known",
        "vegetable_setting IS NULL OR vegetable_setting IN ('open_field', 'greenhouse')",
    ),
    (
        "ck_planting_establishment_known",
        "establishment IS NULL OR establishment IN ('direct_seeding', 'transplanting')",
    ),
    (
        "ck_planting_seeding_rate_positive",
        "seeding_rate_kg_ha IS NULL OR seeding_rate_kg_ha > 0",
    ),
    ("ck_planting_plants_per_ha_positive", "plants_per_ha IS NULL OR plants_per_ha > 0"),
    ("ck_planting_plant_spacing_positive", "plant_spacing_m IS NULL OR plant_spacing_m > 0"),
)


def upgrade() -> None:
    op.add_column("crop", sa.Column("crop_group", sa.String(12), nullable=True))
    op.execute(_BACKFILL_GROUP)
    op.alter_column("crop", "crop_group", nullable=False)
    op.create_check_constraint(
        op.f("ck_crop_group_known"),
        "crop",
        "crop_group IN ('cereal', 'tree_vine', 'forage', 'vegetable', 'industrial')",
    )

    # Existing plantings keep every value they have; the new columns start empty.
    for name, kind in _PLANTING_COLUMNS:
        op.add_column("planting", sa.Column(name, kind, nullable=True))
    for name, condition in _PLANTING_CHECKS:
        op.create_check_constraint(op.f(name), "planting", condition)

    op.create_table(
        "forage_cut",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("block_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("done_by_worker_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"], ["farm.id"], name=op.f("fk_forage_cut_farm_id_farm"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["block_id"],
            ["block.id"],
            name=op.f("fk_forage_cut_block_id_block"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["done_by_worker_id"],
            ["worker.id"],
            name=op.f("fk_forage_cut_done_by_worker_id_worker"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["app_user.id"], name=op.f("fk_forage_cut_user_id_app_user")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_forage_cut")),
    )
    op.create_index(op.f("ix_forage_cut_farm_id"), "forage_cut", ["farm_id"])
    op.create_index(op.f("ix_forage_cut_block_id"), "forage_cut", ["block_id"])


def downgrade() -> None:
    """Drops the new columns and the cuts log with their data. Crops added to the catalogue
    after 0049 stay as rows without a group."""
    op.drop_index(op.f("ix_forage_cut_block_id"), table_name="forage_cut")
    op.drop_index(op.f("ix_forage_cut_farm_id"), table_name="forage_cut")
    op.drop_table("forage_cut")
    for name, _condition in reversed(_PLANTING_CHECKS):
        op.drop_constraint(op.f(name), "planting", type_="check")
    for name, _kind in reversed(_PLANTING_COLUMNS):
        op.drop_column("planting", name)
    op.drop_constraint(op.f("ck_crop_group_known"), "crop", type_="check")
    op.drop_column("crop", "crop_group")
