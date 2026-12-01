"""alert_rule

Revision ID: 0027
Revises: 0026
Create Date: 2026-11-30 18:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | None = None
depends_on: str | None = None

_CONDITION = sa.Enum("above", "below", "between", "reaches", name="alert_rule_condition")
_HORIZON = sa.Enum("now", "6", "12", "24", "48", "72", name="alert_rule_horizon")
_BLOCKS = sa.Enum("all", "chosen", name="alert_rule_blocks")
_REPEAT = sa.Enum("once_per_event", "hourly_while_active", name="alert_rule_repeat")


def upgrade() -> None:
    op.create_table(
        "alert_rule",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("parameter", sa.String(length=40), nullable=False),
        sa.Column("condition", _CONDITION, nullable=False),
        sa.Column("threshold", sa.Numeric(), nullable=False),
        sa.Column("threshold_high", sa.Numeric(), nullable=True),
        sa.Column("lasting_h", sa.Integer(), nullable=True),
        sa.Column("horizon", _HORIZON, nullable=False),
        sa.Column("blocks", _BLOCKS, nullable=False),
        sa.Column(
            "block_ids",
            postgresql.ARRAY(sa.UUID()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "notify_user_ids",
            postgresql.ARRAY(sa.UUID()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "channels",
            postgresql.ARRAY(sa.String(length=10)),
            server_default=sa.text("'{app}'"),
            nullable=False,
        ),
        sa.Column("repeat", _REPEAT, nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farm.id"],
            name=op.f("fk_alert_rule_farm_id_farm"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alert_rule")),
    )
    op.create_index(op.f("ix_alert_rule_farm_id"), "alert_rule", ["farm_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_alert_rule_farm_id"), table_name="alert_rule")
    op.drop_table("alert_rule")
    _REPEAT.drop(op.get_bind(), checkfirst=True)
    _BLOCKS.drop(op.get_bind(), checkfirst=True)
    _HORIZON.drop(op.get_bind(), checkfirst=True)
    _CONDITION.drop(op.get_bind(), checkfirst=True)
