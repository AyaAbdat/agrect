"""Traps and trap counts (D-114). Thresholds and pest names are the grower's."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core import doneby
from app.core.errors import AppError
from app.modules.alerts.trigger import schedule_evaluation
from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.pests import calc
from app.modules.pests.models import Trap, TrapCount
from app.modules.pests.schemas import (
    CountIn,
    CountOut,
    DayOut,
    PressureOut,
    TrapDetailOut,
    TrapIn,
    TrapListOut,
    TrapOut,
    TrapPatch,
)
from app.modules.registry.models import Block

HISTORY_LIMIT = 60


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    try:
        presented = int(if_match.strip().strip('"'))
    except ValueError:
        raise AppError("conflict.version", 409) from None
    if presented != version:
        raise AppError("conflict.version", 409)


def farm_today(db: Session, farm_id: uuid.UUID) -> date:
    farm = db.get(Farm, farm_id)
    return datetime.now(UTC).astimezone(ZoneInfo(farm.timezone if farm else "UTC")).date()


def _counts_by_trap(
    db: Session, trap_ids: list[uuid.UUID], since: date
) -> dict[uuid.UUID, dict[date, int]]:
    found: dict[uuid.UUID, dict[date, int]] = defaultdict(dict)
    if not trap_ids:
        return found
    rows = db.execute(
        select(TrapCount.trap_id, TrapCount.observed_on, TrapCount.count).where(
            TrapCount.trap_id.in_(trap_ids), TrapCount.observed_on >= since
        )
    ).all()
    for trap_id, day, count in rows:
        found[trap_id][day] = count
    return found


def _latest(db: Session, trap_ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[date, int]]:
    if not trap_ids:
        return {}
    ranked = (
        select(
            TrapCount.trap_id,
            TrapCount.observed_on,
            TrapCount.count,
            func.row_number()
            .over(partition_by=TrapCount.trap_id, order_by=TrapCount.observed_on.desc())
            .label("rank"),
        )
        .where(TrapCount.trap_id.in_(trap_ids))
        .subquery()
    )
    rows = db.execute(
        select(ranked.c.trap_id, ranked.c.observed_on, ranked.c.count).where(ranked.c.rank == 1)
    ).all()
    return {trap_id: (day, count) for trap_id, day, count in rows}


def _out(
    row: Trap, counts: dict[date, int], latest: tuple[date, int] | None, today: date
) -> TrapOut:
    merged = dict(counts)
    if latest is not None:
        merged.setdefault(latest[0], latest[1])
    summary = calc.summarise(merged, today, row.threshold)
    return TrapOut(
        id=row.id,
        block_id=row.block_id,
        name=row.name,
        pest=row.pest,
        kind=row.kind,
        threshold=row.threshold,
        lat=row.lat,
        lon=row.lon,
        lure_replaced_on=row.lure_replaced_on,
        notes=row.notes,
        active=row.active,
        version=row.version,
        latest_count=summary.latest_count,
        latest_on=summary.latest_on,
        count_today=summary.count_today,
        trend_pct=summary.trend_pct,
        days_above=summary.days_above,
        status=summary.status,  # type: ignore[arg-type]
    )


def list_traps(db: Session, block: Block) -> TrapListOut:
    today = farm_today(db, block.farm_id)
    rows = list(
        db.scalars(
            select(Trap)
            .where(Trap.block_id == block.id)
            .order_by(Trap.active.desc(), Trap.pest, Trap.name)
        ).all()
    )
    ids = [row.id for row in rows]
    counts = _counts_by_trap(db, ids, calc.window(today)[0])
    latest = _latest(db, ids)
    traps = [_out(row, counts.get(row.id, {}), latest.get(row.id), today) for row in rows]
    by_pest: dict[str, list[TrapOut]] = defaultdict(list)
    for trap in traps:
        if trap.active:
            by_pest[trap.pest].append(trap)
    pressure = [
        PressureOut(
            pest=pest,
            traps=len(items),
            traps_above=sum(1 for t in items if t.status == "above"),
            traps_counted=sum(1 for t in items if t.latest_count is not None),
            latest_total=sum(t.latest_count or 0 for t in items),
        )
        for pest, items in sorted(by_pest.items(), key=lambda kv: kv[0].lower())
    ]
    return TrapListOut(today=today, traps=traps, pressure=pressure)


def _trap_or_404(db: Session, block: Block, trap_id: uuid.UUID) -> Trap:
    row = db.get(Trap, trap_id)
    if row is None or row.block_id != block.id:
        raise AppError("trap.not_found", 404)
    return row


def _clean(text_value: str | None) -> str | None:
    return (text_value or "").strip() or None


def _check_values(
    db: Session,
    block: Block,
    name: str,
    pest: str,
    threshold: Decimal | None,
    lat: Decimal | None,
    lon: Decimal | None,
    lure: date | None,
) -> None:
    fields: dict[str, str] = {}
    if name.strip() == "":
        fields["name"] = "trap.name_required"
    if pest.strip() == "":
        fields["pest"] = "trap.pest_required"
    if threshold is not None and threshold < 0:
        fields["threshold"] = "trap.threshold_negative"
    if (lat is None) != (lon is None):
        fields["lat"] = "trap.location_incomplete"
    elif lat is not None and lon is not None:
        if not (Decimal(-90) <= lat <= Decimal(90) and Decimal(-180) <= lon <= Decimal(180)):
            fields["lat"] = "trap.location_invalid"
        elif block.outline is not None:
            inside = db.scalar(
                select(
                    func.ST_Covers(
                        Block.outline,
                        func.ST_SetSRID(func.ST_MakePoint(float(lon), float(lat)), 4326),
                    )
                ).where(Block.id == block.id)
            )
            if not inside:
                fields["lat"] = "trap.location_outside_block"
    if lure is not None and lure > farm_today(db, block.farm_id):
        fields["lure_replaced_on"] = "trap.date_in_future"
    if fields:
        raise AppError("validation_error", 422, fields)


def _detail(db: Session, block: Block, row: Trap) -> TrapDetailOut:
    today = farm_today(db, block.farm_id)
    counts = _counts_by_trap(db, [row.id], calc.window(today)[0]).get(row.id, {})
    latest = _latest(db, [row.id]).get(row.id)
    history = db.scalars(
        select(TrapCount)
        .where(TrapCount.trap_id == row.id)
        .order_by(TrapCount.observed_on.desc())
        .limit(HISTORY_LIMIT)
    ).all()
    return TrapDetailOut(
        today=today,
        trap=_out(row, counts, latest, today),
        days=[DayOut(day=d, count=counts.get(d)) for d in calc.window(today)],
        counts=[
            CountOut(id=c.id, observed_on=c.observed_on, count=c.count, notes=c.notes)
            for c in history
        ],
    )


def get_trap(db: Session, block: Block, trap_id: uuid.UUID) -> TrapDetailOut:
    return _detail(db, block, _trap_or_404(db, block, trap_id))


def create_trap(db: Session, block: Block, body: TrapIn) -> TrapDetailOut:
    _check_values(
        db, block, body.name, body.pest, body.threshold, body.lat, body.lon, body.lure_replaced_on
    )
    row = Trap(
        farm_id=block.farm_id,
        block_id=block.id,
        name=body.name.strip(),
        pest=body.pest.strip(),
        kind=body.kind,
        threshold=body.threshold,
        lat=body.lat,
        lon=body.lon,
        lure_replaced_on=body.lure_replaced_on,
        notes=_clean(body.notes),
    )
    db.add(row)
    db.commit()
    return _detail(db, block, row)


def update_trap(
    db: Session, block: Block, trap_id: uuid.UUID, body: TrapPatch, if_match: str | None
) -> TrapDetailOut:
    row = _trap_or_404(db, block, trap_id)
    _require_if_match(row.version, if_match)
    given = body.model_fields_set
    name = body.name if body.name is not None else row.name
    pest = body.pest if body.pest is not None else row.pest
    threshold = body.threshold if "threshold" in given else row.threshold
    lat = body.lat if "lat" in given else row.lat
    lon = body.lon if "lon" in given else row.lon
    lure = body.lure_replaced_on if "lure_replaced_on" in given else row.lure_replaced_on
    _check_values(db, block, name, pest, threshold, lat, lon, lure)
    values = {
        "name": name.strip(),
        "pest": pest.strip(),
        "kind": body.kind if body.kind is not None else row.kind,
        "threshold": threshold,
        "lat": lat,
        "lon": lon,
        "lure_replaced_on": lure,
        "notes": _clean(body.notes) if "notes" in given else row.notes,
        "active": body.active if body.active is not None else row.active,
    }
    changed = False
    for key, value in values.items():
        if getattr(row, key) != value:
            setattr(row, key, value)
            changed = True
    if changed:
        row.version += 1
        row.updated_at = datetime.now(UTC)
        schedule_evaluation(db, block.farm_id, "trap")
    db.commit()
    return _detail(db, block, row)


def delete_trap(db: Session, block: Block, trap_id: uuid.UUID, if_match: str | None) -> None:
    row = _trap_or_404(db, block, trap_id)
    _require_if_match(row.version, if_match)
    db.delete(row)
    schedule_evaluation(db, block.farm_id, "trap")
    db.commit()


def add_count(
    db: Session, block: Block, trap_id: uuid.UUID, body: CountIn, user: AppUser
) -> TrapDetailOut:
    row = _trap_or_404(db, block, trap_id)
    today = farm_today(db, block.farm_id)
    observed = body.observed_on or today
    fields: dict[str, str] = {}
    if observed > today:
        fields["observed_on"] = "trap.date_in_future"
    if body.count < 0:
        fields["count"] = "trap.count_negative"
    if fields:
        raise AppError("validation_error", 422, fields)
    stmt = pg_insert(TrapCount).values(
        id=uuid.uuid4(),
        farm_id=block.farm_id,
        trap_id=row.id,
        observed_on=observed,
        count=body.count,
        notes=_clean(body.notes),
        created_by=user.id,
        done_by_worker_id=doneby.resolve(db, block.farm_id, user, body.done_by_worker_id),
    )
    stmt = stmt.on_conflict_do_update(
        constraint="trap_count_one_per_day",
        set_={
            "count": stmt.excluded.count,
            "notes": stmt.excluded.notes,
            "done_by_worker_id": stmt.excluded.done_by_worker_id,
        },
    )
    db.execute(stmt)
    schedule_evaluation(db, block.farm_id, "trap_count")
    db.commit()
    return _detail(db, block, row)


def delete_count(db: Session, block: Block, trap_id: uuid.UUID, count_id: uuid.UUID) -> None:
    row = _trap_or_404(db, block, trap_id)
    count = db.get(TrapCount, count_id)
    if count is None or count.trap_id != row.id:
        raise AppError("trap.count_not_found", 404)
    db.delete(count)
    schedule_evaluation(db, block.farm_id, "trap_count")
    db.commit()


def alert_levels(db: Session, farm: Farm) -> list[tuple[Trap, tuple[date, int] | None]]:
    """Active traps with a threshold and their latest count, for the alerts service."""
    rows = list(
        db.scalars(
            select(Trap).where(
                Trap.farm_id == farm.id, Trap.active.is_(True), Trap.threshold.is_not(None)
            )
        ).all()
    )
    latest = _latest(db, [row.id for row in rows])
    return [(row, latest.get(row.id)) for row in rows]
