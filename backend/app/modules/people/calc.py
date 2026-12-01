"""Pure qualification checks (no database)."""

from datetime import date, timedelta


def valid_on(obtained_on: date, expires_on: date | None, day: date) -> bool:
    """A qualification is valid on ``day`` when obtained on or before it and not yet expired."""
    return obtained_on <= day and (expires_on is None or day <= expires_on)


def expiring_within(expires_on: date | None, today: date, days: int) -> bool:
    """Expires between today and today + days (inclusive); already expired is not 'expiring'."""
    return expires_on is not None and today <= expires_on <= today + timedelta(days=days)
