"""product.density_kg_l: label density for L/ml products (D-128)

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-25 22:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

revision: str = "0044"
down_revision: str | None = "0043"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("product", sa.Column("density_kg_l", sa.Numeric(), nullable=True))
    op.create_check_constraint(
        op.f("ck_product_density_kg_l_positive"),
        "product",
        "density_kg_l IS NULL OR density_kg_l > 0",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_product_density_kg_l_positive"), "product", type_="check")
    op.drop_column("product", "density_kg_l")
