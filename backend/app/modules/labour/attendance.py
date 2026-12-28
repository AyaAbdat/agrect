"""The daily attendance sheet (D-136): one row per person, workday times, monthly totals.

A sheet keeps the workday times it was filled with, and each row the job and wage of its day,
so changing a setting, a job or a rate later leaves past days as they were (D-131).
"""

from __future__ import annotations

import calendar
import uuid
from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import access
from app.core.errors import AppError
from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.inputs.calc import line_cost
from app.modules.inputs.rates import RateBook, load_rate_book
from app.modules.labour import calc
from app.modules.labour.models import AT_WORK, Attendance, AttendanceDay, Worker
from app.modules.labour.schemas import (
    AttendanceDayOut,
    AttendanceItemIn,
    AttendanceItemOut,
    AttendancePersonOut,
    AttendancePut,
    AttendanceSummaryOut,
    AttendanceSummaryRowOut,
    AttendanceTodayOut,
    PersonAttendanceOut,
    WorkdayIn,
    WorkdayOut,
    WorkdayTimes,
)
from app.modules.registry.models import RecordVersion

_DAY_ENTITY = "attendance_day"
_WORKDAY_ENTITY = "workday"
_WORKDAY = ("workday_start", "workday_end", "late_after")
_ROW_FIELDS = ("status", "arrival_time", "departure_time", "hours", "note")


def _now() -> datetime:
    return datetime.now(UTC)


def _local_now(farm: Farm) -> datetime:
    return _now().astimezone(ZoneInfo(farm.timezone))


def _hhmm(value: time | None) -> str | None:
    return None if value is None else value.strftime("%H:%M")


def _plain(value: Any) -> Any:
    """A JSON value for the history."""
    if isinstance(value, time):
        return _hhmm(value)
    return format(value, "f") if isinstance(value, Decimal) else value


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    if if_match.strip().strip('"') != str(version):
        raise AppError("conflict.version", 409)


def _user_name(db: Session, user_id: uuid.UUID | None) -> str | None:
    user = None if user_id is None else db.get(AppUser, user_id)
    return None if user is None else (user.name or user.email)


def _record(
    db: Session,
    user: AppUser,
    farm_id: uuid.UUID,
    entity: tuple[str, uuid.UUID],
    version: int,
    diff: dict[str, list[Any]],
) -> None:
    db.add(
        RecordVersion(
            farm_id=farm_id,
            entity_type=entity[0],
            entity_id=entity[1],
            version=version,
            changed_fields=list(diff),
            diff=diff,
            user_id=user.id,
            changed_at=_now(),
        )
    )


# --- workday times -----------------------------------------------------------


def read_workday(farm: Farm) -> WorkdayOut:
    return WorkdayOut(
        workday_start=_hhmm(farm.workday_start),
        workday_end=_hhmm(farm.workday_end),
        late_after=_hhmm(farm.late_after),
        version=farm.version,
    )


def put_workday(
    db: Session, farm: Farm, user: AppUser, body: WorkdayIn, if_match: str | None
) -> WorkdayOut:
    _require_if_match(farm.version, if_match)
    start, end, late = body.workday_start, body.workday_end, body.late_after
    errors: dict[str, str] = {}
    if start is not None and end is not None and end <= start:
        errors["workday_end"] = "workday.end_before_start"
    if late is not None and (
        (start is not None and late < start) or (end is not None and late >= end)
    ):
        errors["late_after"] = "workday.late_outside_workday"
    if errors:
        raise AppError("validation_error", 422, errors)
    diff: dict[str, list[Any]] = {}
    for field in _WORKDAY:
        old, new = getattr(farm, field), getattr(body, field)
        if old != new:
            diff[field] = [_hhmm(old), _hhmm(new)]
            setattr(farm, field, new)
    if diff:
        farm.version += 1
        farm.updated_at = _now()
        _record(db, user, farm.id, (_WORKDAY_ENTITY, farm.id), farm.version, diff)
        db.commit()
        db.refresh(farm)
    return read_workday(farm)


# --- the day's sheet ---------------------------------------------------------


