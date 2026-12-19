from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.security import hash_password, verify_password
from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm, WeatherSource
from app.modules.farms.service import location_point


def _seed_admin(db) -> None:  # type: ignore[no-untyped-def]
    """Create or update the shared admin account when ADMIN_EMAIL and ADMIN_PASSWORD are set."""
    settings = get_settings()
    if not settings.admin_email or not settings.admin_password:
        return
    email = settings.admin_email.lower()
    admin = db.scalar(select(AppUser).where(AppUser.email == email))
    if admin is None:
        admin = AppUser(email=email, password_hash=hash_password(settings.admin_password))
        db.add(admin)
    elif not verify_password(settings.admin_password, admin.password_hash):
        admin.password_hash = hash_password(settings.admin_password)
    admin.is_admin = True
    admin.name = admin.name or "Agrect admin"
    db.commit()
    print(f"admin ok: {email}")


def main() -> None:
    settings = get_settings()
    email = settings.demo_user_email
    password = settings.demo_user_password
    lat = settings.demo_farm_lat
    lon = settings.demo_farm_lon
    missing: list[str] = []
    if not email:
        missing.append("DEMO_USER_EMAIL")
    if not password:
        missing.append("DEMO_USER_PASSWORD")
    if lat is None:
        missing.append("DEMO_FARM_LAT")
    if lon is None:
        missing.append("DEMO_FARM_LON")
    if not email or not password or lat is None or lon is None:
        print(f"missing {', '.join(missing)}")
        raise SystemExit(1)

    email_key = email.lower()
    db = SessionLocal()
    try:
        user = db.scalar(select(AppUser).where(AppUser.email == email_key))
        if user is None:
            user = AppUser(email=email_key, password_hash=hash_password(password))
            db.add(user)
            db.flush()
        elif not verify_password(password, user.password_hash):
            user.password_hash = hash_password(password)

        farm = db.scalar(
            select(Farm).where(
                Farm.owner_user_id == user.id,
                Farm.name == settings.demo_farm_name,
            )
        )
        if farm is None:
            farm = Farm(
                owner_user_id=user.id,
                name=settings.demo_farm_name,
                timezone=settings.demo_farm_tz,
                weather_source=WeatherSource.service,
            )
            farm.location = location_point(lon, lat)
            db.add(farm)
        else:
            farm.timezone = settings.demo_farm_tz
            farm.weather_source = WeatherSource.service
            farm.location = location_point(lon, lat)
        db.commit()
        _seed_admin(db)
        print(
            f"seed ok: user {email_key}, farm {settings.demo_farm_name} "
            f"({lat}, {lon}, {settings.demo_farm_tz})"
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
