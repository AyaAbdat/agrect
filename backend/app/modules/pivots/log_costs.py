"""What pivot logs and gensets cost in a period (D-132, D-133).

One calculation for the pivot, compare, block and farm cost pages, so they agree:
  inputs  fertigation products x price of the day
  diesel  genset refuel litres x diesel price of the day
  genset  hours the genset ran x the running cost stored on the logs (if equipment counts)
A genset's diesel and running cost are split between the pivots it powered by run hours, to the
centime. When the hours cannot tell, the amount belongs to no pivot (``unsplit``).
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.equipment.models import MachineUpkeep, UpkeepKind
from app.modules.farms.models import Farm
from app.modules.inputs import calc as inputs_calc
from app.modules.inputs.models import PriceResource
from app.modules.inputs.schemas import UnitMismatchOut
from app.modules.operations.models import Product
from app.modules.pivots import calc
from app.modules.pivots.models import Pivot, PivotLog
from app.modules.registry.models import Block

if TYPE_CHECKING:
    from app.modules.inputs.service import PriceBook

MACHINE_CODE = f"resource.{PriceResource.machine_h.value}"
FUEL_CODE = f"resource.{PriceResource.fuel_l.value}"


@dataclass
class PivotAmounts:
    """One pivot's part, or what no pivot got."""

    inputs: Decimal = Decimal(0)
    diesel: Decimal = Decimal(0)
    genset: Decimal = Decimal(0)
    # Litres of its gensets: None when there was no refuel, or it cannot be split.
    diesel_l: Decimal | None = None
    shared: bool = False
    # False: a genset it uses has a cost that cannot be split between the pivots.
    genset_counted: bool = True
    # The running cost is an estimate: pivots shared the genset and a run has no start time.
    genset_estimated: bool = False
    # Without a price on their day: product names, and resource codes of the genset.
    products_missing: set[str] = field(default_factory=set)
    genset_missing: set[str] = field(default_factory=set)
    mismatches: list[UnitMismatchOut] = field(default_factory=list)

    @property
    def missing(self) -> set[str]:
        return self.products_missing | self.genset_missing

    def by_source(self) -> dict[str, Decimal]:
        """The amounts by source, without the empty ones."""
        rows = {"inputs": self.inputs, "diesel": self.diesel, "genset": self.genset}
        return {source: dzd for source, dzd in rows.items() if dzd > 0}


@dataclass
class LogCosts:
    logs: dict[uuid.UUID, list[PivotLog]] = field(default_factory=lambda: defaultdict(list))
    pivots: dict[uuid.UUID, PivotAmounts] = field(default_factory=dict)
    # The same amounts by the pivot's block.
    blocks: dict[uuid.UUID, PivotAmounts] = field(default_factory=dict)
    unsplit: PivotAmounts = field(default_factory=PivotAmounts)


@dataclass
class _GensetCost:
    litres: Decimal = Decimal(0)
    diesel: Decimal = Decimal(0)
    running: Decimal = Decimal(0)
    estimated: bool = False
    missing: set[str] = field(default_factory=set)

    @property
    def used(self) -> bool:
        return self.litres > 0 or self.running > 0 or bool(self.missing)


def sum_known(values: list[Decimal | None]) -> Decimal | None:
    """The sum, or None when nothing was logged or any value is unknown."""
    known = [value for value in values if value is not None]
    return sum(known, Decimal(0)) if values and len(known) == len(values) else None


def load_log_costs(db: Session, farm: Farm, prices: PriceBook, start: date, end: date) -> LogCosts:
    """Every pivot of the farm: a genset shared with a pivot the person cannot see is still
    split fairly. The number of queries does not depend on the number of pivots or logs."""
    out = LogCosts()
    pivots = db.execute(
        select(Pivot, Block.name)
        .join(Block, Block.id == Pivot.block_id)
        .where(Pivot.farm_id == farm.id)
        .order_by(Pivot.id)
    ).all()
    if not pivots:
        return out
    for pivot, _name in pivots:
        out.pivots[pivot.id] = out.blocks[pivot.block_id] = PivotAmounts()
    for log in db.scalars(
        select(PivotLog)
        .options(selectinload(PivotLog.products))
        .where(PivotLog.farm_id == farm.id, PivotLog.date >= start, PivotLog.date <= end)
        .order_by(PivotLog.date, PivotLog.created_at, PivotLog.id)
    ):
        out.logs[log.pivot_id].append(log)
    _add_products(db, out, prices, {pivot.block_id: name for pivot, name in pivots})

    users = _genset_users(out, [pivot for pivot, _name in pivots])
    costs = _genset_costs(db, farm, prices, out, set(users), start, end)
    for genset_id, hours in users.items():
        _split_genset(out, costs[genset_id], hours)
    return out


def _add_products(
    db: Session, out: LogCosts, prices: PriceBook, block_names: dict[uuid.UUID, str]
) -> None:
    ids = {item.product_id for logs in out.logs.values() for log in logs for item in log.products}
    if not ids:
        return
    products = {row.id: row for row in db.scalars(select(Product).where(Product.id.in_(ids)))}
    for pivot_id, logs in out.logs.items():
        amounts = out.pivots[pivot_id]
        for log in logs:
            for item in log.products:
                product = products[item.product_id]
                if not inputs_calc.units_compatible(item.unit, product.unit.value):
                    # The product's unit was changed after the log was saved.
                    amounts.mismatches.append(
                        UnitMismatchOut(
                            pivot_log_id=log.id,
                            block_id=log.block_id,
                            block_name=block_names.get(log.block_id, ""),
                            date=log.date,
                            product=product.name,
                            operation_unit=item.unit,
                            product_unit=product.unit.value,
                        )
                    )
                    continue
                price = prices.price_for(PriceResource.product, product.id, log.date)
                if price is None:
                    amounts.products_missing.add(product.name)
                    continue
                qty = inputs_calc.convert_qty(item.quantity, item.unit, product.unit.value)
                amounts.inputs += inputs_calc.line_cost(qty, price.dzd_per_unit)


