"""Pivot costs (D-132): what a pivot cost in a period, from records already logged.

Nothing is entered here. Sources of the totals:
  inputs     products of operations (seed, fertiliser...) and of fertigation logs
  sprays     products of spray operations
  diesel     genset refuel litres x diesel price of the day
  genset     hours the genset ran x its running cost stored on the logs (if equipment counts)
  labour     hours of people on operations and finished tasks (if labour counts)
  equipment  tractors, implements and other machines on them (if equipment counts)
  fuel       fuel of those machines
  water      irrigation events with a water price
A price missing on its day is listed in missing_prices and never counted as 0.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.access import visible_blocks_clause
from app.core.errors import AppError
from app.core.seasons import DEFAULT_START, FarmSeasons, SeasonStart, bounds, label_of
from app.modules.equipment.models import MachineUse
from app.modules.farms.models import Farm
from app.modules.inputs import calc as inputs_calc
from app.modules.inputs.models import CostLine, CostRefKind, CostSource, PriceResource
from app.modules.inputs.operation_rates import unrated_labour
from app.modules.inputs.rates import farm_switches
from app.modules.inputs.schemas import UnitMismatchOut
from app.modules.inputs.service import (
    PriceBook,
    load_price_book,
    merge_missing,
    newest_first,
    scan_operations,
)
from app.modules.operations.models import Operation, OperationProduct
from app.modules.pivots import calc
from app.modules.pivots.log_costs import LogCosts, load_log_costs, sum_known
from app.modules.pivots.models import Pivot
from app.modules.pivots.schemas import (
    PivotCompareOut,
    PivotCompareRow,
    PivotCostFigures,
    PivotCostsOut,
)
from app.modules.pivots.service import _require_pivot
from app.modules.records.service import SPRAY_TYPES
from app.modules.registry.models import Block
from app.modules.tasks.models import FarmTask

_TWO = Decimal("0.01")
_LINE_SOURCE = {
    CostSource.product: "inputs",
    CostSource.labour: "labour",
    CostSource.machine: "equipment",
    CostSource.fuel: "fuel",
    CostSource.energy: "energy",
    CostSource.water: "water",
}
_LABOUR_CODE = f"resource.{PriceResource.labour_h.value}"


def _two(value: Decimal | None) -> Decimal | None:
    return None if value is None else value.quantize(_TWO, rounding=ROUND_HALF_UP)


def period(
    farm: Farm,
    season: int | None,
    date_from: date | None,
    date_to: date | None,
    start: SeasonStart = DEFAULT_START,
) -> tuple[date, date]:
    """The days asked for: from and to together, or a season of the block's crop (D-142),
    by default the one today falls in."""
    if date_from is None and date_to is None:
        today = datetime.now(UTC).astimezone(ZoneInfo(farm.timezone)).date()
        return bounds(season or label_of(today, start), start)
    errors: dict[str, str] = {}
    if season is not None:
        errors["season"] = "pivot_costs.season_or_dates"
    if date_from is None:
        errors["from"] = "pivot_costs.date_required"
    if date_to is None:
        errors["to"] = "pivot_costs.date_required"
    if date_from is not None and date_to is not None:
        if date_from > date_to:
            errors["to"] = "pivot_costs.to_before_from"
        if not errors:
            return date_from, date_to
    raise AppError("validation_error", 422, errors)


@dataclass
class _Data:
    """Everything the costs of a farm's pivots need for a period, each table read once."""

    farm: Farm
    prices: PriceBook
    logs: LogCosts
    lines: dict[uuid.UUID | None, list[CostLine]] = field(default_factory=lambda: defaultdict(list))
    operations: dict[uuid.UUID, list[Operation]] = field(default_factory=lambda: defaultdict(list))
    jobs: dict[uuid.UUID | None, list[FarmTask]] = field(default_factory=lambda: defaultdict(list))
    uses: dict[uuid.UUID, list[MachineUse]] = field(default_factory=lambda: defaultdict(list))
    unrated: set[uuid.UUID] = field(default_factory=set)


def _load(db: Session, farm: Farm, blocks: list[uuid.UUID], start: date, end: date) -> _Data:
    prices = load_price_book(db, farm.id)
    data = _Data(farm=farm, prices=prices, logs=load_log_costs(db, farm, prices, start, end))

    def in_period(model: Any, column: Any) -> tuple[Any, ...]:
        return model.farm_id == farm.id, column >= start, column <= end

    for line in db.scalars(
        select(CostLine).where(*in_period(CostLine, CostLine.date), CostLine.block_id.in_(blocks))
    ):
        data.lines[line.block_id].append(line)
    operations = db.scalars(
        select(Operation)
        .options(selectinload(Operation.products).selectinload(OperationProduct.product))
        .where(*in_period(Operation, Operation.date), Operation.block_id.in_(blocks))
    ).all()
    for operation in operations:
        data.operations[operation.block_id].append(operation)
    for job in db.scalars(
        select(FarmTask).where(
            *in_period(FarmTask, FarmTask.job_date), FarmTask.block_id.in_(blocks)
        )
    ):
        data.jobs[job.block_id].append(job)
    ids = [operation.id for operation in operations]
    for use in db.scalars(select(MachineUse).where(MachineUse.operation_id.in_(ids))):
        data.uses[use.operation_id].append(use)
    data.unrated = unrated_labour(db, ids)
    return data


