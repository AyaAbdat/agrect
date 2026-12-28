"""global product catalogue and the farm products linked to it (D-137)

Revision ID: 0053
Revises: 0052
Create Date: 2026-12-28 23:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0053"
down_revision: str | None = "0052"
branch_labels: str | None = None
depends_on: str | None = None

_LISTS = (
    "composition",
    "packaging",
    "target_crops",
    "technology_claims",
    "low_confidence_fields",
    "doses",
    "sources",
)


def upgrade() -> None:
    op.create_table(
        "catalog_product",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("source_id", sa.String(120), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("brand", sa.String(255), nullable=True),
        sa.Column("product_type", sa.String(24), nullable=False),
        sa.Column("category", sa.Text(), nullable=True),
        sa.Column("subcategory", sa.Text(), nullable=True),
        sa.Column("formulation", sa.Text(), nullable=True),
        sa.Column("physical_form", sa.Text(), nullable=True),
        *(sa.Column(name, postgresql.JSONB(), nullable=False) for name in _LISTS),
        sa.Column("image_path", sa.Text(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("country_source", sa.String(40), nullable=True),
        sa.Column("search_key", sa.Text(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("source", "source_id", name="uq_catalog_product_source"),
        sa.CheckConstraint(
            "source IN ('timac','profert','preferred')", name="catalog_product_source_known"
        ),
    )
    op.add_column(
        "product",
        sa.Column(
            "catalog_product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("catalog_product.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_unique_constraint(
        "uq_product_farm_catalog", "product", ["farm_id", "catalog_product_id"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_product_farm_catalog", "product", type_="unique")
    op.drop_column("product", "catalog_product_id")
    op.drop_table("catalog_product")
