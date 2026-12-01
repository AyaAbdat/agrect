"""Grower alert rules (Weather › Alerts): parameter list, templates, CRUD, evaluation (D-100).

No threshold is shipped: templates name a parameter, a condition and a horizon, and
the grower sets every number. Evaluation reads stored weather hours, degree days
and chill portions only, and returns candidates for ``evaluate_farm``.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.alerts import calc
from app.modules.alerts.models import (
    AlertRule,
    RuleBlocks,
    RuleCondition,
    RuleHorizon,
    RuleRepeat,
)
from app.modules.alerts.schemas import (
    AlertRuleIn,
    AlertRuleListOut,
    AlertRuleOut,
    AlertRulePatch,
    RuleChannel,
    RuleParameterOut,
    RuleTemplateOut,
)
from app.modules.alerts.trigger import schedule_evaluation
from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.registry.models import Block, BlockStatus
from app.modules.weather import calc as weather_calc
from app.modules.weather import service as weather
from app.modules.weather.models import FarmThresholds, WeatherHourly

NAME_MAX = 200
# Hourly values are read from now − 72 h (longest lasting_h for "now") to now + 72 h.
HOURS_SPAN = timedelta(hours=72)

_NOW = (RuleHorizon.now,)
_AHEAD = (RuleHorizon.h6, RuleHorizon.h12, RuleHorizon.h24, RuleHorizon.h48, RuleHorizon.h72)
_ALL = (*_NOW, *_AHEAD)


@dataclass(frozen=True)
class RuleParameter:
    code: str
    unit: str | None
    scope: str  # farm | block
    horizons: tuple[RuleHorizon, ...]
    # Hourly column for hourly parameters; None for totals.
    hourly_field: str | None = None
    available: bool = True


PARAMETERS: tuple[RuleParameter, ...] = (
    RuleParameter("air_temp", "degc", "farm", _ALL, "temp_c"),
    RuleParameter("heat_hours", "h", "farm", _AHEAD),
    RuleParameter("vpd", "kpa", "farm", _ALL, "vpd_kpa"),
    RuleParameter("wind_speed", "m_s", "farm", _ALL, "wind_ms"),
    RuleParameter("wind_gust", "m_s", "farm", _ALL, "gust_ms"),
    RuleParameter("rain_forecast", "mm", "farm", _AHEAD),
    RuleParameter("gdd_total", "degc_day", "block", _NOW),
    RuleParameter("chill_total", "portions", "farm", _NOW),
    # No weather station yet (D-005): listed, not available.
    RuleParameter("leaf_wetness", None, "farm", _NOW, available=False),
    RuleParameter("station_status", "h", "farm", _NOW, available=False),
)
_BY_CODE = {parameter.code: parameter for parameter in PARAMETERS}


@dataclass(frozen=True)
class RuleTemplate:
    code: str
    parameter: str
    condition: RuleCondition
    horizon: RuleHorizon


_A, _B, _R = RuleCondition.above, RuleCondition.below, RuleCondition.reaches
TEMPLATES: tuple[RuleTemplate, ...] = (
    RuleTemplate("frost_risk", "air_temp", _B, RuleHorizon.h24),
    RuleTemplate("heat", "air_temp", _A, RuleHorizon.h24),
    RuleTemplate("high_vpd", "vpd", _A, RuleHorizon.now),
    RuleTemplate("strong_wind", "wind_gust", _A, RuleHorizon.h24),
    RuleTemplate("rain_coming", "rain_forecast", _A, RuleHorizon.h24),
    RuleTemplate("wet_leaves", "leaf_wetness", _A, RuleHorizon.now),
    RuleTemplate("gdd_target", "gdd_total", _R, RuleHorizon.now),
    RuleTemplate("chill_target", "chill_total", _R, RuleHorizon.now),
    RuleTemplate("station_offline", "station_status", _R, RuleHorizon.now),
)


def list_parameters() -> list[RuleParameterOut]:
    return [
        RuleParameterOut(
            code=parameter.code,
            unit=parameter.unit,
            scope=parameter.scope,  # type: ignore[arg-type]
            horizons=list(parameter.horizons),
            available=parameter.available,
        )
        for parameter in PARAMETERS
    ]


def list_templates() -> list[RuleTemplateOut]:
    return [
        RuleTemplateOut(
            code=template.code,
            parameter=template.parameter,
            condition=template.condition,
            horizon=template.horizon,
            available=_BY_CODE[template.parameter].available,
        )
        for template in TEMPLATES
    ]


# --- CRUD ----------------------------------------------------------------------------


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    token = if_match.strip()
    if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
        token = token[1:-1]
    try:
        presented = int(token)
    except ValueError:
        raise AppError("conflict.version", 409) from None
    if presented != version:
        raise AppError("conflict.version", 409)


def _unique[T](values: Iterable[T]) -> list[T]:
    return list(dict.fromkeys(values))


def _validated(db: Session, farm: Farm, draft: dict[str, Any]) -> dict[str, Any]:
    """Check a whole rule (create, or current values with a patch applied)."""
    errors: dict[str, str] = {}
    name = (draft["name"] or "").strip()
    if not name:
        errors["name"] = "alert_rule.name_required"
    elif len(name) > NAME_MAX:
        errors["name"] = "alert_rule.name_too_long"
    parameter = _BY_CODE.get(draft["parameter"] or "")
    if parameter is None:
        errors["parameter"] = "alert_rule.parameter_unknown"
    elif not parameter.available:
        errors["parameter"] = "alert_rule.parameter_unavailable"
    elif draft["horizon"] not in parameter.horizons:
        errors["horizon"] = "alert_rule.horizon_not_allowed"
    elif parameter.hourly_field is None and draft["lasting_h"] is not None:
        errors["lasting_h"] = "alert_rule.lasting_not_allowed"
    between = draft["condition"] == RuleCondition.between
    if draft["threshold"] is None:
        errors["threshold"] = "alert_rule.threshold_required"
    if between and draft["threshold_high"] is None:
        errors["threshold_high"] = "alert_rule.threshold_required"
    elif (
        between and draft["threshold"] is not None and draft["threshold"] >= draft["threshold_high"]
    ):
        errors["threshold_high"] = "alert_rule.threshold_order"
    chosen = draft["blocks"] == RuleBlocks.chosen
    if chosen and not draft["block_ids"]:
        errors["block_ids"] = "alert_rule.blocks_required"
    if errors:
        raise AppError("validation_error", 422, errors)

    block_ids = _unique(draft["block_ids"]) if chosen else []
    for block_id in block_ids:
        block = db.get(Block, block_id)
        if block is None or block.farm_id != farm.id:
            raise AppError("block.not_found", 404)
    notify = _unique(draft["notify_user_ids"])
    if any(user_id != farm.owner_user_id for user_id in notify):
        raise AppError("validation_error", 422, {"notify_user_ids": "alert_rule.user_unknown"})
    return {
        **draft,
        "name": name,
        "threshold_high": draft["threshold_high"] if between else None,
        "block_ids": block_ids,
        "notify_user_ids": notify,
        "channels": _unique(draft["channels"]),
    }


def _rule_out(row: AlertRule) -> AlertRuleOut:
    parameter = _BY_CODE.get(row.parameter)
    return AlertRuleOut(
        id=row.id,
        name=row.name,
        parameter=row.parameter,
        unit=None if parameter is None else parameter.unit,
        condition=row.condition,
        threshold=row.threshold,
        threshold_high=row.threshold_high,
        lasting_h=row.lasting_h,
        horizon=row.horizon,
        blocks=row.blocks,
        block_ids=list(row.block_ids),
        notify_user_ids=list(row.notify_user_ids),
        channels=[RuleChannel(channel) for channel in row.channels],
        repeat=row.repeat,
        enabled=row.enabled,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _rule_or_404(db: Session, farm: Farm, rule_id: uuid.UUID) -> AlertRule:
    row = db.get(AlertRule, rule_id)
    if row is None or row.farm_id != farm.id:
        raise AppError("alert_rule.not_found", 404)
    return row


_FIELDS = (
    "name",
    "parameter",
    "condition",
    "threshold",
    "threshold_high",
    "lasting_h",
    "horizon",
    "blocks",
    "block_ids",
    "notify_user_ids",
    "channels",
    "repeat",
    "enabled",
)


def _apply(row: AlertRule, values: dict[str, Any]) -> None:
    for field in _FIELDS:
        value = values[field]
        if field == "channels":
            value = [RuleChannel(channel).value for channel in value]
        setattr(row, field, value)


def list_rules(db: Session, farm: Farm) -> AlertRuleListOut:
    rows = db.scalars(
        select(AlertRule)
        .where(AlertRule.farm_id == farm.id)
        .order_by(AlertRule.created_at, AlertRule.id)
    ).all()
    return AlertRuleListOut(rules=[_rule_out(row) for row in rows])


def create_rule(db: Session, farm: Farm, user: AppUser, body: AlertRuleIn) -> AlertRuleOut:
    draft = body.model_dump()
    if draft["notify_user_ids"] is None:
        draft["notify_user_ids"] = [user.id]
    values = _validated(db, farm, draft)
    row = AlertRule(id=uuid.uuid4(), farm_id=farm.id, version=1)
    _apply(row, values)
    db.add(row)
    db.flush()
    schedule_evaluation(db, farm.id, "alert_rule")
    db.commit()
    db.refresh(row)
    return _rule_out(row)


def update_rule(
    db: Session, farm: Farm, rule_id: uuid.UUID, body: AlertRulePatch, if_match: str | None
) -> AlertRuleOut:
    row = _rule_or_404(db, farm, rule_id)
    _require_if_match(row.version, if_match)
    draft: dict[str, Any] = {field: getattr(row, field) for field in _FIELDS}
    draft["block_ids"] = list(row.block_ids)
    draft["notify_user_ids"] = list(row.notify_user_ids)
    draft["channels"] = list(row.channels)
    for field in body.model_fields_set:
        value = getattr(body, field)
        if value is None and field in {"block_ids", "notify_user_ids"}:
            value = []
        draft[field] = value
    for required in ("condition", "horizon", "blocks", "repeat", "enabled", "channels"):
        if draft[required] is None:
            raise AppError("validation_error", 422, {required: "missing"})
    values = _validated(db, farm, draft)
    _apply(row, values)
    row.version += 1
    row.updated_at = datetime.now(UTC)
    db.flush()
    schedule_evaluation(db, farm.id, "alert_rule")
    db.commit()
    db.refresh(row)
    return _rule_out(row)


def delete_rule(db: Session, farm: Farm, rule_id: uuid.UUID, if_match: str | None) -> None:
    row = _rule_or_404(db, farm, rule_id)
    _require_if_match(row.version, if_match)
    db.delete(row)
    db.flush()
    schedule_evaluation(db, farm.id, "alert_rule")
    db.commit()


# --- evaluation ----------------------------------------------------------------------


def _horizon_hours(horizon: RuleHorizon) -> int | None:
    return None if horizon == RuleHorizon.now else int(horizon.value)


def _hourly_rows(db: Session, farm_id: uuid.UUID, now: datetime) -> list[WeatherHourly]:
    return list(
        db.scalars(
            select(WeatherHourly)
            .where(
                WeatherHourly.farm_id == farm_id,
                WeatherHourly.ts > now - HOURS_SPAN,
                WeatherHourly.ts <= now + HOURS_SPAN,
            )
            .order_by(WeatherHourly.ts)
        ).all()
    )


def _series(rows: list[WeatherHourly], field: str) -> list[calc.HourValue]:
    return [calc.HourValue(ts=row.ts, value=getattr(row, field)) for row in rows]


@dataclass
class _Context:
    db: Session
    farm: Farm
    now: datetime
    _rows: list[WeatherHourly] | None = None

    @property
    def rows(self) -> list[WeatherHourly]:
        if self._rows is None:
            self._rows = _hourly_rows(self.db, self.farm.id, self.now)
        return self._rows

    @property
    def today(self):  # noqa: ANN201
        return self.now.astimezone(ZoneInfo(self.farm.timezone)).date()


def _farm_hit(ctx: _Context, rule: AlertRule, parameter: RuleParameter) -> calc.RuleHit | None:
    test = calc.RuleTest(rule.condition.value, rule.threshold, rule.threshold_high)
    horizon_h = _horizon_hours(rule.horizon)
    if parameter.hourly_field is not None:
        series = _series(ctx.rows, parameter.hourly_field)
        return calc.hourly_hit(test, series, ctx.now, horizon_h, rule.lasting_h)
    if parameter.code == "chill_total":
        value = weather.chill_portions_to_date(ctx.db, ctx.farm, ctx.today)
        return calc.total_hit(test, value, ctx.now)
    if horizon_h is None:  # window totals only allow forecast horizons (validated on save)
        return None
    if parameter.code == "heat_hours":
        thresholds = ctx.db.get(FarmThresholds, ctx.farm.id)
        heat_c = None if thresholds is None else thresholds.heat_c
        window = calc.forecast_window(_series(ctx.rows, "temp_c"), ctx.now, horizon_h)
        count = None
        if heat_c is not None and window:
            temps = [hour.value for hour in window if hour.value is not None]
            count = Decimal(weather_calc.count_hours_at_or_above(temps, heat_c))
        return calc.total_hit(test, count, ctx.now)
    window = calc.forecast_window(_series(ctx.rows, "rain_mm"), ctx.now, horizon_h)
    rain = sum((hour.value for hour in window if hour.value is not None), Decimal(0))
    return calc.total_hit(test, rain if window else None, ctx.now)


def _target_blocks(ctx: _Context, rule: AlertRule) -> list[Block]:
    """The rule's blocks (all = every block of the farm that is not archived)."""
    stmt = select(Block).where(Block.farm_id == ctx.farm.id, Block.status != BlockStatus.archived)
    if rule.blocks == RuleBlocks.chosen:
        stmt = stmt.where(Block.id.in_(rule.block_ids))
    return list(ctx.db.scalars(stmt.order_by(Block.name, Block.id)).all())


