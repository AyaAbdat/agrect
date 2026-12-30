"""Inputs and cost: prices, stock moves, and cost lines.

Product uses and water cost lines are posted automatically from operations and
irrigation events through the in-process event bus. A cost line is written only
where a price exists for its date; a missing price is never an error.

Source: AGRECT system design — Inputs and cost.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Select, delete, select
from sqlalchemy.orm import Session, selectinload

from app.core.access import current_access, farm_allowed, visible_blocks_clause
from app.core.errors import AppError
from app.core.events import publish, subscribe
from app.core.seasons import DEFAULT_START, FarmSeasons, bounds, season_groups
from app.modules.auth.models import AppUser
from app.modules.equipment.models import MachineUse
from app.modules.farms.models import Farm
from app.modules.inputs import calc
from app.modules.inputs.jobs import fill_missing_rates, job_lines, on_task_saved
from app.modules.inputs.models import (
    CostLine,
    CostRefKind,
    CostSource,
    Price,
    PriceResource,
    StockMove,
    StockMoveKind,
)
from app.modules.inputs.operation_rates import (
    HourPrice,
    labour_hours_by_rate,
    machine_hours_by_rate,
    take_rates,
    unrated_labour,
    unrated_operations,
)
from app.modules.inputs.rates import RateBook, farm_counts, farm_switches, load_rate_book
from app.modules.inputs.schemas import (
    BlockCostsOut,
    CostByJobOut,
    CostByOperationOut,
    FarmCostBlockOut,
    FarmCostsOut,
    FarmLevelCostsOut,
    PriceIn,
    PriceListOut,
    PriceOut,
    PricePatch,
    StockItemOut,
    StockMoveIn,
    StockMoveListOut,
    StockMoveOut,
    StockOut,
    UnitMismatchOut,
)
from app.modules.labour.attendance import fill_missing_wages
from app.modules.operations.models import Operation, OperationProduct, Product
from app.modules.pivots.log_costs import LogCosts, PivotAmounts, load_log_costs
from app.modules.pivots.models import PivotLog
from app.modules.registry.models import Block, RecordVersion
from app.modules.soilwater.models import IrrigationEvent
from app.modules.tasks.models import FarmTask

_PRICE_ENTITY = "price"
_PRICE_FIELDS = ("valid_from", "dzd_per_unit", "note")

_RESOURCE_UNIT = {
    PriceResource.water_m3: "m3",
    PriceResource.labour_h: "h",
    PriceResource.machine_h: "h",
    PriceResource.energy_kwh: "kwh",
    PriceResource.fuel_l: "l",
}

# Resources priced per operation (labour, machine, fuel), in missing_prices order.
_OPERATION_RESOURCES = (PriceResource.labour_h, PriceResource.machine_h, PriceResource.fuel_l)


def _resource_code(resource: PriceResource) -> str:
    """Code sent in missing_prices for an unpriced resource, e.g. ``resource.labour_h``."""
    return f"resource.{resource.value}"


def _zone(farm: Farm) -> ZoneInfo:
    return ZoneInfo(farm.timezone)


def _local_date(ts: datetime, zone: ZoneInfo) -> date:
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return ts.astimezone(zone).date()


def _hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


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


def _require_reason(reason: str | None) -> str:
    cleaned = "" if reason is None else reason.strip()
    if cleaned == "":
        raise AppError("validation_error", 422, {"reason": "record.reason_required"})
    return cleaned


def _add_history(
    db: Session,
    *,
    farm_id: uuid.UUID,
    entity_id: uuid.UUID,
    version: int,
    user: AppUser,
    changed: list[str],
    reason: str | None,
) -> None:
    db.add(
        RecordVersion(
            farm_id=farm_id,
            entity_type=_PRICE_ENTITY,
            entity_id=entity_id,
            version=version,
            changed_fields=changed,
            reason=reason,
            user_id=user.id,
            changed_at=datetime.now(UTC),
        )
    )


def _price_for(
    db: Session,
    farm_id: uuid.UUID,
    resource: PriceResource,
    product_id: uuid.UUID | None,
    on: date,
) -> Price | None:
    """Latest price for a resource whose valid_from is on or before ``on``."""
    stmt = select(Price).where(
        Price.farm_id == farm_id,
        Price.resource == resource,
        Price.valid_from <= on,
    )
    if product_id is None:
        stmt = stmt.where(Price.product_id.is_(None))
    else:
        stmt = stmt.where(Price.product_id == product_id)
    stmt = stmt.order_by(Price.valid_from.desc(), Price.created_at.desc())
    return db.scalars(stmt.limit(1)).first()


class PriceBook:
    """A farm's prices loaded once; ``price_for`` follows the same rule as ``_price_for``.

    The latest price whose valid_from is on or before the date wins; on a tie the
    most recently created one (D-072).
    """

    def __init__(self, prices: Iterable[Price]) -> None:
        by_key: dict[tuple[PriceResource, uuid.UUID | None], list[Price]] = defaultdict(list)
        for price in prices:
            by_key[(price.resource, price.product_id)].append(price)
        for rows in by_key.values():
            rows.sort(key=lambda row: (row.valid_from, row.created_at), reverse=True)
        self._by_key = dict(by_key)

    def price_for(
        self, resource: PriceResource, product_id: uuid.UUID | None, on: date
    ) -> Price | None:
        for price in self._by_key.get((resource, product_id), []):
            if price.valid_from <= on:
                return price
        return None


def load_price_book(db: Session, farm_id: uuid.UUID) -> PriceBook:
    """Every price of the farm in one query."""
    return PriceBook(db.scalars(select(Price).where(Price.farm_id == farm_id)).all())


# --- posting ---------------------------------------------------------------


def _line_qty_in_product_unit(line: OperationProduct, product: Product) -> Decimal | None:
    try:
        return calc.convert_qty(line.total_qty, line.total_unit.value, product.unit.value)
    except calc.CalcInputError:
        return None


def _replace_operation_moves(db: Session, operation: Operation) -> None:
    db.execute(
        delete(StockMove).where(
            StockMove.operation_id == operation.id,
            StockMove.kind == StockMoveKind.use,
        )
    )
    for line in operation.products:
        product = line.product
        qty = _line_qty_in_product_unit(line, product)
        if qty is None:
            continue
        db.add(
            StockMove(
                farm_id=operation.farm_id,
                product_id=product.id,
                date=operation.date,
                qty=-qty,
                kind=StockMoveKind.use,
                operation_id=operation.id,
                user_id=operation.user_id,
            )
        )


def _replace_operation_cost(db: Session, operation: Operation) -> None:
    """Products and fuel at the price of the day, hours at the rates stored (D-131)."""
    db.execute(
        delete(CostLine).where(
            CostLine.ref_kind == CostRefKind.operation,
            CostLine.ref_id == operation.id,
        )
    )
    for line in operation.products:
        product = line.product
        qty = _line_qty_in_product_unit(line, product)
        if qty is None:
            continue
        price = _price_for(db, operation.farm_id, PriceResource.product, product.id, operation.date)
        if price is None:
            continue
        dzd = calc.line_cost(qty, price.dzd_per_unit)
        db.add(
            CostLine(
                farm_id=operation.farm_id,
                block_id=operation.block_id,
                date=operation.date,
                source=CostSource.product,
                ref_kind=CostRefKind.operation,
                ref_id=operation.id,
                qty=qty,
                unit=product.unit.value,
                dzd=dzd,
                price_id=price.id,
                inputs_hash=_hash(
                    {
                        "qty": format(qty, "f"),
                        "price_id": str(price.id),
                        "date": operation.date.isoformat(),
                    }
                ),
            )
        )
    _hours_lines(db, operation, CostSource.labour, labour_hours_by_rate(db, operation.id))
    _add_machine_costs(db, operation)


def _hours_lines(
    db: Session, operation: Operation, source: CostSource, hours: Mapping[Decimal, Decimal]
) -> None:
    """A cost line hours × rate for each rate stored on the operation (D-131)."""
    for dzd_per_h, qty in hours.items():
        db.add(
            CostLine(
                farm_id=operation.farm_id,
                block_id=operation.block_id,
                date=operation.date,
                source=source,
                ref_kind=CostRefKind.operation,
                ref_id=operation.id,
                qty=qty,
                unit="h",
                dzd=calc.line_cost(qty, dzd_per_h),
                inputs_hash=_hash(
                    {
                        "qty": format(qty, "f"),
                        "rate": format(dzd_per_h, "f"),
                        "date": operation.date.isoformat(),
                    }
                ),
            )
        )


def _resource_line(
    db: Session,
    operation: Operation,
    *,
    resource: PriceResource,
    source: CostSource,
    qty: Decimal,
    unit: str,
) -> None:
    """Cost line qty × price for a priced resource; nothing when no price exists."""
    price = _price_for(db, operation.farm_id, resource, None, operation.date)
    if price is None:
        return
    db.add(
        CostLine(
            farm_id=operation.farm_id,
            block_id=operation.block_id,
            date=operation.date,
            source=source,
            ref_kind=CostRefKind.operation,
            ref_id=operation.id,
            qty=qty,
            unit=unit,
            dzd=calc.line_cost(qty, price.dzd_per_unit),
            price_id=price.id,
            inputs_hash=_hash(
                {
                    "qty": format(qty, "f"),
                    "price_id": str(price.id),
                    "date": operation.date.isoformat(),
                }
            ),
        )
    )


def _add_machine_costs(db: Session, operation: Operation) -> None:
    """Hours × the rate stored for each machine; fuel_l × fuel price."""
    uses = db.scalars(select(MachineUse).where(MachineUse.operation_id == operation.id)).all()
    _hours_lines(db, operation, CostSource.machine, machine_hours_by_rate(uses))
    fuels = [use.fuel_l for use in uses if use.fuel_l is not None]
    if fuels:
        _resource_line(
            db,
            operation,
            resource=PriceResource.fuel_l,
            source=CostSource.fuel,
            qty=sum(fuels, Decimal(0)),
            unit="l",
        )


def _hour_price(prices: PriceBook) -> HourPrice:
    def price(resource: PriceResource, on: date) -> Decimal | None:
        row = prices.price_for(resource, None, on)
        return None if row is None else row.dzd_per_unit

    return price


def _post_operation(db: Session, farm: Farm, operation: Operation) -> None:
    _replace_operation_moves(db, operation)
    prices = load_price_book(db, farm.id)
    take_rates(db, operation, load_rate_book(db, farm), _hour_price(prices))
    _replace_operation_cost(db, operation)


def _add_water_cost(
    db: Session, farm: Farm, block: Block, event: IrrigationEvent, on: date
) -> None:
    price = _price_for(db, farm.id, PriceResource.water_m3, None, on)
    if price is None:
        return
    dzd = calc.water_cost(event.volume_m3, price.dzd_per_unit)
    db.add(
        CostLine(
            farm_id=farm.id,
            block_id=block.id,
            date=on,
            source=CostSource.water,
            ref_kind=CostRefKind.irrigation,
            ref_id=event.id,
            qty=event.volume_m3,
            unit="m3",
            dzd=dzd,
            price_id=price.id,
            inputs_hash=_hash(
                {
                    "qty": format(event.volume_m3, "f"),
                    "price_id": str(price.id),
                    "date": on.isoformat(),
                }
            ),
        )
    )


def _load_operation(db: Session, operation_id: uuid.UUID) -> Operation | None:
    return db.scalar(
        select(Operation)
        .options(selectinload(Operation.products).selectinload(OperationProduct.product))
        .where(Operation.id == operation_id)
    )


def _on_operation_logged(payload: dict[str, Any]) -> None:
    db: Session = payload["db"]
    operation_id: uuid.UUID = payload["operation_id"]
    operation = _load_operation(db, operation_id)
    farm = db.get(Farm, operation.farm_id) if operation is not None else None
    if operation is None or farm is None:
        # Deleted: stock uses cascade away with the operation; clear cost lines.
        db.execute(
            delete(StockMove).where(
                StockMove.operation_id == operation_id,
                StockMove.kind == StockMoveKind.use,
            )
        )
        db.execute(
            delete(CostLine).where(
                CostLine.ref_kind == CostRefKind.operation,
                CostLine.ref_id == operation_id,
            )
        )
        return
    _post_operation(db, farm, operation)


def _on_irrigation_logged(payload: dict[str, Any]) -> None:
    db: Session = payload["db"]
    block_id: uuid.UUID = payload["block_id"]
    from_date: date = payload["from_date"]
    block = db.get(Block, block_id)
    if block is None:
        return
    farm = db.get(Farm, block.farm_id)
    if farm is None:
        return
    zone = _zone(farm)
    db.execute(
        delete(CostLine).where(
            CostLine.block_id == block_id,
            CostLine.source == CostSource.water,
            CostLine.date >= from_date,
        )
    )
    events = db.scalars(select(IrrigationEvent).where(IrrigationEvent.block_id == block_id)).all()
    for event in events:
        day = _local_date(event.start_at, zone)
        if day < from_date:
            continue
        _add_water_cost(db, farm, block, event, day)


def _recompute_products(db: Session, farm: Farm, product_id: uuid.UUID) -> None:
    operations = db.scalars(
        select(Operation)
        .options(selectinload(Operation.products).selectinload(OperationProduct.product))
        .where(
            Operation.farm_id == farm.id,
            Operation.id.in_(
                select(OperationProduct.operation_id).where(
                    OperationProduct.product_id == product_id
                )
            ),
        )
    ).all()
    for operation in operations:
        _replace_operation_cost(db, operation)


def _farm_operations(
    db: Session, farm: Farm, ids: Collection[uuid.UUID] | Select[tuple[uuid.UUID]]
) -> list[Operation]:
    return list(
        db.scalars(
            select(Operation)
            .options(selectinload(Operation.products).selectinload(OperationProduct.product))
            .where(Operation.farm_id == farm.id, Operation.id.in_(ids))
        ).all()
    )


def _recompute_fuel(db: Session, farm: Farm) -> None:
    """Re-post the cost of every operation that logged fuel."""
    ids = select(MachineUse.operation_id).where(
        MachineUse.farm_id == farm.id, MachineUse.fuel_l.is_not(None)
    )
    for operation in _farm_operations(db, farm, ids):
        _replace_operation_cost(db, operation)


def fill_missing_operation_rates(db: Session, farm: Farm) -> None:
    """Give a rate to hours that had none on their day; stored rates never change (D-131)."""
    ids = unrated_operations(db, farm.id)
    if not ids:
        return
    book, price = load_rate_book(db, farm), _hour_price(load_price_book(db, farm.id))
    for operation in _farm_operations(db, farm, ids):
        take_rates(db, operation, book, price)
        _replace_operation_cost(db, operation)


def fill_missing_hour_rates(db: Session, farm: Farm) -> None:
    """After a wage or machine rate changes: operations, tasks and pivot logs that had none."""
    db.flush()
    fill_missing_operation_rates(db, farm)
    book = load_rate_book(db, farm)
    fill_missing_rates(db, farm, book)
    fill_missing_wages(db, farm, book)
    for log in db.scalars(
        select(PivotLog).where(
            PivotLog.farm_id == farm.id,
            PivotLog.genset_machine_id.is_not(None),
            PivotLog.genset_dzd_per_h.is_(None),
        )
    ):
        if log.genset_machine_id is not None:
            log.genset_dzd_per_h = book.machine(log.genset_machine_id, log.date)


def _recompute_water(db: Session, farm: Farm) -> None:
    db.execute(
        delete(CostLine).where(
            CostLine.farm_id == farm.id,
            CostLine.source == CostSource.water,
        )
    )
    zone = _zone(farm)
    events = db.scalars(select(IrrigationEvent).where(IrrigationEvent.farm_id == farm.id)).all()
    for event in events:
        block = db.get(Block, event.block_id)
        if block is None:
            continue
        _add_water_cost(db, farm, block, event, _local_date(event.start_at, zone))


def _recompute_after_price(
    db: Session,
    farm: Farm,
    resource: PriceResource,
    product_id: uuid.UUID | None,
) -> None:
    if resource == PriceResource.product and product_id is not None:
        _recompute_products(db, farm, product_id)
    elif resource == PriceResource.water_m3:
        _recompute_water(db, farm)
    elif resource == PriceResource.fuel_l:
        _recompute_fuel(db, farm)
    elif resource in (PriceResource.labour_h, PriceResource.machine_h):
        fill_missing_operation_rates(db, farm)
    # energy has no cost lines yet (module comes later).


# --- prices ----------------------------------------------------------------


def _price_out(row: Price) -> PriceOut:
    return PriceOut(
        id=row.id,
        farm_id=row.farm_id,
        product_id=row.product_id,
        resource=row.resource,
        valid_from=row.valid_from,
        dzd_per_unit=row.dzd_per_unit,
        unit=row.unit,
        note=row.note,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _product_for_farm(db: Session, farm: Farm, product_id: uuid.UUID) -> Product:
    product = db.get(Product, product_id)
    if product is None or product.farm_id != farm.id:
        raise AppError("validation_error", 422, {"product_id": "inputs.product_not_in_farm"})
    return product


def _price_or_404(db: Session, user: AppUser, price_id: uuid.UUID) -> tuple[Price, Farm]:
    row = db.get(Price, price_id)
    if row is None:
        raise AppError("price.not_found", 404)
    farm = db.get(Farm, row.farm_id)
    if farm is None or not farm_allowed(db, user, farm):
        raise AppError("price.not_found", 404)
    return row, farm


def list_prices(db: Session, farm: Farm) -> PriceListOut:
    rows = db.scalars(
        select(Price)
        .where(Price.farm_id == farm.id)
        .order_by(Price.valid_from.desc(), Price.created_at.desc())
    ).all()
    return PriceListOut(prices=[_price_out(row) for row in rows])


def create_price(
    db: Session, farm: Farm, user: AppUser, body: PriceIn, *, commit: bool = True
) -> PriceOut:
    if body.dzd_per_unit <= 0:
        raise AppError("validation_error", 422, {"dzd_per_unit": "inputs.price_must_be_positive"})
    if body.resource == PriceResource.product:
        if body.product_id is None:
            raise AppError("validation_error", 422, {"product_id": "inputs.product_required"})
        product = _product_for_farm(db, farm, body.product_id)
        unit = product.unit.value
        product_id: uuid.UUID | None = product.id
    else:
        if body.product_id is not None:
            raise AppError("validation_error", 422, {"product_id": "inputs.product_not_allowed"})
        unit = _RESOURCE_UNIT[body.resource]
        product_id = None
    now = datetime.now(UTC)
    row = Price(
        farm_id=farm.id,
        product_id=product_id,
        resource=body.resource,
        valid_from=body.valid_from,
        dzd_per_unit=body.dzd_per_unit,
        unit=unit,
        note=body.note,
        version=1,
        updated_at=now,
    )
    db.add(row)
    db.flush()
    _add_history(
        db,
        farm_id=farm.id,
        entity_id=row.id,
        version=row.version,
        user=user,
        changed=list(_PRICE_FIELDS),
        reason=None,
    )
    _recompute_after_price(db, farm, body.resource, product_id)
    if commit:
        db.commit()
    db.refresh(row)
    return _price_out(row)


def update_price(
    db: Session,
    user: AppUser,
    price_id: uuid.UUID,
    body: PricePatch,
    if_match: str | None,
) -> PriceOut:
    row, farm = _price_or_404(db, user, price_id)
    _require_if_match(row.version, if_match)
    reason = _require_reason(body.reason)
    before = {field: getattr(row, field) for field in _PRICE_FIELDS}
    if body.valid_from is not None:
        row.valid_from = body.valid_from
    if body.dzd_per_unit is not None:
        if body.dzd_per_unit <= 0:
            raise AppError(
                "validation_error", 422, {"dzd_per_unit": "inputs.price_must_be_positive"}
            )
        row.dzd_per_unit = body.dzd_per_unit
    if "note" in body.model_fields_set:
        row.note = body.note
    changed = [field for field in _PRICE_FIELDS if getattr(row, field) != before[field]]
    row.version += 1
    row.updated_at = datetime.now(UTC)
    db.flush()
    _add_history(
        db,
        farm_id=farm.id,
        entity_id=row.id,
        version=row.version,
        user=user,
        changed=changed,
        reason=reason,
    )
    _recompute_after_price(db, farm, row.resource, row.product_id)
    db.commit()
    db.refresh(row)
    return _price_out(row)


def delete_price(
    db: Session,
    user: AppUser,
    price_id: uuid.UUID,
    if_match: str | None,
    reason: str | None,
) -> None:
    row, farm = _price_or_404(db, user, price_id)
    _require_if_match(row.version, if_match)
    cleaned = _require_reason(reason)
    resource = row.resource
    product_id = row.product_id
    row.version += 1
    _add_history(
        db,
        farm_id=farm.id,
        entity_id=row.id,
        version=row.version,
        user=user,
        changed=["deleted"],
        reason=cleaned,
    )
    db.delete(row)
    db.flush()
    _recompute_after_price(db, farm, resource, product_id)
    db.commit()


# --- stock moves -----------------------------------------------------------


def _move_out(row: StockMove) -> StockMoveOut:
    return StockMoveOut(
        id=row.id,
        farm_id=row.farm_id,
        product_id=row.product_id,
        date=row.date,
        qty=row.qty,
        kind=row.kind,
        operation_id=row.operation_id,
        pivot_log_id=row.pivot_log_id,
        note=row.note,
        created_at=row.created_at,
    )


def _move_or_404(db: Session, user: AppUser, move_id: uuid.UUID) -> StockMove:
    row = db.get(StockMove, move_id)
    if row is None:
        raise AppError("stock_move.not_found", 404)
    farm = db.get(Farm, row.farm_id)
    if farm is None or not farm_allowed(db, user, farm):
        raise AppError("stock_move.not_found", 404)
    return row


def list_stock_moves(db: Session, farm: Farm) -> StockMoveListOut:
    rows = db.scalars(
        select(StockMove)
        .where(StockMove.farm_id == farm.id)
        .order_by(StockMove.date.desc(), StockMove.created_at.desc())
    ).all()
    return StockMoveListOut(moves=[_move_out(row) for row in rows])


def create_stock_move(
    db: Session, farm: Farm, user: AppUser, body: StockMoveIn, *, commit: bool = True
) -> StockMoveOut:
    if body.kind not in (StockMoveKind.purchase, StockMoveKind.adjustment):
        raise AppError("validation_error", 422, {"kind": "inputs.move_kind_not_allowed"})
    _product_for_farm(db, farm, body.product_id)
    row = StockMove(
        farm_id=farm.id,
        product_id=body.product_id,
        date=body.date,
        qty=body.qty,
        kind=body.kind,
        operation_id=None,
        note=body.note,
        user_id=user.id,
    )
    db.add(row)
    db.flush()
    publish("stock.moved", {"db": db, "farm_id": farm.id})
    if commit:
        db.commit()
    db.refresh(row)
    return _move_out(row)


def delete_stock_move(db: Session, user: AppUser, move_id: uuid.UUID) -> None:
    row = _move_or_404(db, user, move_id)
    if row.kind == StockMoveKind.use:
        raise AppError("inputs.use_not_deletable", 409)
    farm_id = row.farm_id
    db.delete(row)
    db.flush()
    publish("stock.moved", {"db": db, "farm_id": farm_id})
    db.commit()


def _mismatch_counts(db: Session, farm_id: uuid.UUID) -> dict[uuid.UUID, int]:
    lines = db.scalars(
        select(OperationProduct)
        .options(selectinload(OperationProduct.product))
        .join(Operation, OperationProduct.operation_id == Operation.id)
        .where(Operation.farm_id == farm_id)
    ).all()
    counts: dict[uuid.UUID, int] = {}
    for line in lines:
        product = line.product
        if product is None:
            continue
        if not calc.units_compatible(line.total_unit.value, product.unit.value):
            counts[product.id] = counts.get(product.id, 0) + 1
    return counts


def _low(on_hand: Decimal, min_stock: Decimal | None, mismatches: int) -> bool | None:
    """On hand below min_stock; None when no level is set or unit mismatches make it unknown."""
    if min_stock is None or mismatches > 0:
        return None
    return on_hand < min_stock


def get_stock(db: Session, farm: Farm) -> StockOut:
    products = db.scalars(
        select(Product).where(Product.farm_id == farm.id).order_by(Product.name, Product.id)
    ).all()
    moves = db.scalars(select(StockMove).where(StockMove.farm_id == farm.id)).all()
    season_first, season_last = bounds(FarmSeasons.load(db, farm).current(), DEFAULT_START)
    mismatch_counts = _mismatch_counts(db, farm.id)
    by_product: dict[uuid.UUID, list[StockMove]] = {}
    for move in moves:
        by_product.setdefault(move.product_id, []).append(move)
    items: list[StockItemOut] = []
    for product in products:
        product_moves = by_product.get(product.id, [])
        on_hand = sum((move.qty for move in product_moves), Decimal(0))
        uses = sum(
            (
                -move.qty
                for move in product_moves
                if move.kind == StockMoveKind.use and season_first <= move.date <= season_last
            ),
            Decimal(0),
        )
        purchases = [move.date for move in product_moves if move.kind == StockMoveKind.purchase]
        items.append(
            StockItemOut(
                product_id=product.id,
                product_name=product.name,
                unit=product.unit.value,
                on_hand=on_hand,
                last_purchase=max(purchases) if purchases else None,
                uses_this_season=uses,
                unit_mismatch_count=mismatch_counts.get(product.id, 0),
                low=_low(on_hand, product.min_stock, mismatch_counts.get(product.id, 0)),
            )
        )
    return StockOut(items=items)


# --- costs -----------------------------------------------------------------


def _block_cost_lines(db: Session, block_id: uuid.UUID, start: date, end: date) -> list[CostLine]:
    return list(
        db.scalars(
            select(CostLine).where(
                CostLine.block_id == block_id,
                CostLine.date >= start,
                CostLine.date <= end,
            )
        ).all()
    )


def _block_names(db: Session, block_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not block_ids:
        return {}
    rows = db.execute(select(Block.id, Block.name).where(Block.id.in_(block_ids))).all()
    return {row[0]: row[1] for row in rows}


def scan_operations(
    operations: Iterable[Operation],
    prices: PriceBook,
    unrated_labour_ids: Collection[uuid.UUID],
    machine_uses: Mapping[uuid.UUID, Sequence[MachineUse]],
    block_names: Mapping[uuid.UUID, str],
    switches: RateBook,
    jobs: Iterable[FarmTask] = (),
) -> tuple[list[str], list[UnitMismatchOut]]:
    """missing_prices and unit_mismatches for a set of operations (D-072, D-075, D-083).

    missing_prices = product names used on a date without a price (sorted), then the
    codes of labour, machine and fuel used on a date without a price, in that order.
    Hours are missing when the operation stored no rate for them (D-131):
    ``unrated_labour_ids`` are the operations with such labour. Switched-off kinds are never
    missing.
    unit_mismatches = operation lines whose unit cannot convert to the product unit,
    newest first. Products are loaded on the operations; nothing is queried here.
    """
    names: set[str] = set()
    mismatches: list[UnitMismatchOut] = []
    unrated: set[PriceResource] = set()
    fuel_days: set[date] = set()
    for operation in operations:
        if operation.id in unrated_labour_ids:
            unrated.add(PriceResource.labour_h)
        for use in machine_uses.get(operation.id, []):
            if use.dzd_per_h is None:
                unrated.add(PriceResource.machine_h)
            if use.fuel_l is not None:
                fuel_days.add(operation.date)
        for line in operation.products:
            product = line.product
            if not calc.units_compatible(line.total_unit.value, product.unit.value):
                mismatches.append(
                    UnitMismatchOut(
                        operation_id=operation.id,
                        block_id=operation.block_id,
                        block_name=block_names.get(operation.block_id, ""),
                        date=operation.date,
                        product=product.name,
                        operation_unit=line.total_unit.value,
                        product_unit=product.unit.value,
                    )
                )
                continue
            if prices.price_for(PriceResource.product, product.id, operation.date) is None:
                names.add(product.name)
    if not switches.count_labour:
        unrated.discard(PriceResource.labour_h)
    if not switches.count_equipment:
        unrated.discard(PriceResource.machine_h)
    if any(prices.price_for(PriceResource.fuel_l, None, day) is None for day in fuel_days):
        unrated.add(PriceResource.fuel_l)
    for job in jobs:
        unrated |= job_lines(job, switches, counted_only=True)[1]
    missing = sorted(names) + [
        _resource_code(resource) for resource in _OPERATION_RESOURCES if resource in unrated
    ]
    return missing, newest_first(mismatches)


def newest_first(rows: list[UnitMismatchOut]) -> list[UnitMismatchOut]:
    return sorted(
        rows,
        key=lambda row: (row.date, str(row.operation_id or row.pivot_log_id), row.product),
        reverse=True,
    )


def merge_missing(*lists: Iterable[str]) -> list[str]:
    """missing_prices lists as one: product names sorted, then the resource codes in order."""
    entries = {entry for rows in lists for entry in rows}
    codes = [_resource_code(resource) for resource in _OPERATION_RESOURCES]
    return sorted(entries.difference(codes)) + [code for code in codes if code in entries]


def _scan_by_block(
    db: Session,
    farm: Farm,
    prices: PriceBook,
    operations: list[Operation],
    jobs: list[FarmTask],
) -> dict[uuid.UUID | None, tuple[list[str], list[UnitMismatchOut]]]:
    """``scan_operations`` for each block (None: jobs without one), in a fixed number of queries."""
    if not operations and not jobs:
        return {}
    ids = [operation.id for operation in operations]
    uses: dict[uuid.UUID, list[MachineUse]] = defaultdict(list)
    for use in db.scalars(select(MachineUse).where(MachineUse.operation_id.in_(ids))):
        uses[use.operation_id].append(use)
    unrated = unrated_labour(db, ids)
    names = _block_names(db, {operation.block_id for operation in operations})
    switches = farm_switches(farm)
    ops_by_block: dict[uuid.UUID | None, list[Operation]] = defaultdict(list)
    jobs_by_block: dict[uuid.UUID | None, list[FarmTask]] = defaultdict(list)
    for operation in operations:
        ops_by_block[operation.block_id].append(operation)
    for job in jobs:
        jobs_by_block[job.block_id].append(job)
    return {
        key: scan_operations(
            ops_by_block.get(key, []),
            prices,
            unrated,
            uses,
            names,
            switches,
            jobs_by_block.get(key, []),
        )
        for key in {*ops_by_block, *jobs_by_block}
    }


# Pivot log sources (D-133) under the names the farm and block pages use.
_LOG_SOURCE = {"inputs": CostSource.product.value, "diesel": "diesel", "genset": "genset"}


def add_log_costs(by_source: dict[str, Decimal], amounts: PivotAmounts) -> None:
    for source, dzd in amounts.by_source().items():
        key = _LOG_SOURCE[source]
        by_source[key] = by_source.get(key, Decimal(0)) + dzd


def _season_log_costs(
    db: Session, farm: Farm, prices: PriceBook, start: date, end: date
) -> LogCosts:
    return load_log_costs(db, farm, prices, start, end)


def _formatted(by_source: dict[str, Decimal]) -> dict[str, str]:
    return {key: format(value, "f") for key, value in by_source.items()}


def _season_jobs(
    db: Session, farm: Farm, start: date, end: date, block_id: uuid.UUID | None = None
) -> list[FarmTask]:
    """Finished tasks with hours in the season: one block's, or every one the person may see."""
    stmt = select(FarmTask).where(
        FarmTask.farm_id == farm.id, FarmTask.job_date >= start, FarmTask.job_date <= end
    )
    if block_id is not None:
        stmt = stmt.where(FarmTask.block_id == block_id)
    else:
        stmt = stmt.where(visible_blocks_clause(FarmTask.block_id))
    return list(db.scalars(stmt.order_by(FarmTask.job_date.desc(), FarmTask.id)).all())


