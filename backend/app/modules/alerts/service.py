"""Alerts: gather a farm's calculated values, run the pure rules, upsert and resolve.

``evaluate_farm`` is idempotent. A live alert (open or acknowledged) is found by
its dedupe key; seeing it again refreshes ``last_seen`` and its params. A live
alert whose condition is gone is resolved. The version only changes when the
alert's content or state changes, so an ETag stays valid across hourly runs.
It never commits: callers (jobs, request handlers, event handlers) do.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, selectinload

from app.core.access import current_access
from app.core.errors import AppError
from app.core.events import subscribe
from app.modules.alerts import calc, rules
from app.modules.alerts.models import Alert, AlertSettings, AlertSeverity, AlertState
from app.modules.alerts.schemas import (
    AlertCountOut,
    AlertListOut,
    AlertOut,
    AlertSettingsIn,
    AlertSettingsOut,
)
from app.modules.alerts.trigger import schedule_evaluation
from app.modules.auth.models import AppUser
from app.modules.equipment.service import farm_maintenance_due
from app.modules.farms.models import Farm
from app.modules.farms.service import read_lat_lon
from app.modules.inputs.service import get_stock
from app.modules.operations import calc as operations_calc
from app.modules.operations.models import Operation, OperationProduct, OperationSafety, Product
from app.modules.operations.service import operation_end, safety_product_name
from app.modules.plans.service import asset_items_due
from app.modules.registry.models import Block
from app.modules.soilwater.models import WaterBalanceDaily, WbStatus
from app.modules.weather import service as weather
from app.modules.weather.models import FarmThresholds, WeatherHourly
from app.modules.weather.schemas import ThresholdsIn

DEFAULT_WEATHER_STALE_HOURS = 6
FIRED_DEFAULT_DAYS = 30
# Advisory lock namespace "ALRT" for per-farm evaluation locks (two-key form).
ALERTS_LOCK_NAMESPACE = 0x414C5254
_SEVERITY_ORDER = {AlertSeverity.critical: 0, AlertSeverity.warning: 1, AlertSeverity.info: 2}


@dataclass(frozen=True)
class Evaluation:
    raised: int
    updated: int
    resolved: int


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


# --- inputs ------------------------------------------------------------------


def _stale_hours(db: Session, farm_id: uuid.UUID) -> int:
    row = db.get(AlertSettings, farm_id)
    return DEFAULT_WEATHER_STALE_HOURS if row is None else row.weather_stale_hours


def _hours(db: Session, farm_id: uuid.UUID, now: datetime) -> list[calc.HourTemp]:
    rows = db.execute(
        select(WeatherHourly.ts, WeatherHourly.temp_c).where(
            WeatherHourly.farm_id == farm_id,
            WeatherHourly.ts > now,
            WeatherHourly.ts <= now + calc.FORECAST_WINDOW,
        )
    ).all()
    return [calc.HourTemp(ts=ts, temp_c=temp) for ts, temp in rows]


def _balances(db: Session, farm_id: uuid.UUID, today) -> list[calc.BlockBalance]:  # noqa: ANN001
    rows = db.scalars(
        select(WaterBalanceDaily).where(
            WaterBalanceDaily.farm_id == farm_id, WaterBalanceDaily.date == today
        )
    ).all()
    return [
        calc.BlockBalance(
            block_id=row.block_id,
            day=row.date,
            irrigate_soon=row.status == WbStatus.irrigate_soon,
            depletion_mm=row.depletion_mm,
            raw_mm=row.raw_mm,
        )
        for row in rows
    ]


def _maintenance(db: Session, farm: Farm) -> list[calc.MaintenanceItem]:
    return [
        calc.MaintenanceItem(
            maintenance_id=item.id,
            task=item.task,
            machine=item.machine.name,
            due=item.due.due_by_hours or item.due.due_by_date,
            overdue=item.due.overdue,
            next_due_h=item.due.next_due_h,
            next_due_date=item.due.next_due_date,
        )
        for item in farm_maintenance_due(db, farm).items
    ] + [
        calc.MaintenanceItem(
            maintenance_id=row.id,
            task=row.task,
            machine=row.name,
            due=True,
            overdue=overdue,
            next_due_h=None,
            next_due_date=next_due,
        )
        for row, next_due, overdue in asset_items_due(db, farm)
    ]


def _safety(db: Session, farm_id: uuid.UUID) -> list[calc.SafetyWindow]:
    rows = db.scalars(
        select(Operation)
        .join(OperationSafety, OperationSafety.operation_id == Operation.id)
        .options(
            selectinload(Operation.products).selectinload(OperationProduct.product),
            selectinload(Operation.safety),
        )
        .where(
            Operation.farm_id == farm_id,
            (OperationSafety.reentry_h.is_not(None))
            | (OperationSafety.preharvest_interval_days.is_not(None)),
        )
    ).all()
    windows: list[calc.SafetyWindow] = []
    for row in rows:
        safety = row.safety
        if safety is None:
            continue
        windows.append(
            calc.SafetyWindow(
                operation_id=row.id,
                block_id=row.block_id,
                product=safety_product_name(row),
                reentry_until=operations_calc.reentry_until(operation_end(row), safety.reentry_h),
                phi_clear_on=operations_calc.phi_clear_on(
                    row.date, safety.preharvest_interval_days
                ),
            )
        )
    return windows


def _stock(db: Session, farm: Farm) -> list[calc.StockLevel]:
    levels = dict(
        db.execute(
            select(Product.id, Product.min_stock).where(
                Product.farm_id == farm.id, Product.min_stock.is_not(None)
            )
        ).all()
    )
    if not levels:
        return []
    return [
        calc.StockLevel(
            product_id=item.product_id,
            product=item.product_name,
            unit=item.unit,
            on_hand=item.on_hand,
            min_stock=levels[item.product_id],
            unit_mismatches=item.unit_mismatch_count,
        )
        for item in get_stock(db, farm).items
        if item.product_id in levels
    ]


def _traps(db: Session, farm: Farm) -> list[calc.TrapLevel]:
    from app.modules.pests.service import alert_levels  # late import: pests imports the trigger

    return [
        calc.TrapLevel(
            trap_id=trap.id,
            block_id=trap.block_id,
            trap=trap.name,
            pest=trap.pest,
            threshold=trap.threshold,
            latest_count=None if latest is None else latest[1],
            latest_on=None if latest is None else latest[0],
        )
        for trap, latest in alert_levels(db, farm)
    ]


def _gensets(db: Session, farm: Farm) -> list[calc.GensetProblem]:
    """Unreviewed genset_problem notes on pivot blocks whose pivot has a genset (D-128)."""
    from app.modules.captures.models import Capture, CaptureCategory, CaptureReviewStatus
    from app.modules.equipment.models import Machine
    from app.modules.pivots.models import Pivot

    rows = db.execute(
        select(Capture.id, Block.id, Block.name, Machine.id, Machine.name)
        .join(Block, Block.id == Capture.block_id)
        .join(Pivot, Pivot.block_id == Block.id)
        .join(Machine, Machine.id == Pivot.genset_machine_id)
        .where(
            Capture.farm_id == farm.id,
            Capture.category == CaptureCategory.genset_problem,
            Capture.review_status == CaptureReviewStatus.pending,
        )
        .order_by(Capture.created_at, Capture.id)
    ).all()
    return [
        calc.GensetProblem(
            capture_id=capture_id,
            block_id=block_id,
            block=block_name,
            machine_id=machine_id,
            machine=machine_name,
        )
        for capture_id, block_id, block_name, machine_id, machine_name in rows
    ]


def _inputs(db: Session, farm: Farm, now: datetime) -> calc.AlertInputs:
    thresholds = db.get(FarmThresholds, farm.id)
    latitude, longitude = read_lat_lon(db, farm)
    last_refresh = db.scalar(
        select(func.max(WeatherHourly.issued_at)).where(WeatherHourly.farm_id == farm.id)
    )
    today = now.astimezone(ZoneInfo(farm.timezone)).date()
    return calc.AlertInputs(
        now=now,
        today=today,
        frost_threshold_c=None if thresholds is None else thresholds.frost_c,
        heat_threshold_c=None if thresholds is None else thresholds.heat_c,
        weather_stale_hours=_stale_hours(db, farm.id),
        has_location=latitude is not None and longitude is not None,
        last_refresh=last_refresh,
        hours=_hours(db, farm.id, now),
        balances=_balances(db, farm.id, today),
        maintenance=_maintenance(db, farm),
        safety=_safety(db, farm.id),
        stock=_stock(db, farm),
        traps=_traps(db, farm),
        gensets=_gensets(db, farm),
    )


# --- evaluation ----------------------------------------------------------------


def _lock_farm(db: Session, farm_id: uuid.UUID) -> None:
    """Serialize evaluations of one farm until the caller's transaction ends.

    Two-key advisory lock (namespace, farm): a different lock space from the jobs
    lock, which uses the single bigint key (D-084).
    """
    db.execute(
        text("SELECT pg_advisory_xact_lock(:namespace, hashtext(:farm))"),
        {"namespace": ALERTS_LOCK_NAMESPACE, "farm": str(farm_id)},
    )


def _insert_alert(db: Session, farm: Farm, candidate: calc.Candidate, moment: datetime) -> None:
    """Insert a new live alert; ON CONFLICT on the live partial unique index is the second guard."""
    params: dict[str, Any] = dict(candidate.params)
    table = Alert.__table__
    stmt = pg_insert(table).values(
        id=uuid.uuid4(),
        farm_id=farm.id,
        block_id=candidate.block_id,
        kind=candidate.kind,
        severity=AlertSeverity(candidate.severity),
        state=AlertState.open,
        dedupe_key=candidate.dedupe_key,
        message_code=candidate.message_code,
        params=params,
        first_seen=moment,
        last_seen=moment,
        version=1,
    )
    excluded = stmt.excluded
    content_changed = or_(
        table.c.severity != excluded.severity,
        table.c.message_code != excluded.message_code,
        table.c.params != excluded.params,
        table.c.block_id.is_distinct_from(excluded.block_id),
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[table.c.farm_id, table.c.dedupe_key],
        index_where=text("state <> 'resolved'"),
        set_={
            "last_seen": excluded.last_seen,
            "severity": excluded.severity,
            "message_code": excluded.message_code,
            "params": excluded.params,
            "block_id": excluded.block_id,
            "version": case(
                (content_changed, table.c.version + 1),
                else_=table.c.version,
            ),
        },
    )
    db.execute(stmt)


def evaluate_farm(db: Session, farm: Farm, now: datetime | None = None) -> Evaluation:
    """Raise, refresh and resolve this farm's alerts. Flushes; never commits.

    Takes the farm's transaction-scoped advisory lock first, so concurrent
    evaluations of one farm run one after the other.
    """
    _lock_farm(db, farm.id)
    moment = datetime.now(UTC) if now is None else now.astimezone(UTC)
    live = {
        row.dedupe_key: row
        for row in db.scalars(
            select(Alert).where(Alert.farm_id == farm.id, Alert.state != AlertState.resolved)
        ).all()
    }
    candidates = [
        *calc.evaluate(_inputs(db, farm, moment)),
        *rules.rule_candidates(db, farm, moment, list(live)),
    ]
    raised = updated = 0
    for candidate in candidates:
        row = live.pop(candidate.dedupe_key, None)
        params: dict[str, Any] = dict(candidate.params)
        if row is None:
            _insert_alert(db, farm, candidate, moment)
            raised += 1
            continue
        if not candidate.refresh:
            # A once_per_event rule: the live alert stays as first raised (D-100).
            continue
        changed = (
            row.severity != AlertSeverity(candidate.severity)
            or row.message_code != candidate.message_code
            or row.params != params
            or row.block_id != candidate.block_id
        )
        row.last_seen = moment
        if changed:
            row.severity = AlertSeverity(candidate.severity)
            row.message_code = candidate.message_code
            row.params = params
            row.block_id = candidate.block_id
            row.version += 1
            updated += 1
    for row in live.values():
        row.state = AlertState.resolved
        row.resolved_at = moment
        row.version += 1
    db.flush()
    return Evaluation(raised=raised, updated=updated, resolved=len(live))


def _schedule_from(payload: dict[str, Any], trigger: str) -> None:
    db = payload.get("db")
    farm_id = payload.get("farm_id")
    if isinstance(db, Session) and isinstance(farm_id, uuid.UUID):
        schedule_evaluation(db, farm_id, trigger)


def _on_irrigation_logged(payload: dict[str, Any]) -> None:
    """An irrigation event saved, changed or deleted: evaluate after the commit (D-092)."""
    db = payload.get("db")
    block_id = payload.get("block_id")
    if not isinstance(db, Session) or not isinstance(block_id, uuid.UUID):
        return
    farm_id = db.scalar(select(Block.farm_id).where(Block.id == block_id))
    if farm_id is not None:
        schedule_evaluation(db, farm_id, "irrigation.logged")


def _on_operation_logged(payload: dict[str, Any]) -> None:
    """Evaluate after the operation's save commits, in its own transaction (D-092)."""
    _schedule_from(payload, "operation.logged")


