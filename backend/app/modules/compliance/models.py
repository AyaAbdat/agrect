import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

RECORD_KINDS: dict[str, tuple[str, ...]] = {
    "document": (
        "procedure",
        "risk_assessment",
        "plan",
        "permit",
        "analysis",
        "certificate",
        "invoice",
        "other",
    ),
    "lab_analysis": ("soil", "water", "leaf", "fruit_residue", "other"),
    "equipment_check": (
        "sprayer_calibration",
        "scale_calibration",
        "spreader_calibration",
        "irrigation_system",
        "other",
    ),
}


class ComplianceRecord(Base):
    """A compliance document, lab analysis or equipment check, with an optional file (D-111)."""

    __tablename__ = "compliance_record"
    __table_args__ = (
        CheckConstraint(
            "record_type IN ('document','lab_analysis','equipment_check')",
            name="compliance_record_type_known",
        ),
        CheckConstraint("result IS NULL OR result IN ('pass','fail')", name="result_known"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    record_type: Mapped[str] = mapped_column(String(16), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    block_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("block.id", ondelete="SET NULL"), nullable=True, index=True
    )
    record_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    result: Mapped[str | None] = mapped_column(String(8), nullable=True)
    provider: Mapped[str | None] = mapped_column(String(200), nullable=True)
    version_label: Mapped[str | None] = mapped_column(String(40), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mime: Mapped[str | None] = mapped_column(String(64), nullable=True)
    bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
