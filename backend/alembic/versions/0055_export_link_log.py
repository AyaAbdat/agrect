"""export links: 24 hours, revoke, amounts choice and a lasting log (D-138)

Revision ID: 0055
Revises: 0054
Create Date: 2026-12-30 09:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0055"
down_revision: str | None = "0054"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Links made before the choice existed held every amount their maker could see.
    op.add_column(
        "export_link",
        sa.Column("include_amounts", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.alter_column("export_link", "include_amounts", server_default=None)
    op.add_column("export_link", sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "export_link",
        sa.Column(
            "revoked_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "export_link",
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    # The row stays as the log; only the file goes when the link ends.
    op.alter_column("export_link", "content", existing_type=sa.LargeBinary(), nullable=True)
    op.execute(
        "UPDATE export_link SET expires_at = LEAST(expires_at, created_at + interval '24 hours')"
    )


def downgrade() -> None:
    # Ended links have no file any more, and the older table cannot hold them. A revoked link
    # must not work again either.
    op.execute("DELETE FROM export_link WHERE content IS NULL OR revoked_at IS NOT NULL")
    op.alter_column("export_link", "content", existing_type=sa.LargeBinary(), nullable=False)
    op.drop_column("export_link", "version")
    op.drop_column("export_link", "revoked_by")
    op.drop_column("export_link", "revoked_at")
    op.drop_column("export_link", "include_amounts")
