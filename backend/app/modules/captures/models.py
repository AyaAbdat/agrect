import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class CaptureCategory(enum.StrEnum):
    pests_disease = "pests_disease"
    crop = "crop"
    irrigation = "irrigation"
    weather = "weather"
    equipment = "equipment"
    labour = "labour"
    harvest = "harvest"
    # D-128: only on a pivot block with a linked genset; raises an alert.
    genset_problem = "genset_problem"


class CaptureKind(enum.StrEnum):
    photo = "photo"
    voice = "voice"
    text = "text"


class CaptureReviewStatus(enum.StrEnum):
    pending = "pending"
    reviewed = "reviewed"


def _pg_enum(enum_cls: type[enum.StrEnum], name: str) -> Enum:
    return Enum(
        enum_cls,
        name=name,
        native_enum=True,
        values_callable=lambda choices: [choice.value for choice in choices],
    )


class Capture(Base):
    """A journal note from the field: a photo, a voice note or a text (D-098)."""

    __tablename__ = "capture"
    __table_args__ = (
        CheckConstraint(
            "(lat IS NULL) = (lon IS NULL) AND (accuracy_m IS NULL OR lat IS NOT NULL)",
            name="ck_capture_location",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # D-125: the person who did the work (null: the user who entered it).
    done_by_worker_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("worker.id", ondelete="SET NULL"), nullable=True, index=True
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farm.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # SET NULL: deleting a block keeps the note (and its file) on the farm.
    block_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("block.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    row: Mapped[str | None] = mapped_column(Text, nullable=True)
    position: Mapped[str | None] = mapped_column(Text, nullable=True)
    # D-135: only when the person taps "Add my location" (WGS84). The accuracy is the
    # device's own figure; null when the point was placed by hand on the map.
    lat: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    lon: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    accuracy_m: Mapped[Decimal | None] = mapped_column(Numeric(10, 1), nullable=True)
    category: Mapped[CaptureCategory] = mapped_column(
        _pg_enum(CaptureCategory, "capture_category"), nullable=False
    )
    kind: Mapped[CaptureKind] = mapped_column(_pg_enum(CaptureKind, "capture_kind"), nullable=False)
    # The body of a text note; an optional caption for a photo or voice note.
    caption: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_status: Mapped[CaptureReviewStatus] = mapped_column(
        _pg_enum(CaptureReviewStatus, "capture_review_status"), nullable=False
    )
    # Relative to settings.media_dir: "<farm_id>/<uuid>.<ext>", server-generated.
    file_path: Mapped[str | None] = mapped_column(String(200), nullable=True)
    mime: Mapped[str | None] = mapped_column(String(100), nullable=True)
    bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id"), nullable=True
    )
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))
