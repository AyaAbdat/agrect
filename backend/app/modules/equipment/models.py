import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class MachineType(enum.StrEnum):
    tractor = "tractor"
    sprayer = "sprayer"
    combine = "combine"
    other = "other"


class MachineCategory(enum.StrEnum):
    """powered: has an engine and an hour meter; implement: pulled, neither (D-129)."""

    powered = "powered"
    implement = "implement"


class MachineStatus(enum.StrEnum):
    ok = "ok"
    repair = "repair"


def _pg_enum(enum_cls: type[enum.StrEnum], name: str) -> Enum:
    return Enum(
        enum_cls,
        name=name,
        native_enum=True,
        values_callable=lambda choices: [choice.value for choice in choices],
    )


class Machine(Base):
    __tablename__ = "machine"
    __table_args__ = (
        UniqueConstraint("farm_id", "name", name="uq_machine_farm_id_name"),
        CheckConstraint(
            "engine_hours_reading IS NULL OR engine_hours_reading >= 0",
            name="engine_hours_non_negative",
        ),
        CheckConstraint("category IN ('powered', 'implement')", name="machine_category_known"),
        CheckConstraint(
            "fuel_type IS NULL OR fuel_type IN ('diesel', 'petrol', 'gas', 'electric')",
            name="machine_fuel_type_known",
        ),
        CheckConstraint(
            "working_width_m IS NULL OR working_width_m > 0", name="machine_working_width_positive"
        ),
        CheckConstraint(
            "next_service_h IS NULL OR next_service_h >= 0",
            name="machine_next_service_non_negative",
        ),
        CheckConstraint(
            "purchase_dzd IS NULL OR purchase_dzd >= 0", name="machine_purchase_non_negative"
        ),
        CheckConstraint(
            "category <> 'implement' OR (engine_hours_reading IS NULL AND reading_date IS NULL "
            "AND fuel_type IS NULL AND next_service_h IS NULL)",
            name="machine_implement_no_engine",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farm.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    type: Mapped[MachineType] = mapped_column(_pg_enum(MachineType, "machine_type"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[MachineStatus] = mapped_column(
        _pg_enum(MachineStatus, "machine_status"),
        nullable=False,
        default=MachineStatus.ok,
        server_default=text("'ok'"),
    )
    engine_hours_reading: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    reading_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # When the reading was last changed: a job of the same day counts only when logged after it.
    reading_set_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # D-129: powered machine or pulled implement, and its details.
    category: Mapped[str] = mapped_column(
        String(12), nullable=False, default="powered", server_default=text("'powered'")
    )
    fuel_type: Mapped[str | None] = mapped_column(String(12), nullable=True)
    assigned_block_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("block.id", ondelete="SET NULL"), nullable=True, index=True
    )
    working_width_m: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    wear_parts: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_service_h: Mapped[Decimal | None] = mapped_column(Numeric(12, 1), nullable=True)
    purchase_dzd: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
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


class MachineRate(Base):
    """Running cost per hour of a machine from a date (D-129); no diesel or parts in it."""

    __tablename__ = "machine_rate"
    __table_args__ = (
        CheckConstraint("dzd_per_h > 0", name="machine_rate_positive"),
        UniqueConstraint("machine_id", "valid_from", name="uq_machine_rate_machine_valid_from"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    machine_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("machine.id", ondelete="CASCADE"), nullable=False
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


class MachineUse(Base):
    __tablename__ = "machine_use"
    __table_args__ = (
        UniqueConstraint("operation_id", "machine_id", name="uq_machine_use_operation_machine"),
        CheckConstraint("hours > 0", name="hours_positive"),
        CheckConstraint("fuel_l IS NULL OR fuel_l >= 0", name="fuel_non_negative"),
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
        index=True,
    )
    machine_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("machine.id"),
        nullable=False,
        index=True,
    )
    hours: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    fuel_l: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    # Running cost per hour used when the operation was saved (D-131); null: none that day.
    dzd_per_h: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)


class Maintenance(Base):
    __tablename__ = "maintenance"
    __table_args__ = (
        CheckConstraint(
            "interval_h IS NOT NULL OR interval_days IS NOT NULL", name="interval_required"
        ),
        CheckConstraint("interval_h IS NULL OR interval_h > 0", name="interval_h_positive"),
        CheckConstraint(
            "interval_days IS NULL OR interval_days > 0", name="interval_days_positive"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # D-125: the person who did the work (null: the user who entered it).
    done_by_worker_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("worker.id", ondelete="SET NULL"), nullable=True, index=True
    )
    entered_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id", ondelete="SET NULL"), nullable=True
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farm.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    machine_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("machine.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    task: Mapped[str] = mapped_column(Text, nullable=False)
    interval_h: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    interval_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_done_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_done_h: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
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


class UpkeepKind(enum.StrEnum):
    refuel = "refuel"
    oil_change = "oil_change"
    parts = "parts"
    repair = "repair"


class MachineUpkeep(Base):
    """A hand-logged upkeep entry for a machine (genset refuel, oil change, parts, repair; D-128).

    Next to the maintenance schedule (interval tasks), this is what was actually done, with
    litres for a refuel, who did it and who entered it. No money here (costs come in P3b).
    """

    __tablename__ = "machine_upkeep"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('refuel', 'oil_change', 'parts', 'repair')", name="upkeep_kind_known"
        ),
        CheckConstraint("fuel_l IS NULL OR fuel_l > 0", name="upkeep_fuel_positive"),
        CheckConstraint(
            "engine_hours IS NULL OR engine_hours >= 0", name="upkeep_engine_hours_non_negative"
        ),
        CheckConstraint("kind <> 'refuel' OR fuel_l IS NOT NULL", name="upkeep_refuel_has_litres"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    machine_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("machine.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    fuel_l: Mapped[Decimal | None] = mapped_column(Numeric(10, 1), nullable=True)
    engine_hours: Mapped[Decimal | None] = mapped_column(Numeric(12, 1), nullable=True)
    parts: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    done_by_worker_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("worker.id", ondelete="SET NULL"), nullable=True, index=True
    )
    entered_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id"), nullable=False
    )
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
