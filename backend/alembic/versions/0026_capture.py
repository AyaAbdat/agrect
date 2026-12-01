"""capture

Revision ID: 0026
Revises: 0025
Create Date: 2026-11-30 12:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | None = None
depends_on: str | None = None

_CATEGORY = sa.Enum(
    "pests_disease",
    "crop",
    "irrigation",
    "weather",
    "equipment",
    "labour",
    "harvest",
    name="capture_category",
)
_KIND = sa.Enum("photo", "voice", "text", name="capture_kind")
_REVIEW = sa.Enum("pending", "reviewed", name="capture_review_status")


def upgrade() -> None:
    op.create_table(
        "capture",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("block_id", sa.UUID(), nullable=True),
        sa.Column("row", sa.Text(), nullable=True),
        sa.Column("position", sa.Text(), nullable=True),
        sa.Column("category", _CATEGORY, nullable=False),
        sa.Column("kind", _KIND, nullable=False),
        sa.Column("caption", sa.Text(), nullable=True),
        sa.Column("review_status", _REVIEW, nullable=False),
        sa.Column("file_path", sa.String(length=200), nullable=True),
        sa.Column("mime", sa.String(length=100), nullable=True),
        sa.Column("bytes", sa.Integer(), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by", sa.UUID(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.ForeignKeyConstraint(
            ["block_id"],
            ["block.id"],
            name=op.f("fk_capture_block_id_block"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["app_user.id"], name=op.f("fk_capture_created_by_app_user")
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farm.id"],
            name=op.f("fk_capture_farm_id_farm"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"], ["app_user.id"], name=op.f("fk_capture_reviewed_by_app_user")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_capture")),
    )
    op.create_index(op.f("ix_capture_block_id"), "capture", ["block_id"], unique=False)
    op.create_index(op.f("ix_capture_farm_id"), "capture", ["farm_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_capture_farm_id"), table_name="capture")
    op.drop_index(op.f("ix_capture_block_id"), table_name="capture")
    op.drop_table("capture")
    _REVIEW.drop(op.get_bind(), checkfirst=True)
    _KIND.drop(op.get_bind(), checkfirst=True)
    _CATEGORY.drop(op.get_bind(), checkfirst=True)
