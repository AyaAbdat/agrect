import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.modules.labour.models import WorkerRole, _pg_enum


class FarmTask(Base):
    """A team task on the board: to do → doing → done (D-109)."""

    __tablename__ = "farm_task"
    __table_args__ = (
        CheckConstraint("status IN ('todo','doing','done')", name="task_status_known"),
        CheckConstraint("hours IS NULL OR hours > 0", name="task_hours_positive"),
        CheckConstraint(
            "(hours IS NULL AND job_date IS NULL AND tractor_id IS NULL AND implement_id IS NULL) "
            "OR (hours IS NOT NULL AND job_date IS NOT NULL AND status = 'done')",
            name="task_job_complete",
        ),
        CheckConstraint("done_role IS NULL OR status = 'done'", name="task_role_when_done"),
        CheckConstraint(
            "(wage_dzd_per_h IS NULL OR hours IS NOT NULL) "
            "AND (tractor_dzd_per_h IS NULL OR tractor_id IS NOT NULL) "
            "AND (implement_dzd_per_h IS NULL OR implement_id IS NOT NULL)",
            name="task_rates_with_job",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # D-125: the person who did the work (null: the user who entered it).
    done_by_worker_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("worker.id", ondelete="SET NULL"), nullable=True, index=True
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farm.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    block_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("block.id", ondelete="SET NULL"), nullable=True, index=True
    )
    worker_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("worker.id", ondelete="SET NULL"), nullable=True, index=True
    )
    due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="todo")
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The job done (D-129), only on a finished task: day, hours, tractor and implement.
    job_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    hours: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    tractor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("machine.id"), nullable=True, index=True
    )
    implement_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("machine.id"), nullable=True, index=True
    )
    # What the job was valued with when marked done (D-130): the person's job and each rate.
    # Null rate: none was valid on the day.
    done_role: Mapped[WorkerRole | None] = mapped_column(
        _pg_enum(WorkerRole, "worker_role"), nullable=True
    )
    wage_dzd_per_h: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    tractor_dzd_per_h: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    implement_dzd_per_h: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id"), nullable=False
    )
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