def _on_stock_moved(payload: dict[str, Any]) -> None:
    """Evaluate after the stock move's save commits, in its own transaction (D-092)."""
    _schedule_from(payload, "stock.moved")


# --- API -------------------------------------------------------------------------


# Alert kinds only people with a part receive (D-128); every other kind goes to all members.
KIND_PARTS: dict[str, str] = {"genset_problem": "pivots_gensets"}


def _hidden_kinds() -> list[str]:
    access = current_access()
    if access is None or access.is_owner or access.kind == "admin":
        return []
    return [kind for kind, part in KIND_PARTS.items() if part not in access.parts]


def _alert_out(row: Alert) -> AlertOut:
    return AlertOut(
        id=row.id,
        farm_id=row.farm_id,
        block_id=row.block_id,
        kind=row.kind,
        severity=row.severity,
        state=row.state,
        dedupe_key=row.dedupe_key,
        message_code=row.message_code,
        params=row.params,
        first_seen=row.first_seen,
        last_seen=row.last_seen,
        acknowledged_at=row.acknowledged_at,
        acknowledged_by=row.acknowledged_by,
        resolved_at=row.resolved_at,
        version=row.version,
    )


def list_alerts(
    db: Session, farm: Farm, state: AlertState | None, block_id: uuid.UUID | None
) -> AlertListOut:
    stmt = select(Alert).where(Alert.farm_id == farm.id)
    hidden = _hidden_kinds()
    if hidden:
        stmt = stmt.where(Alert.kind.not_in(hidden))
    if state is None:
        stmt = stmt.where(Alert.state != AlertState.resolved)
    else:
        stmt = stmt.where(Alert.state == state)
    if block_id is not None:
        stmt = stmt.where(Alert.block_id == block_id)
    rows = list(db.scalars(stmt).all())
    rows.sort(key=lambda row: (_SEVERITY_ORDER[row.severity], -row.last_seen.timestamp()))
    return AlertListOut(alerts=[_alert_out(row) for row in rows])


