"""multi-user access: admin, farm suspension and logo, worker login and access, invites

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-19 20:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | None = None
depends_on: str | None = None

_UUID = postgresql.UUID(as_uuid=True)
_NEW_JOBS = (
    "irrigation_technician",
    "pivot_operator",
    "electrical_technician",
    "mechanic",
    "worker",
)


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for job in _NEW_JOBS:
            op.execute(f"ALTER TYPE worker_role ADD VALUE IF NOT EXISTS '{job}'")

    op.add_column(
        "app_user",
        sa.Column("is_admin", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("app_user", sa.Column("photo_path", sa.String(255), nullable=True))
    op.add_column("app_user", sa.Column("photo_mime", sa.String(64), nullable=True))

    op.add_column("farm", sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("farm", sa.Column("logo_path", sa.String(255), nullable=True))
    op.add_column("farm", sa.Column("logo_mime", sa.String(64), nullable=True))

    op.add_column(
        "worker",
        sa.Column(
            "user_id", _UUID, sa.ForeignKey("app_user.id", ondelete="SET NULL"), nullable=True
        ),
    )
    op.create_index("ix_worker_user_id", "worker", ["user_id"])
    op.create_unique_constraint("uq_worker_farm_id_user_id", "worker", ["farm_id", "user_id"])
    op.add_column("worker", sa.Column("email", sa.String(320), nullable=True))
    op.add_column("worker", sa.Column("first_name", sa.String(100), nullable=True))
    op.add_column("worker", sa.Column("last_name", sa.String(100), nullable=True))
    op.add_column(
        "worker",
        sa.Column("status", sa.String(12), server_default=sa.text("'no_app'"), nullable=False),
    )
    op.create_check_constraint(
        "worker_status_known", "worker", "status IN ('no_app','invited','active','removed')"
    )
    op.add_column(
        "worker",
        sa.Column(
            "parts", postgresql.ARRAY(sa.String(32)), server_default=sa.text("'{}'"), nullable=False
        ),
    )
    op.add_column(
        "worker",
        sa.Column("all_blocks", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column(
        "worker",
        sa.Column(
            "block_ids", postgresql.ARRAY(_UUID), server_default=sa.text("'{}'"), nullable=False
        ),
    )
    op.add_column(
        "worker",
        sa.Column("can_add", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "worker",
        sa.Column(
            "actions",
            postgresql.ARRAY(sa.String(32)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.add_column(
        "worker",
        sa.Column(
            "money", postgresql.ARRAY(sa.String(32)), server_default=sa.text("'{}'"), nullable=False
        ),
    )
    op.add_column("worker", sa.Column("photo_path", sa.String(255), nullable=True))
    op.add_column("worker", sa.Column("photo_mime", sa.String(64), nullable=True))
    op.add_column(
        "worker",
        sa.Column(
            "created_by", _UUID, sa.ForeignKey("app_user.id", ondelete="SET NULL"), nullable=True
        ),
    )

    op.create_table(
        "worker_invite",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("farm_id", _UUID, sa.ForeignKey("farm.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "worker_id", _UUID, sa.ForeignKey("worker.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by", _UUID, sa.ForeignKey("app_user.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_worker_invite_farm_id", "worker_invite", ["farm_id"])
    op.create_index("ix_worker_invite_worker_id", "worker_invite", ["worker_id"])

    op.create_table(
        "password_reset",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column(
            "user_id", _UUID, sa.ForeignKey("app_user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_password_reset_user_id", "password_reset", ["user_id"])


def downgrade() -> None:
    op.drop_table("password_reset")
    op.drop_table("worker_invite")
    for col in (
        "created_by",
        "photo_mime",
        "photo_path",
        "money",
        "actions",
        "can_add",
        "block_ids",
        "all_blocks",
        "parts",
    ):
        op.drop_column("worker", col)
    op.drop_constraint("worker_status_known", "worker", type_="check")
    for col in ("status", "last_name", "first_name", "email"):
        op.drop_column("worker", col)
    op.drop_constraint("uq_worker_farm_id_user_id", "worker", type_="unique")
    op.drop_index("ix_worker_user_id", table_name="worker")
    op.drop_column("worker", "user_id")
    for col in ("logo_mime", "logo_path", "suspended_at"):
        op.drop_column("farm", col)
    for col in ("photo_mime", "photo_path", "is_admin"):
        op.drop_column("app_user", col)
    # Enum values added to worker_role cannot be removed in PostgreSQL; they stay.
