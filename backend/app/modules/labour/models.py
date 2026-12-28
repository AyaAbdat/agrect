import enum
import uuid
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class WorkerRole(enum.StrEnum):
    """Draft list pending agronomist validation (see DECISIONS)."""

    farm_manager = "farm_manager"
    agronomist = "agronomist"
    irrigation_lead = "irrigation_lead"
    scout = "scout"
    operator = "operator"
    owner = "owner"
    other = "other"
    # Job labels from the 12 Dec 2026 design (invite and edit access). Labels only:
    # what a person sees and does comes from their own switches, never from the job.
    irrigation_technician = "irrigation_technician"
    pivot_operator = "pivot_operator"
    electrical_technician = "electrical_technician"
    mechanic = "mechanic"
    worker = "worker"


class WorkerKind(enum.StrEnum):
    permanent = "permanent"
    seasonal = "seasonal"


def _pg_enum(enum_cls: type[enum.StrEnum], name: str) -> Enum:
    return Enum(
        enum_cls,
        name=name,
        native_enum=True,
        values_callable=lambda choices: [choice.value for choice in choices],
    )


class Worker(Base):
    __tablename__ = "worker"
    __table_args__ = (
        UniqueConstraint("farm_id", "name", name="uq_worker_farm_id_name"),
        UniqueConstraint("farm_id", "user_id", name="uq_worker_farm_id_user_id"),
        CheckConstraint(
            "status IN ('no_app','invited','active','removed')", name="worker_status_known"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farm.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[WorkerRole] = mapped_column(_pg_enum(WorkerRole, "worker_role"), nullable=False)
    kind: Mapped[WorkerKind] = mapped_column(_pg_enum(WorkerKind, "worker_kind"), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    # Login and access (D-123). status: no_app (staff without a phone), invited, active, removed.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("app_user.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(
        String(12), nullable=False, default="no_app", server_default=text("'no_app'")
    )
    parts: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), nullable=False, default=list, server_default=text("'{}'")
    )
    all_blocks: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    block_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=False, default=list, server_default=text("'{}'")
    )
    can_add: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    actions: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), nullable=False, default=list, server_default=text("'{}'")
    )
    money: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), nullable=False, default=list, server_default=text("'{}'")
    )
    photo_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    photo_mime: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class WorkerRate(Base):
    """Wage per hour from a date, for one person or for a job (D-129)."""

    __tablename__ = "worker_rate"
    __table_args__ = (
        CheckConstraint("dzd_per_h > 0", name="worker_rate_positive"),
        CheckConstraint("(worker_id IS NULL) <> (role IS NULL)", name="worker_rate_person_or_job"),
        UniqueConstraint("worker_id", "valid_from", name="uq_worker_rate_worker_valid_from"),
        UniqueConstraint("farm_id", "role", "valid_from", name="uq_worker_rate_role_valid_from"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    worker_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("worker.id", ondelete="CASCADE"), nullable=True
    )
    role: Mapped[WorkerRole | None] = mapped_column(
        _pg_enum(WorkerRole, "worker_role"), nullable=True
    )
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    dzd_per_h: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class WorkerInvite(Base):
    """One-time invite link (D-123): only the SHA-256 of the token is stored; valid 7 days."""

    __tablename__ = "worker_invite"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    worker_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("worker.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


# Statuses of a person who worked that day (a half day is a day at work with its own hours).
AT_WORK = ("present", "half_day")


class AttendanceDay(Base):
    """One attendance sheet per farm and day (D-136): who filled it, who edited it last."""

    __tablename__ = "attendance_day"
    __table_args__ = (UniqueConstraint("farm_id", "date", name="uq_attendance_day_farm_date"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False
    )
    date: Mapped[date] = mapped_column(Date, nullable=False)
    # The farm's workday times when the sheet was filled: a later change leaves past days alone.
    workday_start: Mapped[time | None] = mapped_column(Time, nullable=True)
    workday_end: Mapped[time | None] = mapped_column(Time, nullable=True)
    late_after: Mapped[time | None] = mapped_column(Time, nullable=True)
    # Null on sheets saved before these were recorded.
    filled_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id", ondelete="SET NULL"), nullable=True
    )
    filled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    edited_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id", ondelete="SET NULL"), nullable=True
    )
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))


class Attendance(Base):
    __tablename__ = "attendance"
    __table_args__ = (
        CheckConstraint("hours IS NULL OR hours >= 0", name="hours_non_negative"),
        CheckConstraint(
            "status IN ('present','absent','half_day','leave')", name="attendance_status_known"
        ),
        CheckConstraint(
            "status IN ('present','half_day') OR (arrival_time IS NULL AND departure_time IS NULL)",
            name="attendance_times_when_there",
        ),
    )

    worker_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("worker.id", ondelete="CASCADE"),
        primary_key=True,
    )
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farm.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    arrival_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    departure_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    # A typed total (days saved before the times existed); the times win when both are set.
    hours: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    # The person's job and hourly wage valid on the day, taken when saved (D-131).
    role: Mapped[WorkerRole | None] = mapped_column(
        _pg_enum(WorkerRole, "worker_role"), nullable=True
    )
    wage_dzd_per_h: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class LabourLog(Base):
    __tablename__ = "labour_log"
    __table_args__ = (
        CheckConstraint("hours_each >= 0", name="hours_each_non_negative"),
        CheckConstraint("headcount IS NULL OR headcount >= 0", name="headcount_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farm.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    operation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("operation.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    worker_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)),
        nullable=False,
        server_default=text("'{}'"),
    )
    headcount: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hours_each: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    total_hours: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    # The labour price used for people counted without names (D-131); null: none that day.
    heads_dzd_per_h: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)


class OperationWage(Base):
    """A named person's job and wage per hour when the operation was saved (D-131)."""

    __tablename__ = "operation_wage"
    __table_args__ = (
        UniqueConstraint("labour_log_id", "worker_id", name="uq_operation_wage_log_worker"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    labour_log_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("labour_log.id", ondelete="CASCADE"), nullable=False
    )
    worker_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("worker.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[WorkerRole] = mapped_column(_pg_enum(WorkerRole, "worker_role"), nullable=False)
    dzd_per_h: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
