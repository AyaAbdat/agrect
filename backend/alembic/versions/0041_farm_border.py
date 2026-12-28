"""farm border: polygon and the points it was drawn from (D-126)

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-24 10:00:00.000000

"""

import sqlalchemy as sa
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0041"
down_revision: str | None = "0040"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "farm",
        sa.Column(
            "border",
            Geometry("POLYGON", srid=4326, spatial_index=False),
            nullable=True,
        ),
    )
    op.add_column("farm", sa.Column("border_points", postgresql.JSONB(), nullable=True))
    op.add_column("farm", sa.Column("border_updated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "farm",
        sa.Column(
            "border_updated_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", name="farm_border_updated_by_fkey", ondelete="SET NULL"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_constraint("farm_border_updated_by_fkey", "farm", type_="foreignkey")
    op.drop_column("farm", "border_updated_by")
    op.drop_column("farm", "border_updated_at")
    op.drop_column("farm", "border_points")
    op.drop_column("farm", "border")
