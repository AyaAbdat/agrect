"""Who may open a farm, which parts of it, and which amounts of money (D-123, D-124).

There are no hard-coded permissions by job: the owner switches each part, each action and
each kind of money on or off per person. The job only fills in starting values in the UI.

Three kinds of access:
  owner   the farm's owner: everything.
  admin   the shared Agrect admin account: every farm, read only (GET/HEAD), all amounts.
  member  a person invited by the owner (worker.status == "active"): their own switches.

Every farm-scoped route resolves its access here, through `get_current_farm` /
`get_current_block` or through `farm_allowed` / `block_allowed` in services that load a row
by its own id. A person without any relation to the farm gets the usual 404; a member asking
for a part or a write that is switched off gets 403 `access.denied`.
"""

from __future__ import annotations

import re
import uuid
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError

# The eight parts of the app a person can see (invite and edit access, D-TI-02 / D-TI-05).
PARTS: tuple[str, ...] = (
    "blocks_maps",
    "irrigation_fertigation",
    "pivots_gensets",
    "pests_spraying",
    "growth_harvest",
    "records_compliance",
    "team_tasks",
    "farm_settings",
)
# Actions a person can be given even with "view only" (section 2 of the 12 Dec update).
ACTIONS: tuple[str, ...] = ("add_missions", "add_logs", "set_attendance", "self_clock_in")
# The four money switches, all off by default for staff.
MONEY: tuple[str, ...] = ("inputs", "fuel_genset", "wages", "sales")

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
OWNER_ONLY = "owner_only"
ANY_MEMBER = "any"


@dataclass(frozen=True)
class Access:
    kind: str  # owner | admin | member
    worker_id: uuid.UUID | None
    parts: frozenset[str]
    all_blocks: bool
    block_ids: frozenset[uuid.UUID]
    can_add: bool
    actions: frozenset[str]
    money: frozenset[str]

    @property
    def is_owner(self) -> bool:
        return self.kind == "owner"

    def sees_block(self, block_id: uuid.UUID) -> bool:
        return self.all_blocks or block_id in self.block_ids

    @property
    def money_hidden(self) -> frozenset[str]:
        return frozenset(MONEY) - self.money


OWNER_ACCESS = Access(
    kind="owner",
    worker_id=None,
    parts=frozenset(PARTS),
    all_blocks=True,
    block_ids=frozenset(),
    can_add=True,
    actions=frozenset(ACTIONS),
    money=frozenset(MONEY),
)
ADMIN_ACCESS = Access(
    kind="admin",
    worker_id=None,
    parts=frozenset(PARTS),
    all_blocks=True,
    block_ids=frozenset(),
    can_add=False,
    actions=frozenset(),
    money=frozenset(MONEY),
)


