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
    version: int
    farms: list[FarmSummary]


class MePatch(BaseModel):
    """Fields left out are unchanged. Email and role are read-only and ignored."""

    name: str | None = None
    phone: str | None = None
    language: Language | None = None
    units: UnitsPatch | None = None