def _active_people(db: Session, farm: Farm) -> list[Worker]:
    """Everyone on the sheet: active people, staff without the app included."""
    return list(
        db.scalars(
            select(Worker)
            .where(Worker.farm_id == farm.id, Worker.active.is_(True), Worker.status != "removed")
            .order_by(Worker.name, Worker.id)
        )
    )


def _day(db: Session, farm: Farm, on: date) -> AttendanceDay | None:
    return db.scalar(
        select(AttendanceDay).where(AttendanceDay.farm_id == farm.id, AttendanceDay.date == on)
    )


def _worked(row: Attendance) -> Decimal | None:
    """Hours of the day: from the times, else the total typed before the times existed."""
    if row.status not in AT_WORK:
        return None
    timed = calc.hours_worked(row.arrival_time, row.departure_time)
    return row.hours if timed is None else timed


def _item(row: Attendance, name: str, day: AttendanceDay | None) -> AttendanceItemOut:
    timed = calc.hours_worked(row.arrival_time, row.departure_time)
    full_day = row.status == "present" and day is not None
    return AttendanceItemOut(
        worker_id=row.worker_id,
        worker_name=name,
        date=row.date,
        status=row.status,
        present=row.status in AT_WORK,
        arrival_time=_hhmm(row.arrival_time),
        departure_time=_hhmm(row.departure_time),
        hours=_worked(row),
        source="entered" if timed is None else "calculated",
        late=calc.is_late(row.arrival_time, day.late_after) if full_day and day else None,
        left_early=(
            calc.left_early(row.departure_time, day.workday_end) if full_day and day else None
        ),
        note=row.note,
    )


def get_attendance(db: Session, farm: Farm, on: date) -> AttendanceDayOut:
    day = _day(db, farm, on)
    rows = db.execute(
        select(Attendance, Worker.name)
        .join(Worker, Worker.id == Attendance.worker_id)
        .where(Attendance.farm_id == farm.id, Attendance.date == on)
        .order_by(Worker.name, Worker.id)
    ).all()
    times: Farm | AttendanceDay = farm if day is None else day
    return AttendanceDayOut(
        date=on,
        items=[_item(row, name, day) for row, name in rows],
        people=[
            AttendancePersonOut(
                worker_id=person.id,
                worker_name=person.name,
                role=person.role,
                has_app=person.status == "active",
            )
            for person in _active_people(db, farm)
        ],
        workday=WorkdayTimes(**{field: _hhmm(getattr(times, field)) for field in _WORKDAY}),
        filled_by_name=None if day is None else _user_name(db, day.filled_by),
        filled_at=None if day is None else day.filled_at,
        edited_by_name=None if day is None else _user_name(db, day.edited_by),
        edited_at=None if day is None else day.edited_at,
        version=None if day is None else day.version,
    )


def _checked(index: int, item: AttendanceItemIn, errors: dict[str, str]) -> str | None:
    """The row's status; problems go into errors as items.N.<field>."""
    at = f"items.{index}"
    status = item.status
    if status is None:
        if item.present is None:
            errors[f"{at}.status"] = "attendance.status_required"
            return None
        status = "present" if item.present else "absent"
    if item.hours is not None and not 0 <= item.hours <= 24:
        errors[f"{at}.hours"] = "labour.hours_invalid"
    if status not in AT_WORK:
        for field in ("arrival_time", "departure_time"):
            if getattr(item, field) is not None:
                errors[f"{at}.{field}"] = "attendance.times_only_at_work"
        return status
    try:
        calc.hours_worked(item.arrival_time, item.departure_time)
    except calc.CalcInputError as error:
        errors[f"{at}.{error.field}"] = error.code
    return status


def _apply(
    db: Session, farm: Farm, book: RateBook, on: date, item: AttendanceItemIn, status: str
) -> dict[str, list[Any]]:
    """Write one row; return what changed as {<worker id>.<field>: [old, new]}."""
    row = db.get(Attendance, (item.worker_id, on))
    before = {field: None if row is None else getattr(row, field) for field in _ROW_FIELDS}
    if row is None:
        row = Attendance(worker_id=item.worker_id, date=on, farm_id=farm.id)
        db.add(row)
    row.status = status
    row.arrival_time = item.arrival_time
    row.departure_time = item.departure_time
    row.note = (item.note or "").strip() or None
    if "hours" in item.model_fields_set:
        row.hours = item.hours
    if status in AT_WORK:
        # The job and wage of the day are taken once and kept (D-131).
        row.role = row.role or book.role(item.worker_id)
        if row.wage_dzd_per_h is None:
            row.wage_dzd_per_h = book.wage(item.worker_id, on, row.role)
    else:
        row.role = row.wage_dzd_per_h = None
    return {
        f"{item.worker_id}.{field}": [_plain(before[field]), _plain(getattr(row, field))]
        for field in _ROW_FIELDS
        if before[field] != getattr(row, field)
    }