def list_fired(
    db: Session, farm: Farm, date_from: date | None, date_to: date | None
) -> AlertListOut:
    """Alerts raised by grower rules, first seen on farm-local days from..to (newest first).

    Default: the 30 days ending farm-local today.
    """
    zone = ZoneInfo(farm.timezone)
    end = date_to if date_to is not None else datetime.now(UTC).astimezone(zone).date()
    start = date_from if date_from is not None else end - timedelta(days=FIRED_DEFAULT_DAYS - 1)
    if end < start:
        raise AppError("validation_error", 422, {"to": "alert_rule.range_invalid"})
    rows = db.scalars(
        select(Alert)
        .where(
            Alert.farm_id == farm.id,
            Alert.kind == "rule",
            Alert.first_seen >= datetime.combine(start, time.min, tzinfo=zone),
            Alert.first_seen < datetime.combine(end + timedelta(days=1), time.min, tzinfo=zone),
        )
        .order_by(Alert.first_seen.desc(), Alert.id)
    ).all()
    return AlertListOut(alerts=[_alert_out(row) for row in rows])


def count_alerts(db: Session, farm: Farm) -> AlertCountOut:
    rows = db.execute(
        select(Alert.severity, func.count())
        .where(
            Alert.farm_id == farm.id,
            Alert.state == AlertState.open,
            Alert.kind.not_in(_hidden_kinds() or [""]),
        )
        .group_by(Alert.severity)
    ).all()
    counts = {severity.value: 0 for severity in AlertSeverity}
    for severity, count in rows:
        counts[severity.value] = int(count)
    return AlertCountOut(
        critical=counts["critical"],
        warning=counts["warning"],
        info=counts["info"],
        total=sum(counts.values()),
    )


