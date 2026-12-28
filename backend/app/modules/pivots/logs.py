"""Pivot irrigation and fertigation logs (D-128).

A log enters hours OR circles; the other is calculated with hours per circle at the logged
speed (calibrated or estimated, label stored on the log). Saving a log moves the pivot's hour
meter by the hours added (the difference on an edit, minus on delete) with one history row,
and a fertigation log's products are taken out of stock (moves rewritten with the log).
A log also stores its genset and that genset's running cost (D-132); costs are in costs.py.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, time
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.core import doneby
from app.core.errors import AppError
from app.core.events import publish
from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.inputs import calc as inputs_calc
from app.modules.inputs.models import StockMove, StockMoveKind
from app.modules.inputs.rates import load_rate_book
from app.modules.operations.models import Product
from app.modules.pivots import calc
from app.modules.pivots.models import (
    Pivot,
    PivotDirection,
    PivotLog,
    PivotLogKind,
    PivotLogProduct,
)
from app.modules.pivots.schemas import (
    PivotLogCalcOut,
    PivotLogIn,
    PivotLogListOut,
    PivotLogNutrientsOut,
    PivotLogOut,
    PivotLogProductCalcOut,
)
from app.modules.pivots.service import (
    HOUR_METER_LOG_ENTITY,
    _calibration,
    _jsonable,
    _record,
    _require_if_match,
    _require_pivot,
)
from app.modules.registry.models import Block

_HOURS = Decimal("0.001")
_CIRCLES = Decimal("0.0001")
_HPC = Decimal("0.0001")
_TWO = Decimal("0.01")
_THREE = Decimal("0.001")
# The product units each log unit can be taken from (same family, D-128).
_FAMILY = {"kg": ("kg", "g"), "l": ("l", "ml")}


def _q(value: Decimal | None, step: Decimal) -> Decimal | None:
    return None if value is None else value.quantize(step, rounding=ROUND_HALF_UP)


@dataclass
class _Line:
    """A product line with the label values its calculation uses (snapshot, P2d-fix)."""

    product: Product
    quantity: Decimal
    unit: str
    density_kg_l: Decimal | None
    n_pct: Decimal | None
    p2o5_pct: Decimal | None
    k2o_pct: Decimal | None


def _current_line(product: Product, quantity: Decimal, unit: str) -> _Line:
    """A line taking the product's current label values (create, edit and preview)."""
    return _Line(
        product=product,
        quantity=quantity,
        unit=unit,
        density_kg_l=product.density_kg_l,
        n_pct=product.nutrient_n_pct,
        p2o5_pct=product.nutrient_p2o5_pct,
        k2o_pct=product.nutrient_k2o_pct,
    )


def _stored_line(db: Session, item: PivotLogProduct) -> _Line:
    """A saved line with the label values stored on it; only the name comes from the product."""
    product = db.get(Product, item.product_id)
    if product is None:  # FK, and products in use cannot be deleted
        raise AppError("pivot_log.not_found", 404)
    return _Line(
        product=product,
        quantity=item.quantity,
        unit=item.unit,
        density_kg_l=item.density_kg_l,
        n_pct=item.nutrient_n_pct,
        p2o5_pct=item.nutrient_p2o5_pct,
        k2o_pct=item.nutrient_k2o_pct,
    )


def _area_ha(block: Block) -> Decimal | None:
    """Nutrients per ha use the block's net area only; without it, not_enough_data (D-128)."""
    area = block.net_area_ha
    return area if area is not None and area > 0 else None


def _lines(db: Session, block: Block, body: PivotLogIn) -> list[_Line]:
    errors: dict[str, str] = {}
    if body.hours is None and body.circles is None:
        errors["hours"] = "pivot_log.hours_or_circles"
    elif body.hours is not None and body.circles is not None:
        errors["circles"] = "pivot_log.hours_or_circles"
    if body.kind == "irrigation":
        if body.products:
            errors["products"] = "pivot_log.products_only_fertigation"
        if body.tank_fill_l is not None:
            errors["tank_fill_l"] = "pivot_log.tank_only_fertigation"
    elif not body.products:
        errors["products"] = "pivot_log.products_required"
    lines: list[_Line] = []
    for index, item in enumerate(body.products):
        product = db.get(Product, item.product_id)
        if product is None or product.farm_id != block.farm_id:
            errors[f"products.{index}.product_id"] = "pivot_log.product_unknown"
            continue
        unit = getattr(product.unit, "value", product.unit)
        if unit not in _FAMILY[item.unit]:
            errors[f"products.{index}.unit"] = "pivot_log.unit_mismatch"
            continue
        lines.append(_current_line(product, item.quantity, item.unit))
    if errors:
        raise AppError("validation_error", 422, errors)
    return lines


