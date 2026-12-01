"""alerts

Revision ID: 0024
Revises: 0023
Create Date: 2026-11-27 23:10:02.074502

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "alert_settings",
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("weather_stale_hours", sa.Integer(), server_default=sa.text("6"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farm.id"],
            name=op.f("fk_alert_settings_farm_id_farm"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("farm_id", name=op.f("pk_alert_settings")),
    )
    op.create_table(
        "alert",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("block_id", sa.UUID(), nullable=True),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column(
            "severity",
            sa.Enum("info", "warning", "critical", name="alert_severity"),
            nullable=False,
        ),
        sa.Column(
            "state", sa.Enum("open", "acknowledged", "resolved", name="alert_state"), nullable=False
        ),
        sa.Column("dedupe_key", sa.String(length=200), nullable=False),
        sa.Column("message_code", sa.String(length=100), nullable=False),
        sa.Column(
            "params",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_by", sa.UUID(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.ForeignKeyConstraint(
            ["acknowledged_by"], ["app_user.id"], name=op.f("fk_alert_acknowledged_by_app_user")
        ),
        sa.ForeignKeyConstraint(
            ["block_id"], ["block.id"], name=op.f("fk_alert_block_id_block"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"], ["farm.id"], name=op.f("fk_alert_farm_id_farm"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alert")),
    )
    op.create_index(op.f("ix_alert_block_id"), "alert", ["block_id"], unique=False)
    op.create_index("ix_alert_farm_state", "alert", ["farm_id", "state"], unique=False)
    op.create_index(
        "uq_alert_farm_dedupe_live",
        "alert",
        ["farm_id", "dedupe_key"],
        unique=True,
        postgresql_where=sa.text("state <> 'resolved'"),
    )
    op.add_column("product", sa.Column("min_stock", sa.Numeric(), nullable=True))


def downgrade() -> None:
    op.drop_column("product", "min_stock")
    op.drop_index(
        "uq_alert_farm_dedupe_live",
        table_name="alert",
        postgresql_where=sa.text("state <> 'resolved'"),
    )
    op.drop_index("ix_alert_farm_state", table_name="alert")
    op.drop_index(op.f("ix_alert_block_id"), table_name="alert")
    op.drop_table("alert")
    op.drop_table("alert_settings")
    sa.Enum(name="alert_state").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="alert_severity").drop(op.get_bind(), checkfirst=True)
