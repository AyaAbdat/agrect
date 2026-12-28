import enum
import uuid
from datetime import datetime, time

from geoalchemy2 import Geometry
from geoalchemy2.elements import WKBElement
from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, Time, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class WeatherSource(enum.StrEnum):
    station = "station"
    service = "service"


class Farm(Base):
    __tablename__ = "farm"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("app_user.id"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[WKBElement | None] = mapped_column(
        Geometry("POINT", srid=4326),
        nullable=True,
    )
    timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="Africa/Algiers",
        server_default=text("'Africa/Algiers'"),
    )
    weather_source: Mapped[WeatherSource] = mapped_column(
        Enum(
            WeatherSource,
            name="weather_source",
            native_enum=True,
            values_callable=lambda choices: [choice.value for choice in choices],
        ),
        nullable=False,
        default=WeatherSource.service,
        server_default=text("'service'"),
    )
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))
    # Set by the admin account: nobody but the admin can open a suspended farm.
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    logo_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    logo_mime: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Workspaces the client bought (admin, New client): farm, greenhouse or both.
    workspaces: Mapped[str] = mapped_column(
        String(12), nullable=False, default="farm", server_default=text("'farm'")
    )
    # Cost settings (D-129): off = a fixed cost, left out of every total (hours are still kept).
    count_labour: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    count_equipment: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    # Workday (D-136), local times set by the farm; null = not set, nothing is assumed.
    workday_start: Mapped[time | None] = mapped_column(Time, nullable=True)
    workday_end: Mapped[time | None] = mapped_column(Time, nullable=True)
    late_after: Mapped[time | None] = mapped_column(Time, nullable=True)
    # Farm border (D-126): the points it was drawn from (kept for editing) and the polygon.
    border: Mapped[WKBElement | None] = mapped_column(
        Geometry("POLYGON", srid=4326, spatial_index=False), nullable=True
    )
    border_points: Mapped[list[dict[str, object]] | None] = mapped_column(JSONB, nullable=True)
    border_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    border_updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id", ondelete="SET NULL"), nullable=True
    )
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