def _season_operations(
    db: Session,
    *,
    farm_id: uuid.UUID,
    block_id: uuid.UUID | None,
    start: date,
    end: date,
) -> list[Operation]:
    stmt = (
        select(Operation)
        .options(selectinload(Operation.products).selectinload(OperationProduct.product))
        .where(
            Operation.farm_id == farm_id,
            Operation.date >= start,
            Operation.date <= end,
        )
    )
    if block_id is not None:
        stmt = stmt.where(Operation.block_id == block_id)
    else:
        stmt = stmt.where(visible_blocks_clause(Operation.block_id))
    return list(db.scalars(stmt).all())


def block_costs(db: Session, block: Block, season: int | None) -> BlockCostsOut:
    farm = db.get(Farm, block.farm_id)
    if farm is None:
        raise AppError("farm.not_found", 404)
    seasons = FarmSeasons.load(db, farm)
    year = season if season is not None else seasons.current(block)
    first, last = seasons.block_bounds(block, year)
    lines = [
        row for row in _block_cost_lines(db, block.id, first, last) if farm_counts(farm, row.source)
    ]
    by_source: dict[str, Decimal] = {}
    for line in lines:
        by_source[line.source.value] = by_source.get(line.source.value, Decimal(0)) + line.dzd
    prices = load_price_book(db, farm.id)
    own = _season_log_costs(db, farm, prices, first, last).blocks.get(block.id, PivotAmounts())
    add_log_costs(by_source, own)
    total = sum(by_source.values(), Decimal(0))
    per_ha: Decimal | None = None
    if block.net_area_ha is not None and block.net_area_ha > 0:
        per_ha = calc.cost_per_ha(total, block.net_area_ha)
    ops: dict[uuid.UUID, Decimal] = {}
    for line in lines:
        if line.ref_kind == CostRefKind.operation:
            ops[line.ref_id] = ops.get(line.ref_id, Decimal(0)) + line.dzd
    by_operation: list[CostByOperationOut] = []
    if ops:
        operations = db.scalars(select(Operation).where(Operation.id.in_(list(ops.keys())))).all()
        operations.sort(key=lambda row: (row.date, str(row.id)), reverse=True)
        by_operation = [
            CostByOperationOut(date=row.date, type=row.type, dzd=ops[row.id]) for row in operations
        ]
    season_ops = _season_operations(
        db, farm_id=block.farm_id, block_id=block.id, start=first, end=last
    )
    jobs = _season_jobs(db, farm, first, last, block.id)
    scans = _scan_by_block(db, farm, prices, season_ops, jobs)
    missing, mismatches = scans.get(block.id, ([], []))
    missing_prices = merge_missing(missing, own.missing)
    job_dzd: dict[uuid.UUID, Decimal] = {}
    for line in lines:
        if line.ref_kind == CostRefKind.task:
            job_dzd[line.ref_id] = job_dzd.get(line.ref_id, Decimal(0)) + line.dzd
    return BlockCostsOut(
        season=year,
        season_start=first,
        season_end=last,
        total_dzd=total,
        per_ha_dzd=per_ha,
        by_source=_formatted(by_source),
        by_operation=by_operation,
        by_job=[
            CostByJobOut(task_id=job.id, date=job.job_date, title=job.title, dzd=job_dzd[job.id])
            for job in jobs
            if job.job_date is not None and job.id in job_dzd
        ],
        labour_counted=farm.count_labour,
        equipment_counted=farm.count_equipment,
        missing_prices=missing_prices,
        unpriced_count=len(missing_prices),
        unit_mismatches=newest_first(mismatches + own.mismatches),
        genset_counted=own.genset_counted,
        genset_estimated=own.genset_estimated,
    )


