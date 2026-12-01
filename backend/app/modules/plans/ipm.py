"""Block IPM plan (D-115): pests and diseases with trigger, three escalation steps,
beneficials, allowed products with stock on hand, and a budget. Every value is the
grower's; edits need a reason and are kept as deviations."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.inputs.service import get_stock
from app.modules.operations.models import Product
from app.modules.pests.service import list_traps
from app.modules.plans.models import IpmEntry, PlanChange
from app.modules.plans.schemas import (
    DeviationsOut,
    IpmEntryOut,
    IpmIn,
    IpmListOut,
    IpmPatch,
    IpmProductOut,
    IpmTrapOut,
)
from app.modules.plans.service import _clean_reason, _deviations, _require_if_match, _text
from app.modules.registry.models import Block

TEXT_FIELDS = ("recognition", "trigger", "step1", "step2", "step3", "beneficials")


def _clean(value: str | None) -> str | None:
    return (value or "").strip() or None


def _outs(db: Session, block: Block, rows: list[IpmEntry]) -> list[IpmEntryOut]:
    farm = db.get(Farm, block.farm_id)
    wanted = {pid for row in rows for pid in row.product_ids}
    products: dict[uuid.UUID, Product] = (
        {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(wanted))).all()}
        if wanted
        else {}
    )
    stock = (
        {item.product_id: item for item in get_stock(db, farm).items}
        if wanted and farm is not None
        else {}
    )
    traps = list_traps(db, block).traps if rows else []
    out: list[IpmEntryOut] = []
    for row in rows:
        linked = [
            IpmTrapOut(id=t.id, name=t.name, status=t.status, latest_count=t.latest_count)
            for t in traps
            if t.active and t.pest.strip().casefold() == row.name.strip().casefold()
        ]
        items = []
        for pid in row.product_ids:
            product = products.get(pid)
            if product is None:
                continue
            level = stock.get(pid)
            items.append(
                IpmProductOut(
                    product_id=pid,
                    name=product.name,
                    unit=level.unit if level is not None else str(product.unit),
                    on_hand=level.on_hand if level is not None else None,
                )
            )
        out.append(
            IpmEntryOut(
                id=row.id,
                block_id=row.block_id,
                name=row.name,
                kind=row.kind,
                recognition=row.recognition,
                trigger=row.trigger,
                step1=row.step1,
                step2=row.step2,
                step3=row.step3,
                beneficials=row.beneficials,
                products=items,
                budget_dzd=row.budget_dzd,
                reviewed_on=row.reviewed_on,
                traps=linked,
                updated_at=row.updated_at,
                version=row.version,
            )
        )
    return out


def list_ipm(db: Session, block: Block) -> IpmListOut:
    rows = list(
        db.scalars(
            select(IpmEntry)
            .where(IpmEntry.block_id == block.id)
            .order_by(IpmEntry.kind.desc(), IpmEntry.name, IpmEntry.id)
        ).all()
    )
    return IpmListOut(entries=_outs(db, block, rows))


def _check(
    db: Session, block: Block, name: str, product_ids: list[uuid.UUID], budget: Decimal | None
) -> None:
    fields: dict[str, str] = {}
    if name.strip() == "":
        fields["name"] = "ipm.name_required"
    if budget is not None and budget < 0:
        fields["budget_dzd"] = "ipm.budget_negative"
    if product_ids:
        found = set(
            db.scalars(
                select(Product.id).where(
                    Product.id.in_(product_ids), Product.farm_id == block.farm_id
                )
            ).all()
        )
        if found != set(product_ids):
            fields["product_ids"] = "ipm.product_unknown"
    if fields:
        raise AppError("validation_error", 422, fields)


def _entry_or_404(db: Session, block: Block, entry_id: uuid.UUID) -> IpmEntry:
    row = db.get(IpmEntry, entry_id)
    if row is None or row.block_id != block.id:
        raise AppError("ipm.not_found", 404)
    return row


def create_ipm(db: Session, block: Block, body: IpmIn) -> IpmEntryOut:
    product_ids = list(dict.fromkeys(body.product_ids))
    _check(db, block, body.name, product_ids, body.budget_dzd)
    row = IpmEntry(
        farm_id=block.farm_id,
        block_id=block.id,
        name=body.name.strip(),
        kind=body.kind,
        product_ids=product_ids,
        budget_dzd=body.budget_dzd,
        reviewed_on=body.reviewed_on,
        **{field: _clean(getattr(body, field)) for field in TEXT_FIELDS},
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _outs(db, block, [row])[0]


def update_ipm(
    db: Session,
    block: Block,
    user: AppUser,
    entry_id: uuid.UUID,
    body: IpmPatch,
    if_match: str | None,
) -> IpmEntryOut:
    """A plan change needs a reason (kept as a deviation); marking it reviewed does not."""
    row = _entry_or_404(db, block, entry_id)
    _require_if_match(row.version, if_match)
    given = body.model_fields_set - {"reason"}
    values: dict[str, object] = {}
    if "name" in given and body.name is not None:
        values["name"] = body.name.strip()
    if "kind" in given and body.kind is not None:
        values["kind"] = body.kind
    for field in TEXT_FIELDS:
        if field in given:
            values[field] = _clean(getattr(body, field))
    if "product_ids" in given:
        values["product_ids"] = list(dict.fromkeys(body.product_ids or []))
    if "budget_dzd" in given:
        values["budget_dzd"] = body.budget_dzd
    _check(
        db,
        block,
        str(values.get("name", row.name)),
        list(values.get("product_ids", row.product_ids)),  # type: ignore[call-overload]
        values.get("budget_dzd", row.budget_dzd),  # type: ignore[arg-type]
    )
    changed = {k: v for k, v in values.items() if getattr(row, k) != v}
    now = datetime.now(UTC)
    if changed:
        reason = _clean_reason(body.reason, "ipm.reason_required")
        for field, value in changed.items():
            old = getattr(row, field)
            db.add(
                PlanChange(
                    farm_id=block.farm_id,
                    plan_kind="ipm",
                    plan_id=row.id,
                    block_id=row.block_id,
                    field=field,
                    old_value=_text(_names(db, old) if field == "product_ids" else old),
                    new_value=_text(_names(db, value) if field == "product_ids" else value),
                    reason=reason,
                    user_id=user.id,
                    changed_at=now,
                )
            )
            setattr(row, field, value)
    reviewed = "reviewed_on" in given and body.reviewed_on != row.reviewed_on
    if reviewed:
        row.reviewed_on = body.reviewed_on
    if changed or reviewed:
        row.version += 1
        row.updated_at = now
    db.commit()
    db.refresh(row)
    return _outs(db, block, [row])[0]


def _names(db: Session, ids: object) -> str | None:
    if not ids:
        return None
    rows = db.scalars(select(Product).where(Product.id.in_(list(ids)))).all()  # type: ignore[call-overload]
    return ", ".join(sorted(p.name for p in rows))


def delete_ipm(db: Session, block: Block, entry_id: uuid.UUID, if_match: str | None) -> None:
    row = _entry_or_404(db, block, entry_id)
    _require_if_match(row.version, if_match)
    db.delete(row)
    db.commit()


def ipm_deviations(db: Session, block: Block) -> DeviationsOut:
    rows = list(
        db.scalars(
            select(PlanChange)
            .where(PlanChange.block_id == block.id, PlanChange.plan_kind == "ipm")
            .order_by(PlanChange.changed_at, PlanChange.field)
        ).all()
    )
    names = (
        {
            row.id: row.name
            for row in db.scalars(
                select(IpmEntry).where(IpmEntry.id.in_({change.plan_id for change in rows}))
            ).all()
        }
        if rows
        else {}
    )
    return _deviations(db, rows, names)
