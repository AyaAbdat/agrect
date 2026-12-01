"""user profile and display units

Revision ID: 0028
Revises: 0027
Create Date: 2026-11-30 18:10:00.000000

"""

import sqlalchemy as sa

from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("app_user", sa.Column("name", sa.String(length=200), nullable=True))
    op.add_column("app_user", sa.Column("phone", sa.String(length=16), nullable=True))
    op.add_column(
        "app_user",
        sa.Column("language", sa.String(length=2), server_default=sa.text("'fr'"), nullable=False),
    )
    op.add_column(
        "app_user",
        sa.Column(
            "light_unit", sa.String(length=12), server_default=sa.text("'j_cm2'"), nullable=False
        ),
    )
    op.add_column(
        "app_user",
        sa.Column(
            "humidity_deficit_unit",
            sa.String(length=12),
            server_default=sa.text("'g_m3'"),
            nullable=False,
        ),
    )
    op.add_column(
        "app_user",
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("app_user", "version")
    op.drop_column("app_user", "humidity_deficit_unit")
    op.drop_column("app_user", "light_unit")
    op.drop_column("app_user", "language")
    op.drop_column("app_user", "phone")
    op.drop_column("app_user", "name")