# --- route map: path template (ids as *) -> (part for reading, action that allows a write) ---
# Order matters: the first matching pattern wins. Patterns are full matches.
_R = list[tuple[str, str, str | None]]
ROUTE_PARTS: _R = [
    # Team management stays with the owner, whatever the switches say.
    (r"/v1/farms/\*/invites(/.*)?", OWNER_ONLY, None),
    (r"/v1/farms/\*/people/\*/access", OWNER_ONLY, None),
    (r"/v1/farms/\*/people/\*/invite(/.*)?", OWNER_ONLY, None),
    (r"/v1/farms/\*/logo", ANY_MEMBER, "farm_settings"),
    (r"/v1/farms/\*/access", ANY_MEMBER, None),
    # Any member: the farm itself (read), weather, alerts, captures, journal, catalogue.
    (r"/v1/farms/\*", ANY_MEMBER, None),
    (r"/v1/farms/\*/weather/.*", ANY_MEMBER, ANY_MEMBER),
    (r"/v1/farms/\*/alerts(/.*)?", ANY_MEMBER, ANY_MEMBER),
    (r"/v1/farms/\*/captures(/.*)?", ANY_MEMBER, ANY_MEMBER),
    (r"/v1/blocks/\*/journal", ANY_MEMBER, None),
    (r"/v1/blocks/\*/stage-at", ANY_MEMBER, None),
    (r"/v1/farms/\*/jobs/status", ANY_MEMBER, None),
    # The log of export links and revoking one stay with the owner.
    (r"/v1/farms/\*/exports/links(/\*)?", OWNER_ONLY, None),
    # Exports (D-138): each template checks its own part, blocks and money columns.
    (r"/v1/farms/\*/exports(/(link|email))?", ANY_MEMBER, ANY_MEMBER),
    # Farm settings.
    (r"/v1/farms/\*/weather-source", "farm_settings", None),
    (r"/v1/farms/\*/thresholds", ANY_MEMBER, "farm_settings"),
    (r"/v1/farms/\*/season-starts", ANY_MEMBER, "farm_settings"),
    (r"/v1/farms/\*/gdd-settings(/.*)?", ANY_MEMBER, "farm_settings"),
    (r"/v1/blocks/\*/gdd-setting", ANY_MEMBER, "farm_settings"),
    (r"/v1/farms/\*/alert-settings", "farm_settings", None),
    (r"/v1/farms/\*/alert-rules(/.*)?", "farm_settings", None),
    (r"/v1/farms/\*/stage-dd", "growth_harvest", None),
    (r"/v1/farms/\*/stage-prefs", "growth_harvest", None),
    # Blocks and maps.
    (r"/v1/farms/\*/blocks", "blocks_maps", None),
    (r"/v1/farms/\*/border(/preview)?", "blocks_maps", "farm_settings"),
    (r"/v1/blocks/\*/map-patches(/.*)?", "blocks_maps", "add_logs"),
    (
        r"/v1/blocks/\*(/(history|plantings|irrigation-layout|valves|complete|archive))?",
        "blocks_maps",
        None,
    ),
    (r"/v1/calc/registry/.*", "blocks_maps", None),
    # Irrigation and fertigation.
    (
        r"/v1/blocks/\*/(soil|irrigation-settings|water-balance|irrigation-today)",
        "irrigation_fertigation",
        None,
    ),
    (r"/v1/blocks/\*/irrigation-events(/\*)?", "irrigation_fertigation", "add_logs"),
    (r"/v1/blocks/\*/soil-checks(/preview)?", "irrigation_fertigation", "add_logs"),
    (r"/v1/farms/\*/irrigation-today", "irrigation_fertigation", None),
    (r"/v1/calc/soilwater/.*", "irrigation_fertigation", None),
    (
        r"/v1/farms/\*/(station|station/pumps|water-sources|capacity-check|capacity-decisions)",
        "irrigation_fertigation",
        None,
    ),
    (r"/v1/(pumps|water-sources)/\*(/.*)?", "irrigation_fertigation", None),
    # Pivots, gensets and machines.
    (
        r"/v1/farms/\*/(machines|maintenance/due|maintenance-plan(/deviations)?|maintenance-items(/.*)?)",
        "pivots_gensets",
        "add_logs",
    ),
    (r"/v1/(machines|maintenance)/\*(/.*)?", "pivots_gensets", "add_logs"),
    (
        r"/v1/blocks/\*/pivot(/(calibration|speed|hour-meter|history|costs))?",
        "pivots_gensets",
        None,
    ),
    (r"/v1/farms/\*/pivots/compare", "pivots_gensets", None),
    (r"/v1/blocks/\*/pivot/logs(/preview|/\*)?", "pivots_gensets", "add_logs"),
    # Pests and spraying (operations also carry fertiliser applications and products).
    (r"/v1/blocks/\*/(traps|ipm)(/.*)?", "pests_spraying", "add_logs"),
    (r"/v1/blocks/\*/reentry", "pests_spraying", None),
    (r"/v1/farms/\*/(operations|products)", "pests_spraying", "add_logs"),
    (r"/v1/(operations|products)/\*", "pests_spraying", "add_logs"),
    (r"/v1/calc/operation-product", "pests_spraying", None),
    # Stock and costs: amounts are hidden by the money switches; price writes need money access.
    (r"/v1/farms/\*/(stock|stock-moves|stock/from-catalog)", "pests_spraying", "add_logs"),
    (r"/v1/stock-moves/\*", "pests_spraying", "add_logs"),
    (r"/v1/farms/\*/prices", ANY_MEMBER, ANY_MEMBER),
    (r"/v1/prices/\*", ANY_MEMBER, ANY_MEMBER),
    (r"/v1/(farms|blocks)/\*/costs", ANY_MEMBER, None),
    # Cost settings (D-129): everyone may know what is counted; rates stay with farm settings.
    (r"/v1/farms/\*/cost-settings", ANY_MEMBER, "farm_settings"),
    (r"/v1/farms/\*/(machine-rates|worker-rates)", "farm_settings", None),
    (r"/v1/(machine-rates|worker-rates)/\*", "farm_settings", None),
    # Workday times (D-136): everyone may know them; changing them is a farm setting.
    (r"/v1/farms/\*/workday", ANY_MEMBER, "farm_settings"),
    # Growth and harvest.
    (
        r"/v1/blocks/\*/(seasons/\*|stages|harvest(/\*)?|crop-plan(/.*)?|season-review)",
        "growth_harvest",
        "add_logs",
    ),
    (r"/v1/block-seasons/\*/observations(/\*)?", "growth_harvest", "add_logs"),
    (r"/v1/blocks/\*/forage-cuts(/\*)?", "growth_harvest", "add_logs"),
    (
        r"/v1/farms/\*/(stages/summary|harvest/summary|timeline|compare|scores|week-review|series(/metrics)?|dashboard-charts(/\*)?)",
        "growth_harvest",
        None,
    ),
    (r"/v1/calc/harvest", "growth_harvest", None),
    # Records and compliance.
    (r"/v1/farms/\*/records/.*", "records_compliance", None),
    (r"/v1/farms/\*/compliance/.*", "records_compliance", None),
    (r"/v1/farms/\*/protocols(/.*)?", "records_compliance", None),
    # Team and tasks.
    (r"/v1/farms/\*/attendance(/(summary|today))?", "team_tasks", "set_attendance"),
    (r"/v1/farms/\*/tasks(/\*)?", "team_tasks", "add_missions"),
    (r"/v1/farms/\*/task-machines", "team_tasks", "add_missions"),
    (r"/v1/farms/\*/(workers|people(/.*)?|qualifications/.*|labour-norms)", "team_tasks", None),
    (r"/v1/workers/\*", "team_tasks", None),
]
_COMPILED = [(re.compile(pattern), part, action) for pattern, part, action in ROUTE_PARTS]
_ID = re.compile(r"\{[a-z_]+\}")


