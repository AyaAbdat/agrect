"""pivot log snapshot: net area and product label values used at save time (P2d-fix)

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-26 10:00:00.000000

Existing logs are backfilled from the current block net area and product values, which is
what they were showing until now.
"""

import sqlalchemy as sa

from alembic import op

revision: str = "0045"
down_revision: str | None = "0044"
branch_labels: str | None = None
depends_on: str | None = None

_PRODUCT_COLUMNS = ("density_kg_l", "nutrient_n_pct", "nutrient_p2o5_pct", "nutrient_k2o_pct")


def upgrade() -> None:
    op.add_column("pivot_log", sa.Column("net_area_ha", sa.Numeric(), nullable=True))
    for column in _PRODUCT_COLUMNS:
        op.add_column("pivot_log_product", sa.Column(column, sa.Numeric(), nullable=True))
    op.execute(
        "UPDATE pivot_log SET net_area_ha = block.net_area_ha "
        "FROM block WHERE block.id = pivot_log.block_id"
    )
    op.execute(
        "UPDATE pivot_log_product SET "
        "density_kg_l = product.density_kg_l, "
        "nutrient_n_pct = product.nutrient_n_pct, "
        "nutrient_p2o5_pct = product.nutrient_p2o5_pct, "
        "nutrient_k2o_pct = product.nutrient_k2o_pct "
        "FROM product WHERE product.id = pivot_log_product.product_id"
    )


def downgrade() -> None:
    for column in reversed(_PRODUCT_COLUMNS):
        op.drop_column("pivot_log_product", column)
    op.drop_column("pivot_log", "net_area_ha")
