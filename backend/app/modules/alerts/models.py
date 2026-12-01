import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class AlertSeverity(enum.StrEnum):
    info = "info"
    warning = "warning"
    critical = "critical"


class AlertState(enum.StrEnum):
    open = "open"
    acknowledged = "acknowledged"
    resolved = "resolved"


def _pg_enum(enum_cls: type[enum.StrEnum], name: str) -> Enum:
    return Enum(
        enum_cls,
        name=name,
        native_enum=True,
        values_callable=lambda choices: [choice.value for choice in choices],
    )


class Alert(Base):
    __tablename__ = "alert"
    __table_args__ = (
        # One live alert per condition; resolved ones are history.
        Index(
            "uq_alert_farm_dedupe_live",
            "farm_id",
            "dedupe_key",
            unique=True,
            postgresql_where=text("state <> 'resolved'"),
        ),
        Index("ix_alert_farm_state", "farm_id", "state"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farm.id", ondelete="CASCADE"),
        nullable=False,
    )
    block_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("block.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[AlertSeverity] = mapped_column(
        _pg_enum(AlertSeverity, "alert_severity"), nullable=False
    )
    state: Mapped[AlertState] = mapped_column(_pg_enum(AlertState, "alert_state"), nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)
    message_code: Mapped[str] = mapped_column(String(100), nullable=False)
    params: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))


class AlertSettings(Base):
    """Alert settings that are not already farm thresholds (frost/heat live in farm_thresholds)."""

    __tablename__ = "alert_settings"

    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farm.id", ondelete="CASCADE"),
        primary_key=True,
    )
    weather_stale_hours: Mapped[int] = mapped_column(
        Integer, nullable=False, default=6, server_default=text("6")
    )
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class RuleCondition(enum.StrEnum):
    above = "above"
    below = "below"
    between = "between"
    reaches = "reaches"


class RuleHorizon(enum.StrEnum):
    now = "now"
    h6 = "6"
    h12 = "12"
    h24 = "24"
    h48 = "48"
    h72 = "72"


class RuleBlocks(enum.StrEnum):
    all = "all"
    chosen = "chosen"


class RuleRepeat(enum.StrEnum):
    once_per_event = "once_per_event"
    hourly_while_active = "hourly_while_active"


class AlertRule(Base):
    """An alert rule the grower builds: parameter, condition, threshold, horizon (D-100)."""

    __tablename__ = "alert_rule"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farm.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    # A code from the parameter list in alerts.rules (not a DB enum: the list grows in code).
    parameter: Mapped[str] = mapped_column(String(40), nullable=False)
    condition: Mapped[RuleCondition] = mapped_column(
        _pg_enum(RuleCondition, "alert_rule_condition"), nullable=False
    )
    threshold: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    threshold_high: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    lasting_h: Mapped[int | None] = mapped_column(Integer, nullable=True)
    horizon: Mapped[RuleHorizon] = mapped_column(
        _pg_enum(RuleHorizon, "alert_rule_horizon"), nullable=False
    )
    blocks: Mapped[RuleBlocks] = mapped_column(
        _pg_enum(RuleBlocks, "alert_rule_blocks"), nullable=False
    )
    block_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=False, server_default=text("'{}'")
    )
    notify_user_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=False, server_default=text("'{}'")
    )
    # "app" is delivered in the app; "sms" is stored but not sent (phase 2).
    channels: Mapped[list[str]] = mapped_column(
        ARRAY(String(10)), nullable=False, server_default=text("'{app}'")
    )
    repeat: Mapped[RuleRepeat] = mapped_column(
        _pg_enum(RuleRepeat, "alert_rule_repeat"), nullable=False
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
