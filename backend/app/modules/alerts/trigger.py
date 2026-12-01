"""Run alert evaluations after a save commits, never inside it.

``schedule_evaluation`` records a farm on the caller's session. When that session
commits, each recorded farm is evaluated in its own session and transaction; any
exception is logged with the farm and trigger and swallowed, so the save's
response is unaffected. A rollback drops what was recorded.

This module imports nothing from the alerts service at load time, so operations
and inputs can use it without an import cycle.
"""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.db import SessionLocal

logger = logging.getLogger(__name__)

_PENDING = "alerts.pending"
_LISTENING = "alerts.listening"


def schedule_evaluation(db: Session, farm_id: uuid.UUID, trigger: str) -> None:
    """Evaluate ``farm_id``'s alerts after ``db`` commits (once per farm per commit)."""
    if not db.in_transaction():
        # Saves always have one open; begin one otherwise so a rollback clears what is pending.
        db.begin()
    pending: dict[uuid.UUID, set[str]] = db.info.setdefault(_PENDING, {})
    pending.setdefault(farm_id, set()).add(trigger)
    if not db.info.get(_LISTENING):
        event.listen(db, "after_commit", _after_commit)
        event.listen(db, "after_soft_rollback", _after_rollback)
        db.info[_LISTENING] = True


def _after_rollback(session: Session, _previous: object) -> None:
    session.info.pop(_PENDING, None)


def _after_commit(session: Session) -> None:
    pending: dict[uuid.UUID, set[str]] = session.info.pop(_PENDING, {}) or {}
    for farm_id, triggers in pending.items():
        run_evaluation(farm_id, ",".join(sorted(triggers)))


def run_evaluation(farm_id: uuid.UUID, trigger: str) -> bool:
    """Evaluate one farm in a fresh session; log and swallow any failure. True when it ran."""
    from app.modules.alerts import service  # late import: the service imports operations

    db = SessionLocal()
    try:
        from app.modules.farms.models import Farm

        farm = db.get(Farm, farm_id)
        if farm is None:
            return False
        service.evaluate_farm(db, farm)
        db.commit()
        return True
    except Exception:
        db.rollback()
        logger.exception("alert evaluation failed (farm_id=%s, trigger=%s)", farm_id, trigger)
        return False
    finally:
        db.close()