def put_attendance(
    db: Session, farm: Farm, user: AppUser, body: AttendancePut, if_match: str | None = None
) -> AttendanceDayOut:
    """Save the day's sheet. People left out keep what they had."""
    if body.date > _local_now(farm).date():
        raise AppError("validation_error", 422, {"date": "attendance.date_in_future"})
    if not body.items:
        raise AppError("validation_error", 422, {"items": "attendance.items_required"})
    ids = [item.worker_id for item in body.items]
    if len(set(ids)) != len(ids):
        raise AppError("validation_error", 422, {"items": "attendance.person_twice"})
    known = set(db.scalars(select(Worker.id).where(Worker.farm_id == farm.id, Worker.id.in_(ids))))
    if set(ids) != known:
        raise AppError("validation_error", 422, {"items": "labour.worker_not_in_farm"})
    errors: dict[str, str] = {}
    statuses = [_checked(index, item, errors) for index, item in enumerate(body.items)]
    if errors:
        raise AppError("validation_error", 422, errors)

    day = _day(db, farm, body.date)
    is_new = day is None
    if day is None:
        day = AttendanceDay(
            id=uuid.uuid4(),
            farm_id=farm.id,
            date=body.date,
            filled_by=user.id,
            filled_at=_now(),
            version=1,
        )
        db.add(day)
    else:
        _require_if_match(day.version, if_match)
    book = load_rate_book(db, farm)
    diff: dict[str, list[Any]] = {}
    for item, status in zip(body.items, statuses, strict=True):
        if status is not None:
            diff.update(_apply(db, farm, book, body.date, item, status))
    if is_new or diff:
        # Times set in the settings after the day was filled complete it, never replace it.
        for field in _WORKDAY:
            if getattr(day, field) is None:
                setattr(day, field, getattr(farm, field))
        if not is_new:
            day.version += 1
            day.edited_by, day.edited_at = user.id, _now()
        _record(db, user, farm.id, (_DAY_ENTITY, day.id), day.version, diff)
    try:
        db.commit()
    except IntegrityError:
        # Someone else saved the first sheet of this day in the same moment.
        db.rollback()
        raise AppError("conflict.version", 409) from None
    return get_attendance(db, farm, body.date)


def attendance_today(db: Session, farm: Farm) -> AttendanceTodayOut:
    """Whether to remind this person that today's sheet is not filled (after workday_start)."""
    now = _local_now(farm)
    who = access.current_access()
    may_fill = who is None or who.is_owner or "set_attendance" in who.actions
    due = (
        may_fill
        and farm.workday_start is not None
        and now.time().replace(tzinfo=None) >= farm.workday_start
        and _day(db, farm, now.date()) is None
        and len(_active_people(db, farm)) > 0
    )
    return AttendanceTodayOut(date=now.date(), due=due)


# --- totals ------------------------------------------------------------------


def _totals(rows: list[tuple[Attendance, AttendanceDay | None]], count_labour: bool) -> dict:
    """Days per status, hours and, when labour is counted, their cost at the stored wages."""
    days = {status: 0 for status in ("present", "half_day", "leave", "absent")}
    late = early = without_hours = without_wage = 0
    hours = cost = Decimal(0)
    priced = False
    for row, day in rows:
        days[row.status] += 1
        if row.status == "present" and day is not None:
            late += calc.is_late(row.arrival_time, day.late_after) is True
            early += calc.left_early(row.departure_time, day.workday_end) is True
        if row.status not in AT_WORK:
            continue
        worked = _worked(row)
        if worked is None:
            without_hours += 1
            continue
        hours += worked
        if row.wage_dzd_per_h is None:
            without_wage += 1
        else:
            cost += line_cost(worked, row.wage_dzd_per_h)
            priced = True
    return {
        "days_present": days["present"],
        "half_days": days["half_day"],
        "leave_days": days["leave"],
        "absent_days": days["absent"],
        "late_days": late,
        "early_days": early,
        "hours": hours,
        "days_without_hours": without_hours,
        "labour_dzd": cost if count_labour and priced else None,
        "days_without_wage": without_wage if count_labour else 0,
    }