def _genset_users(
    out: LogCosts, pivots: list[Pivot]
) -> dict[uuid.UUID, dict[uuid.UUID, Decimal | None]]:
    """Run hours by genset and pivot; None when a run has no known hours."""
    runs: dict[tuple[uuid.UUID, uuid.UUID], list[Decimal | None]] = defaultdict(list)
    for pivot in pivots:
        for log in out.logs.get(pivot.id, []):
            if log.genset_machine_id is not None:
                runs[log.genset_machine_id, pivot.id].append(log.hours)
    users: dict[uuid.UUID, dict[uuid.UUID, Decimal | None]] = defaultdict(dict)
    for (genset_id, pivot_id), hours in runs.items():
        users[genset_id][pivot_id] = sum_known(hours)
    # A pivot linked to a genset that no run used in the period has 0 hours on it.
    for pivot in pivots:
        if pivot.genset_machine_id is not None:
            users[pivot.genset_machine_id].setdefault(pivot.id, Decimal(0))
    return users


def _genset_costs(
    db: Session,
    farm: Farm,
    prices: PriceBook,
    out: LogCosts,
    genset_ids: set[uuid.UUID],
    start: date,
    end: date,
) -> dict[uuid.UUID, _GensetCost]:
    costs: dict[uuid.UUID, _GensetCost] = defaultdict(_GensetCost)
    if not genset_ids:
        return costs
    for refuel in db.scalars(
        select(MachineUpkeep).where(
            MachineUpkeep.farm_id == farm.id,
            MachineUpkeep.machine_id.in_(genset_ids),
            MachineUpkeep.kind == UpkeepKind.refuel.value,
            MachineUpkeep.date >= start,
            MachineUpkeep.date <= end,
        )
    ):
        if refuel.fuel_l is None:
            continue
        cost = costs[refuel.machine_id]
        cost.litres += refuel.fuel_l
        price = prices.price_for(PriceResource.fuel_l, None, refuel.date)
        if price is None:
            cost.missing.add(FUEL_CODE)
        else:
            cost.diesel += inputs_calc.line_cost(refuel.fuel_l, price.dzd_per_unit)
    if not farm.count_equipment:
        return costs
    zone = ZoneInfo(farm.timezone)
    runs: dict[uuid.UUID, list[calc.GensetRun]] = defaultdict(list)
    unknown_start: set[uuid.UUID] = set()
    for logs in out.logs.values():
        for log in logs:
            if log.genset_machine_id is None or log.hours is None:
                continue
            # Without a start time the run is taken from the start of its farm day.
            if log.start_at is None:
                unknown_start.add(log.genset_machine_id)
            began = log.start_at or datetime.combine(log.date, time(), tzinfo=zone)
            runs[log.genset_machine_id].append(
                calc.GensetRun(
                    pivot=str(log.pivot_id),
                    start_s=int(began.timestamp()),
                    hours=log.hours,
                    dzd_per_h=log.genset_dzd_per_h,
                )
            )
    for genset_id, rows in runs.items():
        cost = costs[genset_id]
        cost.running, unpriced_h = calc.genset_running_cost(rows)
        # When one pivot runs alone its hours are the genset's hours, whatever the start.
        together = len({row.pivot for row in rows}) > 1
        cost.estimated = together and genset_id in unknown_start and cost.running > 0
        if unpriced_h > 0:
            cost.missing.add(MACHINE_CODE)
    return costs


def _split_genset(out: LogCosts, cost: _GensetCost, users: dict[uuid.UUID, Decimal | None]) -> None:
    for pivot_id in users:
        out.pivots[pivot_id].shared |= len(users) > 1
    if not cost.used:
        return
    hours = list(users.values())
    total = sum_known(hours)
    if len(users) == 1:
        weights = [Decimal(1)]
    elif total is None or total == 0:
        for pivot_id in users:
            out.pivots[pivot_id].genset_counted = False
        out.unsplit.diesel += cost.diesel
        out.unsplit.genset += cost.running
        out.unsplit.genset_estimated |= cost.estimated
        out.unsplit.genset_missing |= cost.missing
        return
    else:
        weights = [value for value in hours if value is not None]
    diesel = calc.split_by_hours(cost.diesel, weights)
    running = calc.split_by_hours(cost.running, weights)
    all_hours = sum(weights, Decimal(0))
    for index, pivot_id in enumerate(users):
        if weights[index] == 0:
            continue
        amounts = out.pivots[pivot_id]
        amounts.diesel += diesel[index]
        amounts.genset += running[index]
        amounts.genset_estimated |= cost.estimated
        amounts.genset_missing |= cost.missing
        if cost.litres > 0:
            share = calc.genset_share(weights[index], all_hours)
            amounts.diesel_l = (amounts.diesel_l or Decimal(0)) + cost.litres * share
