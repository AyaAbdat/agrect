""" "Done by" on every record (D-125).

Each record keeps who entered it (the signed-in user, already stored per table) and who did
the work (`done_by_worker_id`, any person of the farm, staff without the app included). The
person defaults to the signed-in user's own person row on that farm; the owner has none, so
for the owner it stays null and "done by" is the owner. When the two differ both names show:
"Ali · entered by Mohammed".
"""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError


class DoneByOut(BaseModel):
    worker_id: uuid.UUID | None
    name: str | None
    entered_by_name: str | None
    differs: bool


def _user_name(user: Any) -> str | None:
    if user is None:
        return None
    return user.name or user.email


def resolve(
    db: Session, farm_id: uuid.UUID, user: Any, worker_id: uuid.UUID | None
) -> uuid.UUID | None:
    """The stored done_by_worker_id: the chosen person (checked) or the user's own person."""
    from app.modules.labour.models import Worker

    if worker_id is not None:
        row = db.get(Worker, worker_id)
        if row is None or row.farm_id != farm_id or row.status == "removed":
            raise AppError("validation_error", 422, {"done_by_worker_id": "done_by.unknown"})
        return row.id
    if user is None:
        return None
    return db.scalar(
        select(Worker.id).where(
            Worker.farm_id == farm_id, Worker.user_id == user.id, Worker.status == "active"
        )
    )


def out(db: Session, worker_id: uuid.UUID | None, entered_by: uuid.UUID | None) -> DoneByOut:
    from app.modules.auth.models import AppUser
    from app.modules.labour.models import Worker

    entered = db.get(AppUser, entered_by) if entered_by is not None else None
    entered_name = _user_name(entered)
    if worker_id is None:
        return DoneByOut(
            worker_id=None, name=entered_name, entered_by_name=entered_name, differs=False
        )
    worker = db.get(Worker, worker_id)
    name = worker.name if worker is not None else None
    same = worker is not None and entered is not None and worker.user_id == entered.id
    return DoneByOut(
        worker_id=worker_id,
        name=name,
        entered_by_name=entered_name,
        differs=not same and entered_name is not None,
    )


def out_row(row: Any, entered_by: uuid.UUID | None) -> DoneByOut:
    """`out` for an ORM row, using the row's own session."""
    from sqlalchemy.orm import object_session

    session = object_session(row)
    if session is None:
        return DoneByOut(
            worker_id=row.done_by_worker_id, name=None, entered_by_name=None, differs=False
        )
    return out(session, row.done_by_worker_id, entered_by)
