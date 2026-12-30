import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.core.db import Base


class AppUser(Base):
    __tablename__ = "app_user"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    # Profile (D-101): email is read-only here; phone is E.164 or null.
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(16), nullable=True)
    language: Mapped[str] = mapped_column(
        String(2), nullable=False, default="fr", server_default=text("'fr'")
    )
    # Display units, stored only: no conversion yet (D-101).
    light_unit: Mapped[str] = mapped_column(
        String(12), nullable=False, default="j_cm2", server_default=text("'j_cm2'")
    )
    humidity_deficit_unit: Mapped[str] = mapped_column(
        String(12), nullable=False, default="g_m3", server_default=text("'g_m3'")
    )
    # Weather values the person picked (D-141): {"today": [...], "strip": [...]}, null = defaults.
    weather_values: Mapped[dict[str, list[str]] | None] = mapped_column(JSONB, nullable=True)
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))
    # Shared Agrect admin account (Mohammed and Aya): sees every client, read-only farm view.
    is_admin: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    photo_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    photo_mime: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @validates("email")
    def _lowercase_email(self, _key: str, value: str) -> str:
        return value.lower()


class PasswordReset(Base):
    """One-time password-reset link created from the admin account (D-123); SHA-256 only."""

    __tablename__ = "password_reset"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("app_user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