def acknowledge(
    db: Session, farm: Farm, user: AppUser, alert_id: uuid.UUID, if_match: str | None
) -> AlertOut:
    row = db.get(Alert, alert_id)
    if row is None or row.farm_id != farm.id or row.kind in _hidden_kinds():
        raise AppError("alert.not_found", 404)
    _require_if_match(row.version, if_match)
    if row.state != AlertState.open:
        raise AppError("alert.not_open", 409)
    row.state = AlertState.acknowledged
    row.acknowledged_at = datetime.now(UTC)
    row.acknowledged_by = user.id
    row.version += 1
    db.commit()
    db.refresh(row)
    return _alert_out(row)


def _settings_out(db: Session, farm: Farm) -> AlertSettingsOut:
    thresholds = db.get(FarmThresholds, farm.id)
    frost = None if thresholds is None else thresholds.frost_c
    row = db.get(AlertSettings, farm.id)
    return AlertSettingsOut(
        frost_threshold_c=frost,
        frost_threshold_effective_c=calc.FROST_DEFINITION_C if frost is None else frost,
        frost_threshold_source="definition" if frost is None else "entered",
        heat_threshold_c=None if thresholds is None else thresholds.heat_c,
        weather_stale_hours=DEFAULT_WEATHER_STALE_HOURS if row is None else row.weather_stale_hours,
        version=0 if row is None else row.version,
    )