def _amounts(
    db: Session, block: Block, pivot: Pivot, body: PivotLogIn
) -> tuple[Decimal | None, Decimal | None, Decimal | None, str, Decimal | None, str]:
    """hours, circles, hours per circle, its label, mm applied and the mm label."""
    table = [(row.speed_pct, row.hours_per_circle) for row in _calibration(db, pivot)]
    hpc, hpc_label = calc.hours_per_circle(body.speed_pct, table)
    hours, circles = body.hours, body.circles
    if hpc is not None:
        if hours is not None:
            circles = calc.circles(hours, hpc)
        elif circles is not None:
            hours = calc.hours(circles, hpc)
    mm = None
    area_m2 = None if block.gross_area_ha is None else block.gross_area_ha * 10000
    if (
        circles is not None
        and hpc is not None
        and pivot.flow_l_s is not None
        and area_m2 is not None
        and area_m2 > 0
    ):
        per_circle = calc.pluviometry_mm_per_circle(pivot.flow_l_s, hpc, area_m2)
        mm = calc.mm_applied(circles, per_circle)
    return (
        _q(hours, _HOURS),
        _q(circles, _CIRCLES),
        _q(hpc, _HPC),
        hpc_label,
        _q(mm, _TWO),
        "calculated" if mm is not None else "not_enough_data",
    )


def _product_calcs(
    lines: list[_Line], tank_l: Decimal | None, area_ha: Decimal | None
) -> tuple[list[PivotLogProductCalcOut], PivotLogNutrientsOut]:
    out: list[PivotLogProductCalcOut] = []
    totals: dict[str, Decimal | None] = {"n": None, "p": None, "k": None}
    for line in lines:
        # kg lines as they are; litre lines need the label density, never an assumed one.
        kg = calc.product_kg(line.quantity, line.unit, line.density_kg_l)
        concentration = (
            calc.concentration_g_l(kg, tank_l) if kg is not None and tank_l is not None else None
        )
        per: dict[str, Decimal | None] = {}
        for key, pct in (
            ("n", line.n_pct),
            ("p", line.p2o5_pct),
            ("k", line.k2o_pct),
        ):
            value = None
            if kg is not None and pct is not None and area_ha is not None:
                value = calc.nutrient_kg_ha(kg, Decimal(pct), area_ha)
                totals[key] = (totals[key] or Decimal(0)) + value
            per[key] = value
        out.append(
            PivotLogProductCalcOut(
                product_id=line.product.id,
                product_name=line.product.name,
                quantity=line.quantity,
                unit=line.unit,  # type: ignore[arg-type]
                concentration_g_l=_q(concentration, _TWO),
                concentration_label="calculated"
                if concentration is not None
                else "not_enough_data",
                n_kg_ha=_q(per["n"], _THREE),
                p2o5_kg_ha=_q(per["p"], _THREE),
                k2o_kg_ha=_q(per["k"], _THREE),
                nutrients_label="calculated"
                if any(value is not None for value in per.values())
                else "not_enough_data",
            )
        )
    nutrients = PivotLogNutrientsOut(
        area_ha=area_ha,
        n_kg_ha=_q(totals["n"], _THREE),
        p2o5_kg_ha=_q(totals["p"], _THREE),
        k2o_kg_ha=_q(totals["k"], _THREE),
        label="calculated"
        if any(value is not None for value in totals.values())
        else "not_enough_data",
    )
    return out, nutrients


def _calc(
    db: Session, block: Block, pivot: Pivot, body: PivotLogIn
) -> tuple[PivotLogCalcOut, list[_Line]]:
    lines = _lines(db, block, body)
    hours, circles, hpc, hpc_label, mm, mm_label = _amounts(db, block, pivot, body)
    products, nutrients = _product_calcs(lines, body.tank_fill_l, _area_ha(block))
    return (
        PivotLogCalcOut(
            entered="hours" if body.hours is not None else "circles",
            hours=hours,
            circles=circles,
            hours_per_circle_used=hpc,
            hours_label=hpc_label,  # type: ignore[arg-type]
            mm_applied=mm,
            mm_label=mm_label,  # type: ignore[arg-type]
            products=products,
            nutrients=nutrients,
        ),
        lines,
    )


def preview(db: Session, block: Block, body: PivotLogIn) -> PivotLogCalcOut:
    """The live preview: the same calculation as a save, nothing stored."""
    pivot = _require_pivot(db, block)
    result, _lines_ = _calc(db, block, pivot, body)
    return result