def _candidate(
    rule: AlertRule,
    parameter: RuleParameter,
    hit: calc.RuleHit,
    block_id: uuid.UUID | None,
    live_keys: Iterable[str],
) -> calc.Candidate:
    prefix = f"rule:{rule.id}:{block_id or 'farm'}:"
    key = next((key for key in live_keys if key.startswith(prefix)), None)
    return calc.Candidate(
        kind="rule",
        severity="warning",
        dedupe_key=key or prefix + hit.at.astimezone(UTC).isoformat(),
        message_code="alert.rule_fired",
        params={
            "rule_id": str(rule.id),
            "rule_name": rule.name,
            "parameter": rule.parameter,
            "value": format(hit.value, "f"),
            "unit": parameter.unit,
            "at": hit.at.astimezone(UTC).isoformat(),
        },
        block_id=block_id,
        refresh=rule.repeat == RuleRepeat.hourly_while_active,
    )


def rule_candidates(
    db: Session, farm: Farm, now: datetime, live_keys: Iterable[str]
) -> list[calc.Candidate]:
    """Candidates for the farm's enabled rules. A live alert's key is kept while its
    condition holds, so one event is one alert (dedupe per rule and event start)."""
    rules = db.scalars(
        select(AlertRule)
        .where(AlertRule.farm_id == farm.id, AlertRule.enabled.is_(True))
        .order_by(AlertRule.created_at, AlertRule.id)
    ).all()
    if not rules:
        return []
    keys = [key for key in live_keys if key.startswith("rule:")]
    ctx = _Context(db=db, farm=farm, now=now)
    found: list[calc.Candidate] = []
    for rule in rules:
        parameter = _BY_CODE.get(rule.parameter)
        if parameter is None or not parameter.available:
            continue
        if parameter.scope == "farm":
            hit = _farm_hit(ctx, rule, parameter)
            if hit is not None:
                found.append(_candidate(rule, parameter, hit, None, keys))
            continue
        test = calc.RuleTest(rule.condition.value, rule.threshold, rule.threshold_high)
        for block in _target_blocks(ctx, rule):
            total = weather.block_degree_days_at(db, block, ctx.today)
            hit = calc.total_hit(test, total, now)
            if hit is not None:
                found.append(_candidate(rule, parameter, hit, block.id, keys))
    return found
