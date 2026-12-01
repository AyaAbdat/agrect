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
    role: Literal["owner"] = "owner"
    units: UnitsOut
    version: int
    farms: list[FarmSummary]


class MePatch(BaseModel):
    """Fields left out are unchanged. Email and role are read-only and ignored."""

    name: str | None = None
    phone: str | None = None
    language: Language | None = None
    units: UnitsPatch | None = None