def _log_out(db: Session, block: Block, row: PivotLog) -> PivotLogOut:
    # From the values stored at save time, so later product or block edits change nothing.
    lines = [_stored_line(db, item) for item in row.products]
    area = row.net_area_ha if row.net_area_ha is not None and row.net_area_ha > 0 else None
    products, nutrients = _product_calcs(lines, row.tank_fill_l, area)
    return PivotLogOut(
        id=row.id,
        block_id=row.block_id,
        pivot_id=row.pivot_id,
        kind=row.kind.value,  # type: ignore[arg-type]
        date=row.date,
        start_at=row.start_at,
        start_time=_farm_time(db, block, row.start_at),
        speed_pct=row.speed_pct,
        direction=row.direction.value,  # type: ignore[arg-type]
        entered=row.entered,  # type: ignore[arg-type]
        hours=row.hours,
        circles=row.circles,
        hours_per_circle_used=row.hours_per_circle_used,
        hours_label=row.hours_label,  # type: ignore[arg-type]
        mm_applied=row.mm_applied,
        mm_label="calculated" if row.mm_applied is not None else "not_enough_data",
        tank_fill_l=row.tank_fill_l,
        notes=row.notes,
        products=products,
        nutrients=nutrients,
        done_by=doneby.out(db, row.done_by_worker_id, row.entered_by),
        entered_by=row.entered_by,
        version=row.version,
        created_at=row.created_at,
    )


def _load_log(db: Session, block: Block, log_id: uuid.UUID) -> PivotLog:
    row = db.scalar(
        select(PivotLog)
        .options(selectinload(PivotLog.products))
        .where(
            PivotLog.id == log_id, PivotLog.block_id == block.id, PivotLog.farm_id == block.farm_id
        )
    )
    if row is None:
        raise AppError("pivot_log.not_found", 404)
    return row


def list_logs(db: Session, block: Block) -> PivotLogListOut:
    pivot = _require_pivot(db, block)
    rows = db.scalars(
        select(PivotLog)
        .options(selectinload(PivotLog.products))
        .where(PivotLog.pivot_id == pivot.id, PivotLog.farm_id == block.farm_id)
        .order_by(PivotLog.date.desc(), PivotLog.created_at.desc())
    ).all()
    return PivotLogListOut(
        logs=[_log_out(db, block, row) for row in rows], hour_meter_h=pivot.hour_meter_h
    )


def _move_hour_meter(
    db: Session, pivot: Pivot, user: AppUser, before: Decimal | None, after: Decimal | None
) -> None:
    """hour_meter_h += (after - before), with one history row. An unset meter stays unset."""
    delta = (after or Decimal(0)) - (before or Decimal(0))
    if delta == 0 or pivot.hour_meter_h is None:
        return
    old = pivot.hour_meter_h
    new = old + delta
    if new < 0:
        raise AppError("validation_error", 422, {"hours": "pivot_log.hour_meter_below_zero"})
    # hour_meter_set_at stays the last manual set; the history row dates this move.
    pivot.hour_meter_h = _q(new, _TWO)
    _record(
        db,
        pivot,
        user,
        HOUR_METER_LOG_ENTITY,
        {"hour_meter_h": [_jsonable(old), _jsonable(pivot.hour_meter_h)]},
        None,
    )


def _write_stock(db: Session, row: PivotLog, lines: list[_Line], user: AppUser) -> None:
    """Replace this log's stock uses: one move out per product, in the product's own unit."""
    db.execute(delete(StockMove).where(StockMove.pivot_log_id == row.id))
    for line in lines:
        unit = getattr(line.product.unit, "value", line.product.unit)
        qty = inputs_calc.convert_qty(line.quantity, line.unit, unit)
        db.add(
            StockMove(
                farm_id=row.farm_id,
                product_id=line.product.id,
                date=row.date,
                qty=-qty,
                kind=StockMoveKind.use,
                pivot_log_id=row.id,
                user_id=user.id,
            )
        )


def _zone(db: Session, block: Block) -> ZoneInfo:
    farm = db.get(Farm, block.farm_id)
    if farm is None:
        raise AppError("farm.not_found", 404)
    return ZoneInfo(farm.timezone)


def _start_at(db: Session, block: Block, body: PivotLogIn) -> datetime | None:
    """The run's start: the log date and HH:MM read as wall time in the farm's time zone."""
    if body.start_time is None:
        return None
    hour, minute = (int(part) for part in body.start_time.split(":"))
    return datetime.combine(body.date, time(hour, minute), tzinfo=_zone(db, block))


def _farm_time(db: Session, block: Block, start_at: datetime | None) -> str | None:
    """start_at shown as HH:MM in the farm's time zone, whatever the browser's zone."""
    if start_at is None:
        return None
    return start_at.astimezone(_zone(db, block)).strftime("%H:%M")