def farm_costs(db: Session, farm: Farm, season: int | None) -> FarmCostsOut:
    seasons = FarmSeasons.load(db, farm)
    year = season if season is not None else seasons.current()
    blocks = db.scalars(
        select(Block)
        .where(Block.farm_id == farm.id, visible_blocks_clause(Block.id))
        .order_by(Block.name, Block.id)
    ).all()
    prices = load_price_book(db, farm.id)
    # Each block counts in its own crop's season; records with no block in the default one.
    lines: list[CostLine] = []
    log_blocks: dict[uuid.UUID, PivotAmounts] = {}
    log_unsplit = PivotAmounts()
    scans: dict[uuid.UUID | None, tuple[list[str], list[UnitMismatchOut]]] = {}
    for group in season_groups(seasons, blocks, year):
        lines += [
            row
            for row in db.scalars(
                select(CostLine).where(
                    CostLine.farm_id == farm.id,
                    CostLine.date >= group.start,
                    CostLine.date <= group.end,
                )
            ).all()
            if group.holds(row.block_id)
        ]
        group_logs = _season_log_costs(db, farm, prices, group.start, group.end)
        for block_id, amounts in group_logs.blocks.items():
            if group.holds(block_id):
                log_blocks[block_id] = amounts
        if group.farm_wide:
            log_unsplit = group_logs.unsplit
        group_ops = [
            op
            for op in _season_operations(
                db, farm_id=farm.id, block_id=None, start=group.start, end=group.end
            )
            if group.holds(op.block_id)
        ]
        group_jobs = [
            job
            for job in _season_jobs(db, farm, group.start, group.end)
            if group.holds(job.block_id)
        ]
        for key, value in _scan_by_block(db, farm, prices, group_ops, group_jobs).items():
            if group.holds(key):
                scans[key] = value
    # Key None: jobs done without a block, and genset costs that cannot be split.
    sources: dict[uuid.UUID | None, dict[str, Decimal]] = defaultdict(dict)
    for line in lines:
        if not farm_counts(farm, line.source):
            continue
        by_src = sources[line.block_id]
        by_src[line.source.value] = by_src.get(line.source.value, Decimal(0)) + line.dzd
    from_logs = {**log_blocks, None: log_unsplit}
    for key, amounts in from_logs.items():
        add_log_costs(sources[key], amounts)

    def missing_of(key: uuid.UUID | None) -> list[str]:
        logged = from_logs[key].missing if key in from_logs else set()
        return merge_missing(scans.get(key, ([], []))[0], logged)

    def estimated(key: uuid.UUID | None) -> bool:
        return key in from_logs and from_logs[key].genset_estimated

    missing_prices: list[str] = []
    mismatches: list[UnitMismatchOut] = []
    block_rows: list[FarmCostBlockOut] = []
    farm_total = Decimal(0)
    farm_area = Decimal(0)
    for block in blocks:
        by_source = sources[block.id]
        total = sum(by_source.values(), Decimal(0))
        farm_total += total
        missing = missing_of(block.id)
        missing_prices = merge_missing(missing_prices, missing)
        mismatches += scans.get(block.id, ([], []))[1]
        if block.id in from_logs:
            mismatches += from_logs[block.id].mismatches
        per_ha: Decimal | None = None
        if block.net_area_ha is not None and block.net_area_ha > 0:
            per_ha = calc.cost_per_ha(total, block.net_area_ha)
            farm_area += block.net_area_ha
        block_rows.append(
            FarmCostBlockOut(
                block_id=block.id,
                name=block.name,
                total_dzd=total,
                per_ha_dzd=per_ha,
                by_source=_formatted(by_source),
                unpriced_count=len(missing),
                genset_estimated=estimated(block.id),
            )
        )
    access = current_access()
    without_block: FarmLevelCostsOut | None = None
    missing = missing_of(None)
    if (sources[None] or missing) and (access is None or access.all_blocks):
        loose = sum(sources[None].values(), Decimal(0))
        farm_total += loose
        missing_prices = merge_missing(missing_prices, missing)
        without_block = FarmLevelCostsOut(
            total_dzd=loose,
            by_source=_formatted(sources[None]),
            unpriced_count=len(missing),
            genset_estimated=estimated(None),
        )
    farm_per_ha = calc.cost_per_ha(farm_total, farm_area) if farm_area > 0 else None
    return FarmCostsOut(
        season=year,
        blocks=block_rows,
        without_block=without_block,
        labour_counted=farm.count_labour,
        equipment_counted=farm.count_equipment,
        total_dzd=farm_total,
        per_ha_dzd=farm_per_ha,
        missing_prices=missing_prices,
        unpriced_count=len(missing_prices),
        unit_mismatches=newest_first(mismatches),
        genset_estimated=any(row.genset_estimated for row in block_rows)
        or (without_block is not None and without_block.genset_estimated),
    )


# --- event wiring ----------------------------------------------------------

_registered = False


def register_handlers() -> None:
    global _registered
    if _registered:
        return
    subscribe("operation.logged", _on_operation_logged)
    subscribe("irrigation.logged", _on_irrigation_logged)
    subscribe("task.saved", on_task_saved)
    _registered = True


register_handlers()