def _rows(
    db: Session, farm: Farm, date_from: date, date_to: date, worker_id: uuid.UUID | None = None
) -> list[tuple[Attendance, AttendanceDay | None]]:
    stmt = (
        select(Attendance, AttendanceDay)
        .outerjoin(
            AttendanceDay,
            (AttendanceDay.farm_id == Attendance.farm_id) & (AttendanceDay.date == Attendance.date),
        )
        .where(
            Attendance.farm_id == farm.id,
            Attendance.date >= date_from,
            Attendance.date <= date_to,
        )
        .order_by(Attendance.date)
    )
    if worker_id is not None:
        stmt = stmt.where(Attendance.worker_id == worker_id)
    return [(row, day) for row, day in db.execute(stmt).all()]


def attendance_summary(
    db: Session, farm: Farm, date_from: date, date_to: date
) -> AttendanceSummaryOut:
    if date_to < date_from:
        raise AppError("validation_error", 422, {"to": "labour.range_invalid"})
    by_worker: dict[uuid.UUID, list[tuple[Attendance, AttendanceDay | None]]] = {}
    for row, day in _rows(db, farm, date_from, date_to):
        by_worker.setdefault(row.worker_id, []).append((row, day))
    people = db.scalars(
        select(Worker).where(Worker.farm_id == farm.id).order_by(Worker.name, Worker.id)
    ).all()
    return AttendanceSummaryOut(
        date_from=date_from,
        date_to=date_to,
        labour_counted=farm.count_labour,
        workers=[
            AttendanceSummaryRowOut(
                worker_id=person.id,
                worker_name=person.name,
                **_totals(by_worker.get(person.id, []), farm.count_labour),
            )
            for person in people
            # Someone who left stays in the months they worked.
            if person.id in by_worker or (person.active and person.status != "removed")
        ],
    )


def attendance_days(
    db: Session, farm: Farm, date_from: date, date_to: date
) -> list[AttendanceItemOut]:
    """Every saved row of the period, by day then name (exports)."""
    workers = select(Worker.id, Worker.name).where(Worker.farm_id == farm.id)
    names = {row.id: row.name for row in db.execute(workers)}
    items = [
        _item(row, names[row.worker_id], day) for row, day in _rows(db, farm, date_from, date_to)
    ]
    return sorted(items, key=lambda item: (item.date, item.worker_name))


def person_attendance(
    db: Session, farm: Farm, worker_id: uuid.UUID, month: str | None
) -> PersonAttendanceOut:
    """One person's month (default: the farm's current one): the days and their totals."""
    person = db.get(Worker, worker_id)
    if person is None or person.farm_id != farm.id:
        raise AppError("worker.not_found", 404)
    first = _local_now(farm).date().replace(day=1)
    if month is not None:
        first = date(int(month[:4]), int(month[5:]), 1)
    last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
    rows = _rows(db, farm, first, last, person.id)
    return PersonAttendanceOut(
        month=first.strftime("%Y-%m"),
        labour_counted=farm.count_labour,
        totals=AttendanceSummaryRowOut(
            worker_id=person.id, worker_name=person.name, **_totals(rows, farm.count_labour)
        ),
        days=[_item(row, person.name, day) for row, day in rows],
    )


def fill_missing_wages(db: Session, farm: Farm, book: RateBook) -> None:
    """After a wage was added: days at work that had none (D-131)."""
    for row in db.scalars(
        select(Attendance).where(
            Attendance.farm_id == farm.id,
            Attendance.status.in_(AT_WORK),
            Attendance.wage_dzd_per_h.is_(None),
        )
    ):
        row.role = row.role or book.role(row.worker_id)
        row.wage_dzd_per_h = book.wage(row.worker_id, row.date, row.role)