def get_settings(db: Session, farm: Farm) -> AlertSettingsOut:
    return _settings_out(db, farm)


def _lock_settings(db: Session, farm: Farm) -> AlertSettings:
    """The farm's settings row, locked to the end of the transaction.

    A missing row is inserted at version 0 first (rolled back unless the save commits),
    so two first saves also wait on one row lock (D-091).
    """
    db.execute(
        pg_insert(AlertSettings)
        .values(
            farm_id=farm.id,
            weather_stale_hours=DEFAULT_WEATHER_STALE_HOURS,
            version=0,
        )
        .on_conflict_do_nothing(index_elements=[AlertSettings.farm_id])
    )
    return db.execute(
        select(AlertSettings)
        .where(AlertSettings.farm_id == farm.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one()


def put_settings(
    db: Session, farm: Farm, body: AlertSettingsIn, if_match: str | None
) -> AlertSettingsOut:
    """Version check, farm thresholds and alert settings in one transaction."""
    row = _lock_settings(db, farm)
    _require_if_match(row.version, if_match)
    thresholds = db.get(FarmThresholds, farm.id)
    frost = None if thresholds is None else thresholds.frost_c
    heat = None if thresholds is None else thresholds.heat_c
    if "frost_threshold_c" in body.model_fields_set:
        frost = body.frost_threshold_c
    if "heat_threshold_c" in body.model_fields_set:
        heat = body.heat_threshold_c
    current_frost = None if thresholds is None else thresholds.frost_c
    current_heat = None if thresholds is None else thresholds.heat_c
    if frost != current_frost or heat != current_heat:
        # Same farm thresholds as the weather settings (D-047): one frost value in the app.
        weather.apply_thresholds(
            db,
            farm,
            ThresholdsIn(
                frost_c=frost,
                heat_c=heat,
                vpd_limit_kpa=None if thresholds is None else thresholds.vpd_limit_kpa,
                chill_season_start=None if thresholds is None else thresholds.chill_season_start,
            ),
        )
    row.weather_stale_hours = body.weather_stale_hours
    row.version += 1
    row.updated_at = datetime.now(UTC)
    db.flush()
    schedule_evaluation(db, farm.id, "alert_settings")
    db.commit()
    return _settings_out(db, farm)


# --- event wiring ------------------------------------------------------------------

_registered = False


def register_handlers() -> None:
    global _registered
    if _registered:
        return
    # Registered after the inputs handlers (imported above), so stock is posted first.
    subscribe("operation.logged", _on_operation_logged)
    subscribe("stock.moved", _on_stock_moved)
    subscribe("irrigation.logged", _on_irrigation_logged)
    _registered = True


register_handlers()