def _record_totals(data: _Data, block: Block, operations: list[Operation]) -> dict[str, Decimal]:
    """Totals by source of the block's operations, finished tasks and irrigation events."""
    switches = farm_switches(data.farm)
    totals: dict[str, Decimal] = defaultdict(Decimal)
    sprays = {row.id for row in operations if row.type in SPRAY_TYPES}
    for line in data.lines.get(block.id, []):
        if not switches.counts(line.source):
            continue
        source = _LINE_SOURCE[line.source]
        if (
            line.source == CostSource.product
            and line.ref_kind == CostRefKind.operation
            and line.ref_id in sprays
        ):
            source = "sprays"
        totals[source] += line.dzd
    return totals


def _figures(
    data: _Data, pivot: Pivot, block: Block
) -> tuple[PivotCostFigures, list[UnitMismatchOut]]:
    operations = data.operations.get(block.id, [])
    totals = _record_totals(data, block, operations)
    missing, mismatches = scan_operations(
        operations,
        data.prices,
        data.unrated,
        data.uses,
        {block.id: block.name},
        farm_switches(data.farm),
        data.jobs.get(block.id, []),
    )
    own = data.logs.pivots[pivot.id]
    for source, dzd in own.by_source().items():
        totals[source] += dzd
    running_missing = own.genset_missing | ({_LABOUR_CODE} & set(missing))
    missing = merge_missing(missing, own.missing)

    logs = data.logs.logs.get(pivot.id, [])
    total = sum(totals.values(), Decimal(0))
    area = block.net_area_ha if block.net_area_ha is not None and block.net_area_ha > 0 else None
    hours = sum_known([log.hours for log in logs])
    mm = sum_known([log.mm_applied for log in logs])
    # A run without hours has no genset cost, and an unsplit genset no amount: no per-mm figure.
    known = own.genset_counted and all(log.hours is not None for log in logs)
    per_mm = None
    if mm is not None and mm > 0 and known:
        per_mm = calc.cost_per_mm(calc.running_cost(totals), mm)
    l_h = None
    if own.genset_counted and own.diesel_l is not None and hours is not None and hours > 0:
        l_h = calc.diesel_l_h(own.diesel_l, hours)
    figures = PivotCostFigures(
        totals_dzd={source: totals[source] for source in sorted(totals)},
        total_dzd=total,
        per_ha_dzd=None if area is None else _two(inputs_calc.cost_per_ha(total, area)),
        per_mm_dzd=_two(per_mm),
        net_area_ha=area,
        mm_applied=mm,
        run_hours=hours,
        diesel_l=_two(own.diesel_l) if own.genset_counted else None,
        diesel_l_h=_two(l_h),
        genset_shared=own.shared,
        genset_counted=own.genset_counted,
        genset_estimated=own.genset_estimated,
        missing_prices=missing,
        unpriced_count=len(missing),
        per_mm_unpriced_count=len(running_missing),
    )
    return figures, newest_first(mismatches + own.mismatches)


def pivot_costs(
    db: Session,
    block: Block,
    season: int | None,
    date_from: date | None,
    date_to: date | None,
) -> PivotCostsOut:
    pivot = _require_pivot(db, block)
    farm = db.get(Farm, block.farm_id)
    if farm is None:
        raise AppError("farm.not_found", 404)
    seasons = FarmSeasons.load(db, farm)
    start, end = period(farm, season, date_from, date_to, seasons.for_block(block))
    figures, mismatches = _figures(_load(db, farm, [block.id], start, end), pivot, block)
    return PivotCostsOut(
        **figures.model_dump(),
        block_id=block.id,
        pivot_name=pivot.name,
        period_from=start,
        period_to=end,
        labour_counted=farm.count_labour,
        equipment_counted=farm.count_equipment,
        unit_mismatches=mismatches,
    )


def compare_pivots(
    db: Session,
    farm: Farm,
    season: int | None,
    date_from: date | None,
    date_to: date | None,
) -> PivotCompareOut:
    """One row per pivot the person may see (chosen blocks respected)."""
    start, end = period(farm, season, date_from, date_to)
    rows = db.execute(
        select(Pivot, Block)
        .join(Block, Block.id == Pivot.block_id)
        .where(Pivot.farm_id == farm.id, visible_blocks_clause(Block.id))
        .order_by(Block.name, Block.id)
    ).all()
    figures: dict[uuid.UUID, Any] = {}
    if date_from is None and date_to is None:
        # By season: each pivot block in its crop's season (D-142).
        seasons = FarmSeasons.load(db, farm)
        label = season or seasons.current()
        groups: dict[SeasonStart, list[tuple[Pivot, Block]]] = {}
        for pivot, block in rows:
            groups.setdefault(seasons.for_block(block), []).append((pivot, block))
        ranges = [bounds(label, DEFAULT_START)]
        for group_start, members in groups.items():
            first, last = bounds(label, group_start)
            ranges.append((first, last))
            data = _load(db, farm, [block.id for _pivot, block in members], first, last)
            for pivot, block in members:
                figures[block.id] = _figures(data, pivot, block)[0]
        start, end = min(r[0] for r in ranges), max(r[1] for r in ranges)
    else:
        data = _load(db, farm, [block.id for _pivot, block in rows], start, end)
        for pivot, block in rows:
            figures[block.id] = _figures(data, pivot, block)[0]
    return PivotCompareOut(
        period_from=start,
        period_to=end,
        labour_counted=farm.count_labour,
        equipment_counted=farm.count_equipment,
        pivots=[
            PivotCompareRow(
                **figures[block.id].model_dump(),
                block_id=block.id,
                block_name=block.name,
                pivot_name=pivot.name,
            )
            for pivot, block in rows
        ],
    )
