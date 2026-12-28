"""Center pivots (D-127): settings per pivot block and the speed calibration table."""

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class PivotDirection(enum.StrEnum):
    forward = "forward"
    reverse = "reverse"


class Pivot(Base):
    __tablename__ = "pivot"
    __table_args__ = (
        UniqueConstraint("block_id", name="uq_pivot_block_id"),
        CheckConstraint("flow_l_s IS NULL OR flow_l_s > 0", name="pivot_flow_positive"),
        CheckConstraint(
            "hour_meter_h IS NULL OR hour_meter_h >= 0", name="pivot_hour_meter_non_negative"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    block_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("block.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    default_direction: Mapped[PivotDirection] = mapped_column(
        Enum(
            PivotDirection,
            name="pivot_direction",
            native_enum=True,
            values_callable=lambda choices: [choice.value for choice in choices],
        ),
        nullable=False,
        default=PivotDirection.forward,
        server_default=text("'forward'"),
    )
    flow_l_s: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    hour_meter_h: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    hour_meter_set_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    nozzle_count: Mapped[int | None] = mapped_column(nullable=True)
    nozzle_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    pressure_bar: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    end_gun: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    overhang_m: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    fertigation_tank_l: Mapped[Decimal | None] = mapped_column(Numeric(10, 1), nullable=True)
    genset_machine_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("machine.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PivotSpeedCalibration(Base):
    __tablename__ = "pivot_speed_calibration"
    __table_args__ = (
        UniqueConstraint("pivot_id", "speed_pct", name="uq_pivot_speed_calibration_pct"),
        CheckConstraint("speed_pct BETWEEN 1 AND 100", name="pivot_speed_pct_range"),
        CheckConstraint("hours_per_circle > 0", name="pivot_hours_per_circle_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pivot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pivot.id", ondelete="CASCADE"), nullable=False, index=True
    )
    speed_pct: Mapped[int] = mapped_column(nullable=False)
    hours_per_circle: Mapped[Decimal] = mapped_column(Numeric(8, 3), nullable=False)


class PivotLogKind(enum.StrEnum):
    irrigation = "irrigation"
    fertigation = "fertigation"


class PivotLog(Base):
    """One pivot run (D-128): hours OR circles entered, the other calculated at the logged speed."""

    __tablename__ = "pivot_log"
    __table_args__ = (
        CheckConstraint("speed_pct BETWEEN 1 AND 100", name="pivot_log_speed_pct_range"),
        CheckConstraint("entered IN ('hours', 'circles')", name="pivot_log_entered_known"),
        CheckConstraint(
            "hours_label IN ('calibrated', 'estimated', 'not_enough_data')",
            name="pivot_log_hours_label_known",
        ),
        CheckConstraint("hours IS NULL OR hours > 0", name="pivot_log_hours_positive"),
        CheckConstraint("circles IS NULL OR circles > 0", name="pivot_log_circles_positive"),
        CheckConstraint("hours IS NOT NULL OR circles IS NOT NULL", name="pivot_log_has_amount"),
        CheckConstraint("tank_fill_l IS NULL OR tank_fill_l > 0", name="pivot_log_tank_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pivot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pivot.id", ondelete="CASCADE"), nullable=False, index=True
    )
    block_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("block.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[PivotLogKind] = mapped_column(
        Enum(
            PivotLogKind,
            name="pivot_log_kind",
            native_enum=True,
            values_callable=lambda choices: [choice.value for choice in choices],
        ),
        nullable=False,
    )
    date: Mapped[date] = mapped_column(Date, nullable=False)
    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    speed_pct: Mapped[int] = mapped_column(nullable=False)
    direction: Mapped[PivotDirection] = mapped_column(
        Enum(
            PivotDirection,
            name="pivot_direction",
            native_enum=True,
            create_type=False,
            values_callable=lambda choices: [choice.value for choice in choices],
        ),
        nullable=False,
    )
    # Which amount the person typed; the other one is calculated.
    entered: Mapped[str] = mapped_column(String(8), nullable=False)
    hours: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    circles: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    hours_per_circle_used: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    hours_label: Mapped[str] = mapped_column(String(20), nullable=False)
    mm_applied: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    tank_fill_l: Mapped[Decimal | None] = mapped_column(Numeric(10, 1), nullable=True)
    # Snapshot at save time (P2d-fix): the block's net area used for nutrients per ha.
    # Later block edits do not change this log; editing the log re-takes the current value.
    net_area_ha: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    # The genset that powered the run and its running cost per hour that day (D-132), so a
    # later rate or genset change leaves this log's cost as it was. Null rate: none that day.
    genset_machine_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("machine.id", ondelete="SET NULL"), nullable=True, index=True
    )
    genset_dzd_per_h: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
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
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    products: Mapped[list["PivotLogProduct"]] = relationship(
        back_populates="log", cascade="all, delete-orphan", order_by="PivotLogProduct.sort"
    )


class PivotLogProduct(Base):
    """A fertigation product on a pivot log: the farm's product and the quantity put in."""

    __tablename__ = "pivot_log_product"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="pivot_log_product_quantity_positive"),
        CheckConstraint("unit IN ('kg', 'l')", name="pivot_log_product_unit_known"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    log_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("pivot_log.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("product.id"), nullable=False, index=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(4), nullable=False)
    sort: Mapped[int] = mapped_column(nullable=False, default=0, server_default=text("0"))
    # Snapshot of the product label at save time (P2d-fix): density and analysis used for
    # g/L and nutrients per ha. Later product edits do not change this log.
    density_kg_l: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    nutrient_n_pct: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    nutrient_p2o5_pct: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    nutrient_k2o_pct: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)

    log: Mapped[PivotLog] = relationship(back_populates="products")
