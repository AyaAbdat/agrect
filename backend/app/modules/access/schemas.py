from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.labour.models import WorkerRole
from app.modules.labour.schemas import WorkerOut
from app.modules.operations.schemas import ApiModel


class AccessIn(BaseModel):
    job: WorkerRole
    parts: list[str] = Field(default_factory=list)
    all_blocks: bool = True
    block_ids: list[uuid.UUID] = Field(default_factory=list)
    can_add: bool = False
    actions: list[str] = Field(default_factory=list)
    money: list[str] = Field(default_factory=list)


class InviteIn(AccessIn):
    first_name: str = Field(max_length=100)
    last_name: str = Field(default="", max_length=100)
    email: str = Field(max_length=320)
    language: Literal["fr", "ar", "en"] | None = None


class InviteOut(ApiModel):
    person: WorkerOut
    email_sent: bool
    invite_url: str
    expires_at: datetime


class MyAccessOut(ApiModel):
    kind: Literal["owner", "admin", "member"]
    worker_id: uuid.UUID | None
    parts: list[str]
    all_blocks: bool
    block_ids: list[uuid.UUID]
    can_add: bool
    actions: list[str]
    money: list[str]
    read_only: bool


class InvitePublicOut(ApiModel):
    farm_id: uuid.UUID
    farm_name: str
    first_name: str | None
    last_name: str | None
    email: str
    job: WorkerRole
    parts: list[str]
    can_add: bool
    expires_at: datetime
    account_exists: bool


class AcceptIn(BaseModel):
    first_name: str = Field(max_length=100)
    last_name: str = Field(default="", max_length=100)
    password: str = Field(max_length=200)


class PasswordIn(BaseModel):
    password: str = Field(max_length=200)


class ClientOwnerOut(ApiModel):
    id: uuid.UUID
    email: str
    name: str | None


class ClientOut(ApiModel):
    farm_id: uuid.UUID
    farm_name: str
    workspaces: Literal["farm", "greenhouse", "both"]
    # suspended, setup_not_finished (no location or no block), no_sign_in (14 days), active
    status: Literal["suspended", "setup_not_finished", "no_sign_in", "active"]
    last_sign_in_at: datetime | None
    owner: ClientOwnerOut
    blocks: int
    people: int
    logins: int
    suspended: bool
    has_logo: bool
    created_at: datetime


class ClientListOut(ApiModel):
    clients: list[ClientOut]


class ClientIn(BaseModel):
    farm_name: str = Field(max_length=255)
    owner_name: str = Field(max_length=200)
    owner_email: str = Field(max_length=320)
    owner_phone: str | None = Field(default=None, max_length=16)
    workspaces: Literal["farm", "greenhouse", "both"] = "farm"
    language: Literal["fr", "ar", "en"] = "fr"


class ClientCreatedOut(ApiModel):
    client: ClientOut
    email_sent: bool
    set_password_url: str


class ResetOut(ApiModel):
    email_sent: bool
    reset_url: str
    expires_at: datetime
