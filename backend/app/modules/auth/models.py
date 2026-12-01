import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, func, text
from sqlalchemy.dialects.postgresql import UUID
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
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default=text("1"))

    @validates("email")
    def _lowercase_email(self, _key: str, value: str) -> str:
        return value.lower()
