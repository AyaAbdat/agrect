"""Team tasks (D-109)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import doneby
from app.core.errors import AppError
from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.labour.models import Worker
from app.modules.registry.models import Block
from app.modules.tasks.models import FarmTask
from app.modules.tasks.schemas import TaskIn, TaskListOut, TaskOut, TaskPatch

_FIELDS = ("title", "notes", "block_id", "worker_id", "due_on", "status")


def _today(farm: Farm) -> date:
    return datetime.now(UTC).astimezone(ZoneInfo(farm.timezone)).date()


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    try:
        presented = int(if_match.strip().strip('"'))
    except ValueError:
        raise AppError("conflict.version", 409) from None
    if presented != version:
        raise AppError("conflict.version", 409)


def _check_refs(
    db: Session, farm: Farm, block_id: uuid.UUID | None, worker_id: uuid.UUID | None
) -> None:
    if block_id is not None:
        block = db.get(Block, block_id)
        if block is None or block.farm_id != farm.id:
            raise AppError("block.not_found", 404)
    if worker_id is not None:
        worker = db.get(Worker, worker_id)
        if worker is None or worker.farm_id != farm.id:
            raise AppError("worker.not_found", 404)


def _title(value: str | None) -> str:
    if value is None or value.strip() == "":
        raise AppError("validation_error", 422, {"title": "task.title_required"})
    return value.strip()


def _outs(db: Session, farm: Farm, rows: list[FarmTask]) -> list[TaskOut]:
    today = _today(farm)
    block_ids = {row.block_id for row in rows if row.block_id}
    worker_ids = {row.worker_id for row in rows if row.worker_id}
    blocks = (
        dict(db.execute(select(Block.id, Block.name).where(Block.id.in_(block_ids))).all())
        if block_ids
        else {}
    )
    workers = (
        dict(db.execute(select(Worker.id, Worker.name).where(Worker.id.in_(worker_ids))).all())
        if worker_ids
        else {}
    )
    return [
        TaskOut(
            id=row.id,
            title=row.title,
            notes=row.notes,
            block_id=row.block_id,
            block_name=blocks.get(row.block_id) if row.block_id else None,
            worker_id=row.worker_id,
            worker_name=workers.get(row.worker_id) if row.worker_id else None,
            due_on=row.due_on,
            overdue=row.status != "done" and row.due_on is not None and row.due_on < today,
            status=row.status,  # type: ignore[arg-type]
            done_at=row.done_at,
            version=row.version,
            created_at=row.created_at,
            done_by=doneby.out(db, row.done_by_worker_id, row.created_by)
            if row.status == "done"
            else None,
        )
        for row in rows
    ]


def list_tasks(
    db: Session, farm: Farm, block_id: uuid.UUID | None, worker_id: uuid.UUID | None
) -> TaskListOut:
    stmt = select(FarmTask).where(FarmTask.farm_id == farm.id)
    if block_id is not None:
        stmt = stmt.where(FarmTask.block_id == block_id)
    if worker_id is not None:
        stmt = stmt.where(FarmTask.worker_id == worker_id)
    rows = list(
        db.scalars(
            stmt.order_by(FarmTask.due_on.asc().nulls_last(), FarmTask.created_at, FarmTask.id)
        ).all()
    )
    return TaskListOut(tasks=_outs(db, farm, rows))


def create_task(db: Session, farm: Farm, user: AppUser, body: TaskIn) -> TaskOut:
    _check_refs(db, farm, body.block_id, body.worker_id)
    row = FarmTask(
        farm_id=farm.id,
        title=_title(body.title),
        notes=(body.notes or "").strip() or None,
        block_id=body.block_id,
        worker_id=body.worker_id,
        due_on=body.due_on,
        status=body.status,
        done_at=datetime.now(UTC) if body.status == "done" else None,
        created_by=user.id,
        done_by_worker_id=doneby.resolve(db, farm.id, user, body.done_by_worker_id)
        if body.status == "done"
        else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _outs(db, farm, [row])[0]


def _task_or_404(db: Session, farm: Farm, task_id: uuid.UUID) -> FarmTask:
    row = db.get(FarmTask, task_id)
    if row is None or row.farm_id != farm.id:
        raise AppError("task.not_found", 404)
    return row


def update_task(
    db: Session, farm: Farm, task_id: uuid.UUID, body: TaskPatch, if_match: str | None
) -> TaskOut:
    row = _task_or_404(db, farm, task_id)
    _require_if_match(row.version, if_match)
    if "block_id" in body.model_fields_set or "worker_id" in body.model_fields_set:
        _check_refs(db, farm, body.block_id, body.worker_id)
    changed = False
    for field in _FIELDS:
        if field not in body.model_fields_set:
            continue
        value = getattr(body, field)
        if field == "title":
            value = _title(value)
        elif field == "notes":
            value = (value or "").strip() or None
        elif field == "status" and value is None:
            continue
        if getattr(row, field) != value:
            setattr(row, field, value)
            changed = True
            if field == "status":
                row.done_at = datetime.now(UTC) if value == "done" else None
    if "done_by_worker_id" in body.model_fields_set:
        chosen = doneby.resolve(db, farm.id, None, body.done_by_worker_id)
        if row.done_by_worker_id != chosen:
            row.done_by_worker_id = chosen
            changed = True
    if changed:
        row.version += 1
        row.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(row)
    return _outs(db, farm, [row])[0]


def delete_task(db: Session, farm: Farm, task_id: uuid.UUID, if_match: str | None) -> None:
    row = _task_or_404(db, farm, task_id)
    _require_if_match(row.version, if_match)
    db.delete(row)
    db.commit()
