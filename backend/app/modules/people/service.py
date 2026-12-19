"""People (workers) with qualifications, and the records that name them (D-108)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import any_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.farms.models import Farm
from app.modules.labour.models import LabourLog, Worker
from app.modules.labour.service import _worker_out
from app.modules.operations.models import Operation
from app.modules.people import calc
from app.modules.people.models import Qualification
from app.modules.people.schemas import (
    PeopleOut,
    PeopleSummaryOut,
    PersonOut,
    PersonRecordOut,
    PersonRowOut,
    QualificationIn,
    QualificationOut,
    QualificationPatch,
)
from app.modules.registry.models import Block

EXPIRING_DAYS = 60
_FIELDS = ("kind", "title", "obtained_on", "expires_on")


def _today(farm: Farm) -> date:
    return datetime.now(UTC).astimezone(ZoneInfo(farm.timezone)).date()


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    token = if_match.strip().strip('"')
    try:
        presented = int(token)
    except ValueError:
        raise AppError("conflict.version", 409) from None
    if presented != version:
        raise AppError("conflict.version", 409)


def _worker_or_404(db: Session, farm: Farm, worker_id: uuid.UUID) -> Worker:
    worker = db.get(Worker, worker_id)
    if worker is None or worker.farm_id != farm.id:
        raise AppError("worker.not_found", 404)
    return worker


def _out(row: Qualification, today: date) -> QualificationOut:
    return QualificationOut(
        id=row.id,
        worker_id=row.worker_id,
        kind=row.kind,
        title=row.title,
        obtained_on=row.obtained_on,
        expires_on=row.expires_on,
        valid_today=calc.valid_on(row.obtained_on, row.expires_on, today),
        expiring_60d=calc.expiring_within(row.expires_on, today, EXPIRING_DAYS),
        has_file=row.file_path is not None,
        mime=row.mime,
        version=row.version,
    )


def _check_dates(obtained_on: date, expires_on: date | None, today: date) -> None:
    if obtained_on > today:
        raise AppError("validation_error", 422, {"obtained_on": "qualification.date_in_future"})
    if expires_on is not None and expires_on < obtained_on:
        raise AppError("validation_error", 422, {"expires_on": "qualification.expiry_before_date"})


def list_people(db: Session, farm: Farm) -> PeopleOut:
    today = _today(farm)
    workers = db.scalars(
        select(Worker).where(Worker.farm_id == farm.id).order_by(Worker.name, Worker.id)
    ).all()
    quals = db.scalars(select(Qualification).where(Qualification.farm_id == farm.id)).all()
    by_worker: dict[uuid.UUID, list[Qualification]] = {}
    for row in quals:
        by_worker.setdefault(row.worker_id, []).append(row)
    from app.modules.access.service import invite_expiry_by_worker

    expiry = invite_expiry_by_worker(db, farm.id)
    rows: list[PersonRowOut] = []
    for worker in workers:
        mine = by_worker.get(worker.id, [])
        out = _worker_out(worker)
        if worker.status == "invited":
            out.invite_expires_at = expiry.get(worker.id)
        rows.append(
            PersonRowOut(
                worker=out,
                login=worker.status == "active",
                qualifications=len(mine),
                expiring_60d=sum(
                    1 for q in mine if calc.expiring_within(q.expires_on, today, EXPIRING_DAYS)
                ),
                spray_trained=any(
                    q.kind == "spray_applicator"
                    and calc.valid_on(q.obtained_on, q.expires_on, today)
                    for q in mine
                ),
            )
        )
    return PeopleOut(
        summary=PeopleSummaryOut(
            people=len(rows),
            with_login=sum(1 for row in rows if row.login),
            trained_spray_applicators=sum(1 for row in rows if row.spray_trained),
            expiring_60d=sum(row.expiring_60d for row in rows),
        ),
        people=rows,
    )


def get_person(db: Session, farm: Farm, worker_id: uuid.UUID) -> PersonOut:
    worker = _worker_or_404(db, farm, worker_id)
    today = _today(farm)
    quals = db.scalars(
        select(Qualification)
        .where(Qualification.worker_id == worker.id)
        .order_by(Qualification.obtained_on.desc(), Qualification.id)
    ).all()
    records = db.execute(
        select(Operation.id, Operation.date, Operation.type, Block.id, Block.name)
        .join(LabourLog, LabourLog.operation_id == Operation.id)
        .join(Block, Block.id == Operation.block_id)
        .where(Operation.farm_id == farm.id, worker.id == any_(LabourLog.worker_ids))
        .order_by(Operation.date.desc(), Operation.id)
        .limit(200)
    ).all()
    return PersonOut(
        worker=_worker_out(worker),
        login=worker.status == "active",
        qualifications=[_out(row, today) for row in quals],
        records=[
            PersonRecordOut(
                operation_id=op_id,
                date=on,
                type=kind.value if hasattr(kind, "value") else str(kind),
                block_id=block_id,
                block_name=block_name,
            )
            for op_id, on, kind, block_id, block_name in records
        ],
    )


def add_qualification(
    db: Session, farm: Farm, worker_id: uuid.UUID, body: QualificationIn
) -> QualificationOut:
    worker = _worker_or_404(db, farm, worker_id)
    today = _today(farm)
    _check_dates(body.obtained_on, body.expires_on, today)
    row = Qualification(
        farm_id=farm.id,
        worker_id=worker.id,
        kind=body.kind,
        title=(body.title or "").strip() or None,
        obtained_on=body.obtained_on,
        expires_on=body.expires_on,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _out(row, today)


def _qualification_or_404(db: Session, farm: Farm, qual_id: uuid.UUID) -> Qualification:
    row = db.get(Qualification, qual_id)
    if row is None or row.farm_id != farm.id:
        raise AppError("qualification.not_found", 404)
    return row


def update_qualification(
    db: Session, farm: Farm, qual_id: uuid.UUID, body: QualificationPatch, if_match: str | None
) -> QualificationOut:
    row = _qualification_or_404(db, farm, qual_id)
    _require_if_match(row.version, if_match)
    today = _today(farm)
    changed = False
    for field in _FIELDS:
        if field not in body.model_fields_set:
            continue
        value = getattr(body, field)
        if field == "title":
            value = (value or "").strip() or None
        if field in ("kind", "obtained_on") and value is None:
            continue
        if getattr(row, field) != value:
            setattr(row, field, value)
            changed = True
    _check_dates(row.obtained_on, row.expires_on, today)
    if changed:
        row.version += 1
        row.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(row)
    return _out(row, today)


def delete_qualification(db: Session, farm: Farm, qual_id: uuid.UUID, if_match: str | None) -> None:
    row = _qualification_or_404(db, farm, qual_id)
    _require_if_match(row.version, if_match)
    db.delete(row)
    db.commit()


def trained_on(
    db: Session, worker_ids: set[uuid.UUID]
) -> dict[uuid.UUID, list[tuple[date, date | None]]]:
    """Spray-applicator qualification periods per worker, for the records' training warning."""
    if not worker_ids:
        return {}
    out: dict[uuid.UUID, list[tuple[date, date | None]]] = {}
    for worker_id, obtained, expires in db.execute(
        select(Qualification.worker_id, Qualification.obtained_on, Qualification.expires_on).where(
            Qualification.worker_id.in_(worker_ids), Qualification.kind == "spray_applicator"
        )
    ).all():
        out.setdefault(worker_id, []).append((obtained, expires))
    return out
