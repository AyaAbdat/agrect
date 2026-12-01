from __future__ import annotations

import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, Field

from app.modules.alerts.models import (
    AlertSeverity,
    AlertState,
    RuleBlocks,
    RuleCondition,
    RuleHorizon,
    RuleRepeat,
)
from app.modules.operations.schemas import ApiModel, OptionalDecimal


class RuleChannel(enum.StrEnum):
    app = "app"
    sms = "sms"  # stored, not sent (phase 2)


class AlertOut(ApiModel):
    id: uuid.UUID
    farm_id: uuid.UUID
    block_id: uuid.UUID | None
    kind: str
    severity: AlertSeverity
    state: AlertState
    dedupe_key: str
    message_code: str
    params: dict[str, Any]
    first_seen: datetime
    last_seen: datetime
    acknowledged_at: datetime | None
    acknowledged_by: uuid.UUID | None
    resolved_at: datetime | None
    version: int
    source: Literal["calculated"] = "calculated"


class AlertListOut(ApiModel):
    alerts: list[AlertOut]


class AlertCountOut(ApiModel):
    """Open alerts by severity (acknowledged and resolved are not counted)."""

    critical: int
    warning: int
    info: int
    total: int


class AlertSettingsIn(BaseModel):
    frost_threshold_c: OptionalDecimal = None
    heat_threshold_c: OptionalDecimal = None
    weather_stale_hours: int = Field(ge=1, le=168)


class AlertSettingsOut(ApiModel):
    frost_threshold_c: Decimal | None
    frost_threshold_effective_c: Decimal
    frost_threshold_source: Literal["definition", "entered"]
    heat_threshold_c: Decimal | None
    weather_stale_hours: int
    version: int


# --- grower rules (D-100) ----------------------------------------------------------


def _horizon_text(value: object) -> object:
    """Accept 6 as well as "6" for a horizon."""
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return value


HorizonIn = Annotated[RuleHorizon, BeforeValidator(_horizon_text)]


class RuleParameterOut(ApiModel):
    code: str
    unit: str | None
    scope: Literal["farm", "block"]
    horizons: list[RuleHorizon]
    available: bool


class RuleTemplateOut(ApiModel):
    """A starting point only: the grower sets every threshold (none is shipped)."""

    code: str
    parameter: str
    condition: RuleCondition
    horizon: RuleHorizon
    available: bool


class AlertRuleIn(BaseModel):
    name: str | None = None
    parameter: str | None = None
    condition: RuleCondition
    threshold: OptionalDecimal = None
    threshold_high: OptionalDecimal = None
    lasting_h: int | None = Field(default=None, ge=1, le=72)
    horizon: HorizonIn
    blocks: RuleBlocks = RuleBlocks.all
    block_ids: list[uuid.UUID] = []
    notify_user_ids: list[uuid.UUID] | None = None
    channels: list[RuleChannel] = Field(default=[RuleChannel.app], min_length=1)
    repeat: RuleRepeat = RuleRepeat.once_per_event
    enabled: bool = True


class AlertRulePatch(BaseModel):
    """Fields left out are unchanged."""

    name: str | None = None
    parameter: str | None = None
    condition: RuleCondition | None = None
    threshold: OptionalDecimal = None
    threshold_high: OptionalDecimal = None
    lasting_h: int | None = Field(default=None, ge=1, le=72)
    horizon: HorizonIn | None = None
    blocks: RuleBlocks | None = None
    block_ids: list[uuid.UUID] | None = None
    notify_user_ids: list[uuid.UUID] | None = None
    channels: list[RuleChannel] | None = Field(default=None, min_length=1)
    repeat: RuleRepeat | None = None
    enabled: bool | None = None


class AlertRuleOut(ApiModel):
    id: uuid.UUID
    name: str
    parameter: str
    unit: str | None
    condition: RuleCondition
    threshold: Decimal
    threshold_high: Decimal | None
    lasting_h: int | None
    horizon: RuleHorizon
    blocks: RuleBlocks
    block_ids: list[uuid.UUID]
    notify_user_ids: list[uuid.UUID]
    channels: list[RuleChannel]
    repeat: RuleRepeat
    enabled: bool
    version: int
    created_at: datetime
    updated_at: datetime


class AlertRuleListOut(ApiModel):
    rules: list[AlertRuleOut]