def route_rule(template: str) -> tuple[str, str | None] | None:
    """(part, write action) for a route template such as /v1/farms/{farm_id}/blocks."""
    path = _ID.sub("*", template)
    for pattern, part, action in _COMPILED:
        if pattern.fullmatch(path):
            return part, action
    return None


# --- request context (set by the app-wide dependency `capture_request`) ---
_request: ContextVar[Request | None] = ContextVar("agrect_request", default=None)


async def capture_request(request: Request) -> None:
    """App-wide dependency: remembers the request (route template, method, JSON body)."""
    _request.set(request)
    request.state.json_body = None
    if request.method in WRITE_METHODS and request.headers.get("content-type", "").startswith(
        "application/json"
    ):
        try:
            request.state.json_body = await request.json()
        except ValueError:
            request.state.json_body = None


def current_request() -> Request | None:
    return _request.get()


# --- resolving access ---
def resolve_access(db: Session, user: Any, farm: Any) -> Access | None:
    """The user's access to the farm, or None when they have no relation to it."""
    if farm.owner_user_id == user.id:
        if farm.suspended_at is not None:
            raise AppError("farm.suspended", 403)
        return OWNER_ACCESS
    if getattr(user, "is_admin", False):
        return ADMIN_ACCESS
    from app.modules.labour.models import Worker  # local import: models import core

    worker = db.scalar(
        select(Worker).where(
            Worker.farm_id == farm.id,
            Worker.user_id == user.id,
            Worker.status == "active",
            Worker.active.is_(True),
        )
    )
    if worker is None:
        return None
    if farm.suspended_at is not None:
        raise AppError("farm.suspended", 403)
    return Access(
        kind="member",
        worker_id=worker.id,
        parts=frozenset(p for p in worker.parts if p in PARTS),
        all_blocks=worker.all_blocks,
        block_ids=frozenset(worker.block_ids or ()),
        can_add=worker.can_add,
        actions=frozenset(a for a in worker.actions if a in ACTIONS),
        money=frozenset(m for m in worker.money if m in MONEY),
    )


