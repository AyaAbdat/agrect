"""What each template holds (D-138). Figures come from the services the screens use.

A money column carries its switch (D-124) and is dropped, header included, for a person
without it: a file never says that something was hidden. A shared file has none of them unless
its maker asked for the amounts.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.access import MONEY, OWNER_ACCESS, Access, current_access
from app.core.errors import AppError
from app.modules.auth.models import AppUser
from app.modules.exports.naming import file_stem, scope_part
from app.modules.exports.schemas import ExportIn
from app.modules.exports.texts import label, tx
from app.modules.farms.models import Farm
from app.modules.inputs import calc as inputs_calc
from app.modules.inputs.models import PriceResource, StockMove, StockMoveKind
from app.modules.inputs.service import get_stock, load_price_book
from app.modules.labour.attendance import attendance_days, attendance_summary
from app.modules.labour.models import Worker
from app.modules.operations.models import Operation, Product
from app.modules.pivots.costs import compare_pivots
from app.modules.pivots.models import Pivot, PivotLog
from app.modules.records.service import farm_blocks, fertiliser_records, irrigation_records
from app.modules.registry.models import Block
from app.modules.soilwater.models import IrrigationEvent

MAX_DAYS = 731
_PART = {
    "pivot_costs": "pivots_gensets",
    "irrigation_log": "irrigation_fertigation",
    "attendance": "team_tasks",
    "stock": "pests_spraying",
}
# Pivot cost sources and their money switch, in the order of the screens.
_COSTS = (
    ("inputs", "inputs"),
    ("sprays", "inputs"),
    ("diesel", "fuel_genset"),
    ("genset", "fuel_genset"),
    ("labour", "wages"),
    ("equipment", "fuel_genset"),
    ("fuel", "fuel_genset"),
    ("energy", "fuel_genset"),
    ("water", "fuel_genset"),
)
ANY_MONEY = "any"  # mixes kinds of amounts: needs every switch, like the screens
_WEEK = Decimal(7)


@dataclass(frozen=True)
class Column:
    key: str
    label: str
    # text | date | number
    kind: str = "text"
    digits: int = 0
    money: str | None = None
    # Added up in the total row.
    summed: bool = False
    # Excel formula from the letters of other columns ("{amount}{r}*{price}{r}").
    formula: str | None = None


@dataclass
class Table:
    title: str
    columns: list[Column]
    rows: list[dict[str, Any]]
    empty: str


@dataclass
class Report:
    template: str
    language: str
    farm_name: str
    title: str
    period: str
    scope: str
    stem: str
    tables: list[Table]
    notes: list[str] = field(default_factory=list)


def _access() -> Access:
    return current_access() or OWNER_ACCESS


def _visible(columns: list[Column], amounts: bool) -> list[Column]:
    hidden = _access().money_hidden if amounts else frozenset(MONEY)
    return [
        column
        for column in columns
        if column.money is None
        or (not hidden if column.money == ANY_MONEY else column.money not in hidden)
    ]


class _Names:
    """ "Done by" as a name: the person who did it, else the one who entered it (D-125)."""

    def __init__(self, db: Session, farm: Farm) -> None:
        self._db = db
        rows = db.execute(select(Worker.id, Worker.name).where(Worker.farm_id == farm.id))
        self._workers = {row.id: row.name for row in rows}
        self._users: dict[uuid.UUID, str] = {}

    def who(self, worker_id: uuid.UUID | None, user_id: uuid.UUID | None) -> str | None:
        if worker_id is not None:
            return self._workers.get(worker_id)
        if user_id is None:
            return None
        if user_id not in self._users:
            user = self._db.get(AppUser, user_id)
            self._users[user_id] = "" if user is None else (user.name or user.email)
        return self._users[user_id] or None


@dataclass
class _Request:
    """The checked request: who asks, for which blocks and people."""

    db: Session
    farm: Farm
    body: ExportIn
    zone: ZoneInfo
    # Every block the person may see, or the chosen ones.
    blocks: dict[uuid.UUID, Block]
    # Chosen blocks; for a chosen-block member, their blocks. None: the whole farm.
    block_names: list[str] | None
    people_names: list[str] | None
    # False: no money column, whatever the person may see.
    amounts: bool = True

    @property
    def language(self) -> str:
        return self.body.language

    def t(self, key: str, **values: object) -> str:
        return tx(self.language, key, **values)

    def column(self, key: str, **options: Any) -> Column:
        text = options.pop("text", key)
        return Column(key, self.t(text), **options)

    def table(self, title: str, columns: list[Column], rows: list[dict[str, Any]]) -> Table:
        return Table(self.t(title), _visible(columns, self.amounts), rows, self.t("none"))

    def shows(self, switch: str) -> bool:
        return self.amounts and switch not in _access().money_hidden

    def by_chosen_person(self, worker_id: uuid.UUID | None) -> bool:
        return not self.body.worker_ids or worker_id in self.body.worker_ids

    def clock(self, moment: datetime | None) -> str | None:
        return None if moment is None else moment.astimezone(self.zone).strftime("%H:%M")


def _pivot_costs(req: _Request) -> tuple[list[Table], list[str]]:
    data = compare_pivots(req.db, req.farm, None, req.body.date_from, req.body.date_to)
    pivots = [row for row in data.pivots if row.block_id in req.blocks]
    used = {source for row in pivots for source in row.totals_dzd}
    always = {"inputs", "sprays", "diesel", "genset"}
    columns = [
        req.column("pivot"),
        req.column("area", kind="number", digits=2),
        req.column("hours_run", kind="number", digits=1, summed=True),
        req.column("mm", kind="number", digits=1),
        req.column("diesel_l", kind="number", digits=1, summed=True),
        req.column("diesel_l_h", kind="number", digits=2),
        *(
            req.column(f"cost.{source}", kind="number", digits=2, money=switch, summed=True)
            for source, switch in _COSTS
            if source in used or source in always
        ),
        req.column("cost.total", kind="number", digits=2, money=ANY_MONEY, summed=True),
        req.column("cost.per_ha", kind="number", digits=2, money=ANY_MONEY),
        req.column("cost.per_mm", kind="number", digits=2, money=ANY_MONEY),
        req.column("unpriced", kind="number", summed=True),
    ]
    rows = [
        {
            "pivot": row.block_name,
            "area": row.net_area_ha,
            "hours_run": row.run_hours,
            "mm": row.mm_applied,
            "diesel_l": row.diesel_l,
            "diesel_l_h": row.diesel_l_h,
            **{f"cost.{source}": row.totals_dzd.get(source) for source, _switch in _COSTS},
            "cost.total": row.total_dzd,
            "cost.per_ha": row.per_ha_dzd,
            "cost.per_mm": row.per_mm_dzd,
            "unpriced": row.unpriced_count,
        }
        for row in pivots
    ]
    notes = [req.t("note.calculated")]
    if any(row.unpriced_count for row in pivots):
        notes.append(req.t("note.partial"))
    unsplit = [row.block_name for row in pivots if not row.genset_counted]
    if unsplit:
        notes.append(req.t("note.genset", names=", ".join(unsplit)))
    estimated = [row.block_name for row in pivots if row.genset_estimated]
    if estimated and req.shows("fuel_genset"):
        notes.append(req.t("note.genset_estimated", names=", ".join(estimated)))
    if not data.labour_counted:
        notes.append(req.t("note.no_labour"))
    if not data.equipment_counted:
        notes.append(req.t("note.no_equipment"))
    return [req.table("table.costs", columns, rows)], notes


def _done_by(
    req: _Request, model: Any, entered: Any, ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[uuid.UUID | None, uuid.UUID | None]]:
    rows = req.db.execute(
        select(model.id, model.done_by_worker_id, entered).where(model.id.in_(ids))
    )
    return {row[0]: (row[1], row[2]) for row in rows}


def _irrigation_table(req: _Request, names: _Names) -> Table:
    events = irrigation_records(
        req.db, req.farm, req.body.date_from, req.body.date_to, list(req.blocks) or None
    ).records
    who = _done_by(
        req, IrrigationEvent, IrrigationEvent.entered_by, [row.event_id for row in events]
    )
    rows = [
        {
            "date": row.date,
            "start": req.clock(row.start_at),
            "block": ", ".join(block.name for block in row.blocks),
            "duration_min": row.duration_min,
            "mm": row.depth_mm,
            "m3": row.volume_m3,
            "source": label(req.language, "label", row.source),
            "done_by": names.who(*who[row.event_id]),
        }
        for row in reversed(events)
        if req.by_chosen_person(who[row.event_id][0])
    ]
    columns = [
        req.column("date", kind="date"),
        req.column("start"),
        req.column("block"),
        req.column("duration_min", kind="number", summed=True),
        req.column("mm", kind="number", digits=1),
        req.column("m3", kind="number", digits=1, summed=True),
        req.column("source"),
        req.column("done_by"),
    ]
    return req.table("table.irrigation", columns, rows)


def _pivot_runs_table(req: _Request, names: _Names) -> Table:
    logs = req.db.scalars(
        select(PivotLog)
        .where(
            PivotLog.farm_id == req.farm.id,
            PivotLog.block_id.in_(list(req.blocks)),
            PivotLog.date >= req.body.date_from,
            PivotLog.date <= req.body.date_to,
        )
        .order_by(PivotLog.date, PivotLog.start_at, PivotLog.id)
    ).all()
    rows = [
        {
            "date": log.date,
            "start": req.clock(log.start_at),
            "pivot": req.blocks[log.block_id].name,
            "kind": label(req.language, "kind", log.kind.value),
            "speed": log.speed_pct,
            "hours_run": log.hours,
            "hours_source": req.t("label.entered")
            if log.entered == "hours"
            else label(req.language, "label", log.hours_label),
            "mm": log.mm_applied,
            "done_by": names.who(log.done_by_worker_id, log.entered_by),
        }
        for log in logs
        if req.by_chosen_person(log.done_by_worker_id)
    ]
    columns = [
        req.column("date", kind="date"),
        req.column("start"),
        req.column("pivot"),
        req.column("kind"),
        req.column("speed", kind="number"),
        req.column("hours_run", kind="number", digits=2, summed=True),
        req.column("hours_source"),
        req.column("mm", kind="number", digits=1),
        req.column("done_by"),
    ]
    return req.table("table.pivot_runs", columns, rows)


def _fertigation_table(
    req: _Request, names: _Names, with_pivots: bool, quantity: Callable[[Decimal], str]
) -> Table:
    kinds = ("fertigation", "pivot_fertigation") if with_pivots else ("fertigation",)
    records = [
        row
        for row in fertiliser_records(
            req.db, req.farm, req.body.date_from, req.body.date_to, list(req.blocks) or None
        ).records
        if row.type in kinds
    ]
    who = _done_by(
        req, Operation, Operation.user_id, [r.operation_id for r in records if r.operation_id]
    ) | _done_by(
        req, PivotLog, PivotLog.entered_by, [r.pivot_log_id for r in records if r.pivot_log_id]
    )
    rows = []
    for row in reversed(records):
        done = who[row.operation_id or row.pivot_log_id]  # type: ignore[index]
        if not req.by_chosen_person(done[0]):
            continue
        rows.append(
            {
                "date": row.date,
                "block": ", ".join(block.name for block in row.blocks),
                "kind": label(req.language, "kind", row.type),
                "products": "; ".join(
                    f"{line.name} {quantity(line.total_qty)} "
                    f"{label(req.language, 'unit', line.total_unit)}"
                    for line in row.products
                ),
                "area": row.area_ha,
                "n": row.n_kg_ha,
                "p2o5": row.p2o5_kg_ha,
                "k2o": row.k2o_kg_ha,
                "done_by": names.who(*done),
            }
        )
    columns = [
        req.column("date", kind="date"),
        req.column("block"),
        req.column("kind"),
        req.column("products"),
        req.column("area", kind="number", digits=2),
        req.column("n", kind="number", digits=1),
        req.column("p2o5", kind="number", digits=1),
        req.column("k2o", kind="number", digits=1),
        req.column("done_by"),
    ]
    return req.table("table.fertigation", columns, rows)


def _irrigation_log(req: _Request) -> tuple[list[Table], list[str]]:
    from app.modules.exports.render import number  # the renderer reads the types above

    names = _Names(req.db, req.farm)
    with_pivots = "pivots_gensets" in _access().parts
    has_pivots = bool(
        req.db.scalar(select(Pivot.id).where(Pivot.block_id.in_(list(req.blocks))).limit(1))
    )
    tables = [_irrigation_table(req, names)]
    notes = [req.t("note.calculated")]
    if has_pivots and with_pivots:
        tables.append(_pivot_runs_table(req, names))
    elif has_pivots:
        notes.append(req.t("note.no_pivots"))
    tables.append(
        _fertigation_table(req, names, with_pivots, lambda qty: number(qty, 3, req.language, True))
    )
    return tables, notes


def _attendance(req: _Request) -> tuple[list[Table], list[str]]:
    start, end = req.body.date_from, req.body.date_to
    summary = attendance_summary(req.db, req.farm, start, end)
    people = [row for row in summary.workers if req.by_chosen_person(row.worker_id)]
    columns = [
        req.column("person"),
        *(
            req.column(key, kind="number", summed=True)
            for key in ("present", "half_day", "leave", "absent", "late", "early")
        ),
        req.column("hours", kind="number", digits=2, summed=True),
        req.column("no_hours", kind="number", summed=True),
    ]
    if summary.labour_counted:
        columns += [
            req.column("labour_cost", kind="number", digits=2, money="wages", summed=True),
            req.column("no_wage", kind="number", money="wages", summed=True),
        ]
    totals = [
        {
            "person": row.worker_name,
            "present": row.days_present,
            "half_day": row.half_days,
            "leave": row.leave_days,
            "absent": row.absent_days,
            "late": row.late_days,
            "early": row.early_days,
            "hours": row.hours,
            "no_hours": row.days_without_hours,
            "labour_cost": row.labour_dzd,
            "no_wage": row.days_without_wage,
        }
        for row in people
    ]
    yes = req.t("yes")
    days = [
        {
            "date": row.date,
            "person": row.worker_name,
            "status": label(req.language, "status", row.status),
            "arrival": row.arrival_time,
            "departure": row.departure_time,
            "hours": row.hours,
            "hours_source": None if row.hours is None else label(req.language, "label", row.source),
            "is_late": yes if row.late else None,
            "left_early": yes if row.left_early else None,
            "note": row.note,
        }
        for row in attendance_days(req.db, req.farm, start, end)
        if req.by_chosen_person(row.worker_id)
    ]
    day_columns = [
        req.column("date", kind="date"),
        req.column("person"),
        req.column("status"),
        req.column("arrival"),
        req.column("departure"),
        req.column("hours", kind="number", digits=2),
        req.column("hours_source"),
        req.column("is_late"),
        req.column("left_early"),
        req.column("note"),
    ]
    return [
        req.table("table.people", columns, totals),
        req.table("table.days", day_columns, days),
    ], [req.t("note.calculated")]


def _stock(req: _Request) -> tuple[list[Table], list[str]]:
    farm, body = req.farm, req.body
    prices = load_price_book(req.db, farm.id)
    today = datetime.now(UTC).astimezone(req.zone).date()

    def price_on(product_id: uuid.UUID, on: date) -> Decimal | None:
        found = prices.price_for(PriceResource.product, product_id, on)
        return None if found is None else found.dzd_per_unit

    now_rows = []
    for item in get_stock(req.db, farm).items:
        price = price_on(item.product_id, today)
        now_rows.append(
            {
                "product": item.product_name,
                "amount": item.on_hand,
                "unit": label(req.language, "unit", item.unit),
                "unit_price": price,
                "value": None if price is None else inputs_calc.line_cost(item.on_hand, price),
            }
        )
    now_columns = [
        req.column("product"),
        req.column("amount", kind="number", digits=3),
        req.column("unit"),
        req.column("unit_price", kind="number", digits=2, money="inputs"),
        req.column(
            "value",
            kind="number",
            digits=2,
            money="inputs",
            summed=True,
            formula="{amount}{r}*{unit_price}{r}",
        ),
    ]

    moves = (
        select(StockMove)
        .outerjoin(Operation, Operation.id == StockMove.operation_id)
        .outerjoin(PivotLog, PivotLog.id == StockMove.pivot_log_id)
        .where(
            StockMove.farm_id == farm.id,
            StockMove.kind == StockMoveKind.use,
            StockMove.date >= body.date_from,
            StockMove.date <= body.date_to,
        )
    )
    if req.block_names is not None:
        ids = list(req.blocks)
        moves = moves.where(or_(Operation.block_id.in_(ids), PivotLog.block_id.in_(ids)))
    used: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    cost: dict[uuid.UUID, Decimal] = {}
    unpriced: dict[uuid.UUID, int] = defaultdict(int)
    for move in req.db.scalars(moves):
        used[move.product_id] -= move.qty
        price = price_on(move.product_id, move.date)
        if price is None:
            unpriced[move.product_id] += 1
        else:
            cost[move.product_id] = cost.get(move.product_id, Decimal(0)) + inputs_calc.line_cost(
                -move.qty, price
            )
    days = (body.date_to - body.date_from).days + 1
    products = req.db.scalars(
        select(Product).where(Product.id.in_(list(used))).order_by(Product.name, Product.id)
    ).all()
    use_rows = [
        {
            "product": product.name,
            "used": used[product.id],
            "unit": label(req.language, "unit", product.unit.value),
            "per_week": inputs_calc.per_week(used[product.id], days),
            "use_cost": cost.get(product.id),
            "uses_unpriced": unpriced[product.id],
        }
        for product in products
    ]
    use_columns = [
        req.column("product"),
        req.column("used", kind="number", digits=3),
        req.column("unit"),
        req.column("per_week", kind="number", digits=3, formula=f"{{used}}{{r}}*7/{days}"),
        req.column("use_cost", kind="number", digits=2, money="inputs", summed=True),
        req.column("uses_unpriced", kind="number", money="inputs", summed=True),
    ]
    notes = [
        req.t("note.stock_day", day=today),
        req.t("note.use"),
        req.t("note.calculated"),
    ]
    return [
        req.table("table.stock_now", now_columns, now_rows),
        req.table("table.use", use_columns, use_rows),
    ], notes


_BUILD = {
    "pivot_costs": _pivot_costs,
    "irrigation_log": _irrigation_log,
    "attendance": _attendance,
    "stock": _stock,
}
# Filters a template has no use for are refused, never ignored.
_NO_BLOCKS = ("attendance",)
_NO_PEOPLE = ("pivot_costs", "stock")


def _checked(db: Session, farm: Farm, body: ExportIn) -> _Request:
    access = _access()
    if _PART[body.template] not in access.parts:
        raise AppError("access.denied", 403)
    errors: dict[str, str] = {}
    if body.date_to < body.date_from:
        errors["to"] = "records.range_invalid"
    elif (body.date_to - body.date_from).days > MAX_DAYS:
        errors["to"] = "records.range_too_long"
    if body.block_ids and body.template in _NO_BLOCKS:
        errors["block_ids"] = "export.filter_not_used"
    if body.worker_ids and body.template in _NO_PEOPLE:
        errors["worker_ids"] = "export.filter_not_used"
    if errors:
        raise AppError("validation_error", 422, errors)
    # 404 for a block of another farm, and for one outside the person's chosen blocks.
    blocks = farm_blocks(db, farm, body.block_ids or None)
    if body.template == "pivot_costs":
        pivots = set(db.scalars(select(Pivot.block_id).where(Pivot.farm_id == farm.id)))
        if any(block_id not in pivots for block_id in body.block_ids):
            raise AppError("validation_error", 422, {"block_ids": "export.not_a_pivot"})
        blocks = {key: block for key, block in blocks.items() if key in pivots}
    whole = not body.block_ids and access.all_blocks
    names = None if whole else sorted(block.name for block in blocks.values())
    people = None
    if body.worker_ids:
        found = db.scalars(
            select(Worker).where(Worker.farm_id == farm.id, Worker.id.in_(body.worker_ids))
        ).all()
        if len(found) != len(set(body.worker_ids)):
            raise AppError("worker.not_found", 404)
        people = sorted(row.name for row in found)
    return _Request(db, farm, body, ZoneInfo(farm.timezone), blocks, names, people)


def build_report(db: Session, farm: Farm, body: ExportIn, *, amounts: bool = True) -> Report:
    req = _checked(db, farm, body)
    req.amounts = amounts
    kind = {"pivot_costs": "pivots", "attendance": "people"}.get(body.template, "blocks")
    names = req.people_names if kind == "people" else req.block_names
    # The log is filtered by people too: say so in the heading.
    everyone = [] if kind == "people" or req.people_names is None else req.people_names
    shown = [req.t(f"scope.{kind}_all")] if names is None else names
    tables, notes = _BUILD[body.template](req)
    return Report(
        template=body.template,
        language=body.language,
        farm_name=farm.name,
        title=req.t(f"title.{body.template}"),
        period=req.t("period", a=body.date_from, b=body.date_to),
        scope=", ".join([*shown, *everyone]),
        stem=file_stem(
            farm.name,
            body.template,
            scope_part(kind, names, body.language),
            body.date_from,
            body.date_to,
            body.language,
        ),
        tables=tables,
        notes=notes,
    )
