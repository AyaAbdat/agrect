from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.core.doneby import DoneByOut
from app.modules.captures.models import CaptureCategory, CaptureKind, CaptureReviewStatus
from app.modules.operations.schemas import ApiModel


class CapturePatch(BaseModel):
    """Fields left out are unchanged; null clears an optional field."""

    caption: str | None = None
    category: CaptureCategory | None = None
    block_id: uuid.UUID | None = None
    row: str | None = None
    position: str | None = None
    review_status: Literal["reviewed"] | None = None


class CaptureOut(ApiModel):
    id: uuid.UUID
    block_id: uuid.UUID | None
    row: str | None
    position: str | None
    lat: Decimal | None
    lon: Decimal | None
    accuracy_m: Decimal | None
    category: CaptureCategory
    kind: CaptureKind
    caption: str | None
    review_status: CaptureReviewStatus
    has_file: bool
    mime: str | None
    bytes: int | None
    sha256: str | None
    created_by: uuid.UUID
    created_at: datetime
    reviewed_at: datetime | None
    reviewed_by: uuid.UUID | None
    version: int
    done_by: DoneByOut | None = None


class CaptureListOut(ApiModel):
    captures: list[CaptureOut]
