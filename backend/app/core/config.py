from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    database_url: str
    jwt_secret: str
    jwt_expire_min: int = 720
    cors_origins: str = "http://localhost:5173"
    demo_user_email: str | None = None
    demo_user_password: str | None = None
    demo_farm_name: str = "Demo farm"
    demo_farm_lat: Decimal | None = None
    demo_farm_lon: Decimal | None = None
    demo_farm_tz: str = "Africa/Algiers"
    open_meteo_url: str = "https://api.open-meteo.com/v1/forecast"
    open_meteo_archive_url: str = "https://archive-api.open-meteo.com/v1/archive"
    history_years: int = 10
    jobs_enabled: bool = False
    # Capture photos and voice notes (D-098). Dev: <repo>/media (gitignored); prod: a volume.
    media_dir: Path = REPO_ROOT / "media"
    # Largest capture photo or voice note, in bytes (10 MiB).
    capture_max_bytes: int = 10 * 1024 * 1024
    # Public address of the web app, used in invite and password-reset links (D-123).
    app_url: str = "http://localhost:5173"
    # Transactional email through Brevo's HTTP API. Empty key: emails are logged, not sent,
    # and the owner copies the invite link instead.
    brevo_api_key: str | None = None
    mail_from_email: str = "no-reply@agrect.com"
    mail_from_name: str = "Agrect"
    # Shared admin account (Mohammed and Aya), created or updated by `python -m app.seed`.
    admin_email: str | None = None
    admin_password: str | None = None

    @field_validator("jwt_secret")
    @classmethod
    def jwt_secret_min_length(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return value

    @field_validator("history_years")
    @classmethod
    def history_years_in_range(cls, value: int) -> int:
        if value < 1 or value > 30:
            raise ValueError("HISTORY_YEARS must be between 1 and 30")
        return value

    @field_validator("capture_max_bytes")
    @classmethod
    def capture_max_bytes_positive(cls, value: int) -> int:
        if value < 1:
            raise ValueError("CAPTURE_MAX_BYTES must be at least 1")
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
