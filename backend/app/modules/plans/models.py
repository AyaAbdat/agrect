import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base

ASSET_KINDS = ("pump", "filter", "valve", "sprayer", "water_source", "other")


class CropPlan(Base):
    """Weekly plan for one block and season (D-105); values are entered, never generated."""

    __tablename__ = "crop_plan"
    __table_args__ = (UniqueConstraint("block_id", "season_year"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    block_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("block.id", ondelete="CASCADE"), nullable=False, index=True
    )
    season_year: Mapped[int] = mapped_column(Integer, nullable=False)
    target_yield_kg_ha: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    weeks: Mapped[list["CropPlanWeek"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="CropPlanWeek.week_start",
    )


class CropPlanWeek(Base):
    """One Monday-to-Sunday row of a crop plan. P and K are on the oxide basis (P2O5, K2O)."""

    __tablename__ = "crop_plan_week"
    __table_args__ = (UniqueConstraint("plan_id", "week_start"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("crop_plan.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    stage_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    irrigation_mm: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    n_kg_ha: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    p_kg_ha: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    k_kg_ha: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    treatments: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    plan: Mapped[CropPlan] = relationship(back_populates="weeks")


class AssetMaintenance(Base):
    """Maintenance for equipment that is not a machine (pump, filter, valve, sprayer…)."""

    __tablename__ = "asset_maintenance"
    __table_args__ = (
        CheckConstraint(
            "asset_kind IN ('pump','filter','valve','sprayer','water_source','other')",
            name="asset_kind_known",
        ),
        CheckConstraint("interval_days IS NULL OR interval_days > 0", name="interval_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    block_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("block.id", ondelete="SET NULL"), nullable=True, index=True
    )
    asset_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    asset_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    task: Mapped[str] = mapped_column(Text, nullable=False)
    interval_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_done_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PlanChange(Base):
    """Every change to a plan after creation, with old/new value, reason and who (deviations)."""

    __tablename__ = "plan_change"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_kind: Mapped[str] = mapped_column(String(16), nullable=False)  # crop | maintenance
    plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    block_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True
    )
    week_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    field: Mapped[str] = mapped_column(String(32), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id"), nullable=False
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Protocol(Base):
    """Hygiene rules for one job (gloves, disinfection, work direction…), signed off by staff."""

    __tablename__ = "protocol"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    block_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("block.id", ondelete="SET NULL"), nullable=True, index=True
    )
    job: Mapped[str] = mapped_column(String(200), nullable=False)
    rules: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ProtocolSignoff(Base):
    """A person confirmed they read the protocol's current rules on a date."""

    __tablename__ = "protocol_signoff"
    __table_args__ = (UniqueConstraint("protocol_id", "worker_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    protocol_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("protocol.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    worker_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("worker.id", ondelete="CASCADE"), nullable=False
    )
    signed_on: Mapped[date] = mapped_column(Date, nullable=False)


class IpmEntry(Base):
    """One pest or disease in a block's IPM plan (D-115); every value is the grower's."""

    __tablename__ = "ipm_entry"
    __table_args__ = (
        CheckConstraint("kind IN ('pest','disease')", name="ipm_entry_kind_known"),
        CheckConstraint("budget_dzd IS NULL OR budget_dzd >= 0", name="ipm_budget_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    block_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("block.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    recognition: Mapped[str | None] = mapped_column(Text, nullable=True)
    trigger: Mapped[str | None] = mapped_column(Text, nullable=True)
    step1: Mapped[str | None] = mapped_column(Text, nullable=True)
    step2: Mapped[str | None] = mapped_column(Text, nullable=True)
    step3: Mapped[str | None] = mapped_column(Text, nullable=True)
    beneficials: Mapped[str | None] = mapped_column(Text, nullable=True)
    product_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=False, server_default=text("'{}'"), default=list
    )
    budget_dzd: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    reviewed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