def _route_template(request: Request) -> str | None:
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    if not isinstance(path, str):
        return None
    # Routers are included under /v1; lazily included routes report their path without it.
    return path if path.startswith("/v1/") else f"/v1{path}"


def _enforce(access: Access, request: Request | None) -> None:
    """Raise 403 access.denied when the current route is switched off for this access."""
    if request is None:
        return
    method = request.method.upper()
    is_write = method in WRITE_METHODS
    if access.kind == "admin":
        if is_write:
            raise AppError("access.read_only", 403)
        return
    if access.is_owner:
        return
    template = _route_template(request)
    rule = route_rule(template) if template else None
    if rule is None:
        # A route nobody mapped is the owner's alone (a test keeps the map complete).
        raise AppError("access.denied", 403)
    part, action = rule
    if part == OWNER_ONLY:
        raise AppError("access.denied", 403)
    granted_by_action = action is not None and action in access.actions
    if part != ANY_MEMBER and part not in access.parts and not granted_by_action:
        raise AppError("access.denied", 403)
    if is_write:
        if action == ANY_MEMBER or granted_by_action:
            pass
        elif action == "farm_settings":
            if not ("farm_settings" in access.parts and access.can_add):
                raise AppError("access.denied", 403)
        elif part != ANY_MEMBER and access.can_add:
            pass
        else:
            raise AppError("access.denied", 403)
    _check_money_writes(access, request)


def _check_money_writes(access: Access, request: Request) -> None:
    """A body that sets an amount needs the matching money switch (D-124)."""
    body = getattr(request.state, "json_body", None)
    if body is None or not access.money_hidden:
        return
    for category in money_categories_in(body):
        if category is None or category in access.money_hidden:
            raise AppError("money.forbidden", 403)


def require_money(category: str) -> None:
    """403 money.forbidden when the current person has this money switch off (D-124).

    For writes whose body carries no amount but that change one (deleting or re-dating a rate).
    """
    access = current_access()
    if access is not None and category in access.money_hidden:
        raise AppError("money.forbidden", 403)


def _remember(access: Access, request: Request | None) -> None:
    if request is None:
        return
    request.state.access = access
    hidden = access.money_hidden
    if hidden:
        request.state.money_hidden = hidden


def farm_allowed(db: Session, user: Any, farm: Any) -> bool:
    """False when the user has no relation to the farm (callers answer 404).

    Raises 403 when they have one but the current route or write is switched off.
    """
    access = resolve_access(db, user, farm)
    if access is None:
        return False
    request = current_request()
    _enforce(access, request)
    _remember(access, request)
    return True


def block_allowed(db: Session, user: Any, block: Any) -> bool:
    farm = block.farm
    if not farm_allowed(db, user, farm):
        return False
    access = current_access()
    return access is None or access.sees_block(block.id)


def current_access() -> Access | None:
    request = current_request()
    if request is None:
        return None
    return getattr(request.state, "access", None)


def visible_block_filter(block_ids: list[uuid.UUID]) -> list[uuid.UUID]:
    """Keep only the blocks the current person may see (owner and admin: all)."""
    access = current_access()
    if access is None or access.all_blocks:
        return block_ids
    return [block_id for block_id in block_ids if block_id in access.block_ids]


