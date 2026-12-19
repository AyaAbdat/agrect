"""admin clients: farm workspaces, last sign-in

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-19 22:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "farm",
        sa.Column("workspaces", sa.String(12), server_default=sa.text("'farm'"), nullable=False),
    )
    op.create_check_constraint(
        "farm_workspaces_known", "farm", "workspaces IN ('farm','greenhouse','both')"
    )
    op.add_column("app_user", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("app_user", "last_login_at")
    op.drop_constraint("farm_workspaces_known", "farm", type_="check")
    op.drop_column("farm", "workspaces")
