"""Farm-wide audit records built from stored operations and irrigation events (D-107).

Nothing is entered here: a spray or fertiliser record is the operation the grower logged, with
the checks that say whether it is audit-ready.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.access import visible_blocks_clause
from app.core.errors import AppError
from app.core.seasons import DEFAULT_START, bounds, label_of
from app.modules.equipment.models import Machine, MachineUse
from app.modules.farms.models import Farm
from app.modules.labour.models import LabourLog, Worker
from app.modules.operations import calc as ops_calc
from app.modules.operations.models import Operation, OperationProduct, OperationType, Product
from app.modules.operations.service import operation_end
from app.modules.people.calc import valid_on
from app.modules.people.service import trained_on
from app.modules.pivots import calc as pivot_calc
from app.modules.pivots.models import PivotLog, PivotLogKind
from app.modules.records import calc
from app.modules.records.schemas import (
    FertiliserRecordOut,
    FertiliserRecordsOut,
    FertiliserSummaryOut,
    IrrigationRecordOut,
    IrrigationRecordsOut,
    IrrigationSummaryOut,
    RecordBlockOut,
    RecordProductOut,
    SprayRecordOut,
    SprayRecordsOut,
    SpraySummaryOut,
)
from app.modules.registry.models import Block
from app.modules.soilwater.models import IrrigationEvent

SPRAY_TYPES = (
    OperationType.crop_protection_spray,
    OperationType.herbicide,
    OperationType.growth_regulator,
)
FERTILISER_TYPES = (
    OperationType.fertigation,
    OperationType.nitrogen_application,
    OperationType.foliar_application,
)
_MAX_DAYS = 731


def _zone(farm: Farm) -> ZoneInfo:
    return ZoneInfo(farm.timezone)


def _range(farm: Farm, date_from: date | None, date_to: date | None) -> tuple[date, date]:
    today = datetime.now(UTC).astimezone(_zone(farm)).date()
    # Default: this farm season (D-142).
    first, last = bounds(label_of(today, DEFAULT_START), DEFAULT_START)
    start = date_from or first
    end = date_to or last
    if end < start:
        raise AppError("validation_error", 422, {"to": "records.range_invalid"})
    if (end - start).days > _MAX_DAYS:
        raise AppError("validation_error", 422, {"to": "records.range_too_long"})
    return start, end


def farm_blocks(
    db: Session, farm: Farm, block_ids: list[uuid.UUID] | None
) -> dict[uuid.UUID, Block]:
    """The chosen blocks, or every block the person may see; 404 for any other."""
    rows = db.scalars(
        select(Block).where(Block.farm_id == farm.id, visible_blocks_clause(Block.id))
    ).all()
    blocks = {row.id: row for row in rows}
    if block_ids:
        unknown = [bid for bid in block_ids if bid not in blocks]
        if unknown:
            raise AppError("block.not_found", 404)
        blocks = {bid: blocks[bid] for bid in block_ids}
    return blocks


def _operations(
    db: Session,
    farm: Farm,
    blocks: dict[uuid.UUID, Block],
    types: tuple[OperationType, ...],
    start: date,
    end: date,
) -> list[Operation]:
    if not blocks:
        return []
    return list(
        db.scalars(
            select(Operation)
            .options(
                selectinload(Operation.products).selectinload(OperationProduct.product),
                selectinload(Operation.safety),
            )
            .where(
                Operation.farm_id == farm.id,
                Operation.block_id.in_(list(blocks)),
                Operation.type.in_(types),
                Operation.date >= start,
                Operation.date <= end,
            )
            .order_by(Operation.date.desc(), Operation.id)
        ).all()
    )


def _people_and_machines(
    db: Session, op_ids: list[uuid.UUID]
) -> tuple[dict[uuid.UUID, list[str]], dict[uuid.UUID, list[str]], dict[uuid.UUID, set[uuid.UUID]]]:
    people: dict[uuid.UUID, list[str]] = defaultdict(list)
    machines: dict[uuid.UUID, list[str]] = defaultdict(list)
    worker_sets: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    if not op_ids:
        return people, machines, worker_sets
    logs = db.scalars(select(LabourLog).where(LabourLog.operation_id.in_(op_ids))).all()
    worker_ids = {wid for log in logs for wid in (log.worker_ids or [])}
    names = (
        dict(db.execute(select(Worker.id, Worker.name).where(Worker.id.in_(worker_ids))).all())
        if worker_ids
        else {}
    )
    for log in logs:
        for wid in log.worker_ids or []:
            worker_sets[log.operation_id].add(wid)
            if wid in names and names[wid] not in people[log.operation_id]:
                people[log.operation_id].append(names[wid])
    for op_id, name in db.execute(
        select(MachineUse.operation_id, Machine.name)
        .join(Machine, Machine.id == MachineUse.machine_id)
        .where(MachineUse.operation_id.in_(op_ids))
        .order_by(Machine.name)
    ).all():
        if name not in machines[op_id]:
            machines[op_id].append(name)
    return people, machines, worker_sets


def _enum(value: object) -> str:
    return value.value if hasattr(value, "value") else str(value)


def _products(op: Operation) -> list[RecordProductOut]:
    return [
        RecordProductOut(
            name=line.product.name,
            rate=line.rate,
            rate_unit=_enum(line.rate_unit),
            rate_basis=_enum(line.rate_basis),
            total_qty=line.total_qty,
            total_unit=_enum(line.total_unit),
        )
        for line in op.products
    ]


def _block_out(blocks: dict[uuid.UUID, Block], block_id: uuid.UUID) -> list[RecordBlockOut]:
    block = blocks.get(block_id)
    return [] if block is None else [RecordBlockOut(id=block.id, name=block.name)]


def spray_records(
    db: Session,
    farm: Farm,
    date_from: date | None,
    date_to: date | None,
    block_ids: list[uuid.UUID] | None,
) -> SprayRecordsOut:
    start, end = _range(farm, date_from, date_to)
    blocks = farm_blocks(db, farm, block_ids)
    ops = _operations(db, farm, blocks, SPRAY_TYPES, start, end)
    people, machines, worker_sets = _people_and_machines(db, [op.id for op in ops])
    training = trained_on(db, {wid for ids in worker_sets.values() for wid in ids})
    now = datetime.now(UTC)
    today = now.astimezone(_zone(farm)).date()
    rows: list[SprayRecordOut] = []
    in_phi: set[uuid.UUID] = set()
    closed: set[uuid.UUID] = set()
    for op in ops:
        end_at = operation_end(op)
        phi = op.safety.preharvest_interval_days if op.safety else None
        reentry_h = op.safety.reentry_h if op.safety else None
        harvest_from = ops_calc.phi_clear_on(op.date, phi)
        until = ops_calc.reentry_until(end_at, reentry_h)
        if ops_calc.phi_active(harvest_from, today):
            in_phi.add(op.block_id)
        if ops_calc.reentry_active(until, now):
            closed.add(op.block_id)
        missing = []
        if op.start_at is None:
            missing.append("record.missing.start_time")
        if op.duration_min is None:
            missing.append("record.missing.end_time")
        if not op.products:
            missing.append("record.missing.products")
        if not people.get(op.id):
            missing.append("record.missing.applicator")
        if not machines.get(op.id):
            missing.append("record.missing.equipment")
        if op.products and phi is None:
            missing.append("record.missing.phi")
        warnings = [
            "record.warning.applicator_not_trained"
            for wid in sorted(worker_sets.get(op.id, set()))
            if not any(valid_on(got, until_, op.date) for got, until_ in training.get(wid, []))
        ][:1]
        rows.append(
            SprayRecordOut(
                operation_id=op.id,
                date=op.date,
                start_at=op.start_at,
                end_at=end_at,
                blocks=_block_out(blocks, op.block_id),
                type=_enum(op.type),
                target=op.target,
                products=_products(op),
                applicators=people.get(op.id, []),
                equipment=machines.get(op.id, []),
                area_ha=op.area_ha,
                harvest_from=harvest_from,
                reentry_until=until,
                missing=missing,
                warnings=warnings,
                status="incomplete" if missing else "audit_ready",
            )
        )
    return SprayRecordsOut(
        summary=SpraySummaryOut(
            records=len(rows),
            missing_fields=sum(1 for row in rows if row.missing),
            blocks_in_phi=len(in_phi),
            blocks_reentry_closed=len(closed),
        ),
        records=rows,
    )


def fertiliser_records(
    db: Session,
    farm: Farm,
    date_from: date | None,
    date_to: date | None,
    block_ids: list[uuid.UUID] | None,
) -> FertiliserRecordsOut:
    start, end = _range(farm, date_from, date_to)
    blocks = farm_blocks(db, farm, block_ids)
    ops = _operations(db, farm, blocks, FERTILISER_TYPES, start, end)
    totals: dict[str, Decimal | None] = {"n": None, "p": None, "k": None}
    contributing: set[uuid.UUID] = set()
    rows: list[FertiliserRecordOut] = []
    for op in ops:
        per_op: dict[str, Decimal | None] = {"n": None, "p": None, "k": None}
        for line in op.products:
            unit = _enum(line.total_unit)
            for key, pct in (
                ("n", line.product.nutrient_n_pct),
                ("p", line.product.nutrient_p2o5_pct),
                ("k", line.product.nutrient_k2o_pct),
            ):
                kg = calc.nutrient_kg(line.total_qty, unit, pct, line.product.density_kg_l)
                if kg is not None:
                    per_op[key] = (per_op[key] or Decimal(0)) + kg
        for key, value in per_op.items():
            if value is not None:
                totals[key] = (totals[key] or Decimal(0)) + value
                contributing.add(op.block_id)
        missing = []
        if not op.products:
            missing.append("record.missing.products")
        elif all(value is None for value in per_op.values()):
            missing.append("record.missing.nutrient_content")
        rows.append(
            FertiliserRecordOut(
                operation_id=op.id,
                date=op.date,
                blocks=_block_out(blocks, op.block_id),
                type=_enum(op.type),
                products=_products(op),
                area_ha=op.area_ha,
                n_kg_ha=calc.area_weighted_kg_ha(per_op["n"], op.area_ha),
                p2o5_kg_ha=calc.area_weighted_kg_ha(per_op["p"], op.area_ha),
                k2o_kg_ha=calc.area_weighted_kg_ha(per_op["k"], op.area_ha),
                missing=missing,
                status="incomplete" if missing else "audit_ready",
            )
        )
    for log in _pivot_fertigations(db, farm, blocks, start, end):
        row, per_log = _pivot_record(db, blocks, log)
        for key, value in per_log.items():
            if value is not None:
                totals[key] = (totals[key] or Decimal(0)) + value
                contributing.add(log.block_id)
        rows.append(row)
    rows.sort(key=lambda row: row.date, reverse=True)
    # Season tile: Σ nutrient kg ÷ Σ net area, net area only (D-128). A block that brought
    # nutrients without a net area makes the tile not_enough_data rather than a wrong ratio.
    areas = [b.net_area_ha for b in blocks.values() if b.net_area_ha is not None]
    area = sum(areas, Decimal(0)) if areas else None
    unmeasured = any(blocks[block_id].net_area_ha is None for block_id in contributing)
    if unmeasured or area is None or area <= 0:
        summary = FertiliserSummaryOut(
            n_kg_ha=None,
            p2o5_kg_ha=None,
            k2o_kg_ha=None,
            area_ha=area,
            missing_fields=sum(1 for row in rows if row.missing),
            label="not_enough_data",
        )
    else:
        summary = FertiliserSummaryOut(
            n_kg_ha=calc.area_weighted_kg_ha(totals["n"], area),
            p2o5_kg_ha=calc.area_weighted_kg_ha(totals["p"], area),
            k2o_kg_ha=calc.area_weighted_kg_ha(totals["k"], area),
            area_ha=area,
            missing_fields=sum(1 for row in rows if row.missing),
        )
    return FertiliserRecordsOut(
        summary=summary,
        records=rows,
    )


def _pivot_fertigations(
    db: Session, farm: Farm, blocks: dict[uuid.UUID, Block], start: date, end: date
) -> list[PivotLog]:
    if not blocks:
        return []
    return list(
        db.scalars(
            select(PivotLog)
            .options(selectinload(PivotLog.products))
            .where(
                PivotLog.farm_id == farm.id,
                PivotLog.block_id.in_(list(blocks)),
                PivotLog.kind == PivotLogKind.fertigation,
                PivotLog.date >= start,
                PivotLog.date <= end,
            )
            .order_by(PivotLog.date.desc(), PivotLog.id)
        ).all()
    )


def _pivot_record(
    db: Session, blocks: dict[uuid.UUID, Block], log: PivotLog
) -> tuple[FertiliserRecordOut, dict[str, Decimal | None]]:
    """A pivot fertigation log as a fertiliser record: products put in the tank, whole block."""
    # Net area only (D-128), as stored on the log at save time (P2d-fix): without it the per-ha
    # values are null and the record is incomplete.
    area = log.net_area_ha if log.net_area_ha is not None and log.net_area_ha > 0 else None
    per_log: dict[str, Decimal | None] = {"n": None, "p": None, "k": None}
    products: list[RecordProductOut] = []
    for line in log.products:
        product = db.get(Product, line.product_id)
        if product is None:
            continue
        products.append(
            RecordProductOut(
                name=product.name,
                rate=line.quantity,
                rate_unit=line.unit,
                rate_basis="per_block",
                total_qty=line.quantity,
                total_unit=line.unit,
            )
        )
        for key, pct in (
            ("n", line.nutrient_n_pct),
            ("p", line.nutrient_p2o5_pct),
            ("k", line.nutrient_k2o_pct),
        ):
            mass = pivot_calc.product_kg(line.quantity, line.unit, line.density_kg_l)
            if mass is not None and pct is not None:
                per_log[key] = (per_log[key] or Decimal(0)) + mass * Decimal(pct) / Decimal(100)
    missing = []
    if not products:
        missing.append("record.missing.products")
    elif all(value is None for value in per_log.values()):
        missing.append("record.missing.nutrient_content")
    if area is None:
        missing.append("record.missing.net_area")
    row = FertiliserRecordOut(
        operation_id=None,
        pivot_log_id=log.id,
        date=log.date,
        blocks=_block_out(blocks, log.block_id),
        type="pivot_fertigation",
        products=products,
        area_ha=area,
        n_kg_ha=calc.area_weighted_kg_ha(per_log["n"], area),
        p2o5_kg_ha=calc.area_weighted_kg_ha(per_log["p"], area),
        k2o_kg_ha=calc.area_weighted_kg_ha(per_log["k"], area),
        missing=missing,
        status="incomplete" if missing else "audit_ready",
    )
    return row, per_log


def irrigation_records(
    db: Session,
    farm: Farm,
    date_from: date | None,
    date_to: date | None,
    block_ids: list[uuid.UUID] | None,
) -> IrrigationRecordsOut:
    start, end = _range(farm, date_from, date_to)
    blocks = farm_blocks(db, farm, block_ids)
    zone = _zone(farm)
    rows: list[IrrigationRecordOut] = []
    if blocks:
        lower = datetime.combine(start, datetime.min.time(), zone)
        upper = datetime.combine(end + timedelta(days=1), datetime.min.time(), zone)
        events = db.scalars(
            select(IrrigationEvent)
            .where(
                IrrigationEvent.farm_id == farm.id,
                IrrigationEvent.block_id.in_(list(blocks)),
                IrrigationEvent.start_at >= lower,
                IrrigationEvent.start_at < upper,
            )
            .order_by(IrrigationEvent.start_at.desc(), IrrigationEvent.id)
        ).all()
        rows = [
            IrrigationRecordOut(
                event_id=event.id,
                start_at=event.start_at,
                date=event.start_at.astimezone(zone).date(),
                blocks=_block_out(blocks, event.block_id),
                valves=len(event.valve_ids),
                duration_min=event.duration_min,
                depth_mm=event.depth_mm,
                volume_m3=event.volume_m3,
                source=_enum(event.source),
            )
            for event in events
        ]
    return IrrigationRecordsOut(
        summary=IrrigationSummaryOut(
            events=len(rows), volume_m3=sum((row.volume_m3 for row in rows), Decimal(0))
        ),
        records=rows,
    )
