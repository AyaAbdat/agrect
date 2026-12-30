import enum
import uuid
from typing import Literal

from pydantic import BaseModel


class LoginIn(BaseModel):
    email: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in_s: int


class FarmSummary(BaseModel):
    id: uuid.UUID
    name: str
    # owner: the user's own farm; member: a farm they were invited to (D-123).
    access: Literal["owner", "member"] = "owner"
    suspended: bool = False
    has_logo: bool = False


class Language(enum.StrEnum):
    fr = "fr"
    ar = "ar"
    en = "en"


class LightUnit(enum.StrEnum):
    j_cm2 = "j_cm2"
    mol_m2_par = "mol_m2_par"


class HumidityDeficitUnit(enum.StrEnum):
    g_m3 = "g_m3"
    g_kg = "g_kg"


class UnitsOut(BaseModel):
    light: LightUnit
    humidity_deficit: HumidityDeficitUnit


class WeatherValue(enum.StrEnum):
    """Values a person can pick for the Today weather card and the top bar (D-141)."""

    temp = "temp"
    rh = "rh"
    wind = "wind"
    rain = "rain"
    et0 = "et0"
    vpd = "vpd"
    radiation = "radiation"
    dewpoint = "dewpoint"
    frost_h = "frost_h"
    rad_sum = "rad_sum"  # today's radiation total, offered on desktop


WEATHER_VALUES_MAX = 5
DEFAULT_TODAY_VALUES = ["temp", "rh", "wind", "rain", "et0"]
DEFAULT_STRIP_VALUES = ["temp", "rh", "wind", "radiation", "rad_sum"]


class WeatherValuesOut(BaseModel):
    today: list[WeatherValue]
    strip: list[WeatherValue]


class WeatherValuesPatch(BaseModel):
    today: list[WeatherValue] | None = None
    strip: list[WeatherValue] | None = None


class UnitsPatch(BaseModel):
    light: LightUnit | None = None
    humidity_deficit: HumidityDeficitUnit | None = None


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    name: str | None
    phone: str | None
    language: Language
    # owner: has a farm of their own; staff: only invited farms; admin: the Agrect admin account.
    role: Literal["owner", "staff", "admin"] = "owner"
    has_photo: bool = False
    units: UnitsOut
    weather_values: WeatherValuesOut | None = None
    version: int
    farms: list[FarmSummary]


class MePatch(BaseModel):
    """Fields left out are unchanged. Email and role are read-only and ignored."""

    name: str | None = None
    phone: str | None = None
    language: Language | None = None
    units: UnitsPatch | None = None
    weather_values: WeatherValuesPatch | None = None