def _apply(
    db: Session,
    block: Block,
    row: PivotLog,
    body: PivotLogIn,
    result: PivotLogCalcOut,
    lines: list[_Line],
) -> None:
    """Write the log, re-taking the current net area and product values (the snapshot)."""
    row.kind = PivotLogKind(body.kind)
    row.date = body.date
    row.start_at = _start_at(db, block, body)
    row.net_area_ha = block.net_area_ha
    row.speed_pct = body.speed_pct
    row.direction = PivotDirection(body.direction)
    row.entered = result.entered
    row.hours = result.hours
    row.circles = result.circles
    row.hours_per_circle_used = result.hours_per_circle_used
    row.hours_label = result.hours_label
    row.mm_applied = result.mm_applied
    row.tank_fill_l = body.tank_fill_l
    notes = (body.notes or "").strip()
    row.notes = notes or None
    row.products = [
        PivotLogProduct(
            farm_id=row.farm_id,
            product_id=line.product.id,
            quantity=line.quantity,
            unit=line.unit,
            sort=index,
            density_kg_l=line.density_kg_l,
            nutrient_n_pct=line.n_pct,
            nutrient_p2o5_pct=line.p2o5_pct,
            nutrient_k2o_pct=line.k2o_pct,
        )
        for index, line in enumerate(lines)
    ]


def _take_genset(db: Session, pivot: Pivot, row: PivotLog, *, new_date: bool) -> None:
    """Store the genset and its rate on the log's day (D-132, same rule as D-131).

    A log keeps its genset and rate; another date takes that day's rate, and a log without a
    genset takes the pivot's current one.
    """
    if row.genset_machine_id is None and pivot.genset_machine_id is not None:
        row.genset_machine_id = pivot.genset_machine_id
        new_date = True
    if row.genset_machine_id is None or not new_date:
        return
    farm = db.get(Farm, row.farm_id)
    if farm is not None:
        row.genset_dzd_per_h = load_rate_book(db, farm).machine(row.genset_machine_id, row.date)


def create_log(db: Session, block: Block, user: AppUser, body: PivotLogIn) -> PivotLogOut:
    pivot = _require_pivot(db, block)
    result, lines = _calc(db, block, pivot, body)
    row = PivotLog(
        farm_id=block.farm_id,
        pivot_id=pivot.id,
        block_id=block.id,
        done_by_worker_id=doneby.resolve(db, block.farm_id, user, body.done_by_worker_id),
        entered_by=user.id,
        version=1,
    )
    _apply(db, block, row, body, result, lines)
    _take_genset(db, pivot, row, new_date=True)
    db.add(row)
    db.flush()
    _move_hour_meter(db, pivot, user, None, row.hours)
    _write_stock(db, row, lines, user)
    if lines:
        publish("stock.moved", {"db": db, "farm_id": block.farm_id})
    db.commit()
    db.refresh(row)
    return _log_out(db, block, row)


def update_log(
    db: Session,
    block: Block,
    user: AppUser,
    log_id: uuid.UUID,
    body: PivotLogIn,
    if_match: str | None,
) -> PivotLogOut:
    pivot = _require_pivot(db, block)
    row = _load_log(db, block, log_id)
    _require_if_match(row.version, if_match)
    had_stock = bool(row.products)
    before_hours, before_date = row.hours, row.date
    result, lines = _calc(db, block, pivot, body)
    _apply(db, block, row, body, result, lines)
    _take_genset(db, pivot, row, new_date=row.date != before_date)
    if "done_by_worker_id" in body.model_fields_set:
        row.done_by_worker_id = doneby.resolve(db, block.farm_id, user, body.done_by_worker_id)
    row.version += 1
    row.updated_at = datetime.now(UTC)
    db.flush()
    _move_hour_meter(db, pivot, user, before_hours, row.hours)
    _write_stock(db, row, lines, user)
    if lines or had_stock:
        publish("stock.moved", {"db": db, "farm_id": block.farm_id})
    db.commit()
    db.refresh(row)
    return _log_out(db, block, row)


def delete_log(
    db: Session, block: Block, user: AppUser, log_id: uuid.UUID, if_match: str | None
) -> None:
    """Delete a log: its hours come off the hour meter and its stock uses are reversed."""
    pivot = _require_pivot(db, block)
    row = _load_log(db, block, log_id)
    _require_if_match(row.version, if_match)
    had_stock = bool(row.products)
    _move_hour_meter(db, pivot, user, row.hours, None)
    db.execute(delete(StockMove).where(StockMove.pivot_log_id == row.id))
    db.delete(row)
    if had_stock:
        publish("stock.moved", {"db": db, "farm_id": block.farm_id})
    db.commit()


__all__ = [
    "HOUR_METER_LOG_ENTITY",
    "create_log",
    "delete_log",
    "list_logs",
    "preview",
    "update_log",
]
