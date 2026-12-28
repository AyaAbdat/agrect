import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.operations.schemas import ApiModel

Template = Literal["pivot_costs", "irrigation_log", "attendance", "stock"]
Format = Literal["pdf", "xlsx", "docx"]
Language = Literal["fr", "ar", "en"]


class ExportIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    template: Template
    format: Format
    language: Language
    date_from: date = Field(alias="from")
    date_to: date = Field(alias="to")
    # Empty: every block or person the reader may see.
    block_ids: list[uuid.UUID] = Field(default_factory=list, max_length=500)
    worker_ids: list[uuid.UUID] = Field(default_factory=list, max_length=500)
    # The name the person typed; the extension always follows the format.
    file_name: str | None = Field(default=None, max_length=200)


class ExportShareIn(ExportIn):
    # Files that leave the app hold amounts only when their maker says so.
    include_amounts: bool = False


class ExportEmailIn(ExportShareIn):
    email_to: str = Field(max_length=320)
    subject: str = Field(max_length=200)


class PrintColumnOut(ApiModel):
    label: str
    numeric: bool


class PrintTableOut(ApiModel):
    title: str
    columns: list[PrintColumnOut]
    rows: list[list[str]]
    total: list[str] | None
    empty: str


class PrintOut(ApiModel):
    """The report for the printable page ("Save as PDF"), already written in its language."""

    file_name: str
    farm_name: str
    title: str
    period: str
    scope: str
    tables: list[PrintTableOut]
    notes: list[str]


class ExportLinkOut(ApiModel):
    url: str
    file_name: str
    expires_at: datetime


class ExportLinkRowOut(ApiModel):
    """One line of the owner's log of links; the link itself cannot be shown again."""

    id: uuid.UUID
    file_name: str
    created_by_name: str
    created_at: datetime
    expires_at: datetime
    include_amounts: bool
    status: Literal["active", "expired", "revoked"]
    revoked_at: datetime | None
    revoked_by_name: str | None
    version: int


class ExportLinksOut(ApiModel):
    links: list[ExportLinkRowOut]


class ExportEmailOut(ApiModel):
    # False: the mail service is not set up or refused the message.
    sent: bool
    file_name: str
