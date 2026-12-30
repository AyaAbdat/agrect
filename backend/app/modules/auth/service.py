"""The signed-in user's profile and display units (D-101)."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.auth.models import AppUser
from app.modules.auth.schemas import (
    DEFAULT_STRIP_VALUES,
    DEFAULT_TODAY_VALUES,
    WEATHER_VALUES_MAX,
    FarmSummary,
    HumidityDeficitUnit,
    Language,
    LightUnit,
    MeOut,
    MePatch,
    UnitsOut,
    WeatherValue,
    WeatherValuesOut,
)
from app.modules.farms.models import Farm
from app.modules.labour.models import Worker

NAME_MAX = 200
# E.164: "+", a country code that does not start with 0, at most 15 digits in all.
_E164 = re.compile(r"^\+[1-9]\d{1,14}$")


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    token = if_match.strip()
    if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
        token = token[1:-1]
    try:
        presented = int(token)
    except ValueError:
        raise AppError("conflict.version", 409) from None
    if presented != version:
        raise AppError("conflict.version", 409)


def me_out(db: Session, user: AppUser) -> MeOut:
    owned = db.scalars(
        select(Farm).where(Farm.owner_user_id == user.id).order_by(Farm.name, Farm.id)
    ).all()
    member = db.scalars(
        select(Farm)
        .join(Worker, Worker.farm_id == Farm.id)
        .where(Worker.user_id == user.id, Worker.status == "active", Worker.active.is_(True))
        .order_by(Farm.name, Farm.id)
    ).all()
    summaries = [
        FarmSummary(
            id=farm.id,
            name=farm.name,
            access="owner",
            suspended=farm.suspended_at is not None,
            has_logo=farm.logo_path is not None,
        )
        for farm in owned
    ] + [
        FarmSummary(
            id=farm.id,
            name=farm.name,
            access="member",
            suspended=farm.suspended_at is not None,
            has_logo=farm.logo_path is not None,
        )
        for farm in member
        if farm.owner_user_id != user.id
    ]
    role = "admin" if user.is_admin else ("owner" if owned or not member else "staff")
    return MeOut(
        id=user.id,
        email=user.email,
        name=user.name,
        phone=user.phone,
        language=Language(user.language),
        units=UnitsOut(
            light=LightUnit(user.light_unit),
            humidity_deficit=HumidityDeficitUnit(user.humidity_deficit_unit),
        ),
        weather_values=_weather_values_out(user),
        version=user.version,
        role=role,
        has_photo=user.photo_path is not None,
        farms=summaries,
    )


def _weather_values_out(user: AppUser) -> WeatherValuesOut:
    saved = user.weather_values or {}
    return WeatherValuesOut(
        today=[WeatherValue(v) for v in saved.get("today", DEFAULT_TODAY_VALUES)],
        strip=[WeatherValue(v) for v in saved.get("strip", DEFAULT_STRIP_VALUES)],
    )


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def update_me(db: Session, user: AppUser, body: MePatch, if_match: str | None) -> MeOut:
    _require_if_match(user.version, if_match)
    sent = body.model_fields_set
    errors: dict[str, str] = {}
    name = _clean(body.name)
    if "name" in sent and name is not None and len(name) > NAME_MAX:
        errors["name"] = "me.name_too_long"
    phone = _clean(body.phone)
    if "phone" in sent and phone is not None and not _E164.match(phone):
        errors["phone"] = "me.phone_invalid"
    picked = body.weather_values if "weather_values" in sent else None
    if picked is not None:
        for place in ("today", "strip"):
            values = getattr(picked, place)
            if values is None:
                continue
            if not 1 <= len(values) <= WEATHER_VALUES_MAX or len(set(values)) != len(values):
                errors[f"weather_values.{place}"] = "me.weather_values_invalid"
    if errors:
        raise AppError("validation_error", 422, errors)
    if picked is not None:
        merged = dict(user.weather_values or {})
        for place in ("today", "strip"):
            values = getattr(picked, place)
            if values is not None:
                merged[place] = [value.value for value in values]
        user.weather_values = merged
    if "name" in sent:
        user.name = name
    if "phone" in sent:
        user.phone = phone
    if "language" in sent and body.language is not None:
        user.language = body.language.value
    if "units" in sent and body.units is not None:
        if body.units.light is not None:
            user.light_unit = body.units.light.value
        if body.units.humidity_deficit is not None:
            user.humidity_deficit_unit = body.units.humidity_deficit.value
    user.version += 1
    db.commit()
    db.refresh(user)
    return me_out(db, user)