def sees_block(block_id: uuid.UUID) -> bool:
    access = current_access()
    return access is None or access.sees_block(block_id)


# --- money (D-124) ---
# Which money switch covers an amount. Amounts are every key containing "dzd".
_RESOURCE_CATEGORY = {
    "product": "inputs",
    "labour": "wages",
    "labour_h": "wages",
    "machine": "fuel_genset",
    "machine_h": "fuel_genset",
    "fuel": "fuel_genset",
    "fuel_l": "fuel_genset",
    "energy": "fuel_genset",
    "energy_kwh": "fuel_genset",
    "water": "fuel_genset",
    "water_m3": "fuel_genset",
    "sales": "sales",
    "revenue": "sales",
    # Pivot cost sources (D-132).
    "inputs": "inputs",
    "sprays": "inputs",
    "diesel": "fuel_genset",
    "genset": "fuel_genset",
    "equipment": "fuel_genset",
}
# Maps of amounts by source or category: each amount follows its own switch.
_AMOUNT_MAPS = ("by_source", "by_category", "totals_dzd")
_KEY_HINTS = (
    ("labour", "wages"),
    ("wage", "wages"),
    ("fuel", "fuel_genset"),
    ("machine", "fuel_genset"),
    ("genset", "fuel_genset"),
    ("purchase", "fuel_genset"),  # what a machine cost (D-129)
    ("energy", "fuel_genset"),
    ("water", "fuel_genset"),
    ("revenue", "sales"),
    ("sales", "sales"),
    ("product", "inputs"),
    ("unit_price", "inputs"),  # a product added to stock from the catalogue (D-137)
    ("input", "inputs"),
)


def _is_money_key(key: str) -> bool:
    return "dzd" in key or key in ("wage_rate", "unit_price")


def category_for(key: str, siblings: dict[str, Any]) -> str | None:
    """The money switch for an amount, or None when it mixes kinds (needs every switch)."""
    for discriminator in ("resource", "source", "category", "kind"):
        value = siblings.get(discriminator)
        if isinstance(value, str) and value in _RESOURCE_CATEGORY:
            return _RESOURCE_CATEGORY[value]
    lowered = key.lower()
    for hint, category in _KEY_HINTS:
        if hint in lowered:
            return category
    return None


def money_categories_in(body: Any) -> list[str | None]:
    found: list[str | None] = []
    if isinstance(body, dict):
        for key, value in body.items():
            if _is_money_key(key) and value is not None:
                found.append(category_for(key, body))
            else:
                found.extend(money_categories_in(value))
    elif isinstance(body, list):
        for item in body:
            found.extend(money_categories_in(item))
    return found


def redact_money(payload: Any, hidden: frozenset[str]) -> Any:
    """Replace each hidden amount with null and mark its object `money_hidden: true`."""
    if isinstance(payload, list):
        return [redact_money(item, hidden) for item in payload]
    if not isinstance(payload, dict):
        return payload
    out: dict[str, Any] = {}
    marked = False
    for key, value in payload.items():
        if key in _AMOUNT_MAPS and isinstance(value, dict):
            kept: dict[str, Any] = {}
            for source, amount in value.items():
                category = _RESOURCE_CATEGORY.get(source)
                if category is None or category in hidden:
                    kept[source] = None
                    marked = marked or amount is not None
                else:
                    kept[source] = amount
            out[key] = kept
            continue
        if _is_money_key(key):
            category = category_for(key, payload)
            if (category is None and hidden) or category in hidden:
                if value is not None:
                    marked = True
                out[key] = None
                continue
        out[key] = redact_money(value, hidden)
    if marked:
        out["money_hidden"] = True
    return out


def visible_blocks_clause(block_id_column: Any) -> Any:
    """SQL filter keeping only the blocks the current person may see (true for all others)."""
    from sqlalchemy import true

    access = current_access()
    if access is None or access.all_blocks:
        return true()
    return block_id_column.in_(list(access.block_ids))
