"""captures keep the location added by the person (D-135)

Revision ID: 0051
Revises: 0050
Create Date: 2026-12-28 21:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

revision: str = "0051"
down_revision: str | None = "0050"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("capture", sa.Column("lat", sa.Numeric(9, 6), nullable=True))
    op.add_column("capture", sa.Column("lon", sa.Numeric(9, 6), nullable=True))
    op.add_column("capture", sa.Column("accuracy_m", sa.Numeric(10, 1), nullable=True))
    op.create_check_constraint(
        "ck_capture_location",
        "capture",
        "(lat IS NULL) = (lon IS NULL) AND (accuracy_m IS NULL OR lat IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_capture_location", "capture", type_="check")
    op.drop_column("capture", "accuracy_m")
    op.drop_column("capture", "lon")
    op.drop_column("capture", "lat")
