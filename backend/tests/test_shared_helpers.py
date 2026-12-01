"""Shared helpers: batch price lookup and the PHI / re-entry boundaries."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from app.modules.inputs.models import Price, PriceResource
from app.modules.inputs.service import PriceBook
from app.modules.operations import calc

FARM = uuid.uuid4()
PRODUCT = uuid.uuid4()


def _price(
    resource: PriceResource,
    valid_from: date,
    dzd: str,
    *,
    product_id: uuid.UUID | None = None,
    created: datetime | None = None,
) -> Price:
    return Price(
        id=uuid.uuid4(),
        farm_id=FARM,
        product_id=product_id,
        resource=resource,
        valid_from=valid_from,
        dzd_per_unit=Decimal(dzd),
        unit="l",
        created_at=created or datetime(2026, 1, 1, tzinfo=UTC),
    )


def test_price_book_latest_valid_price_wins() -> None:
    older = _price(PriceResource.product, date(2026, 3, 1), "100", product_id=PRODUCT)
    newer = _price(PriceResource.product, date(2026, 5, 1), "120", product_id=PRODUCT)
    labour = _price(PriceResource.labour_h, date(2026, 4, 1), "300")
    book = PriceBook([newer, labour, older])

    assert book.price_for(PriceResource.product, PRODUCT, date(2026, 2, 28)) is None
    assert book.price_for(PriceResource.product, PRODUCT, date(2026, 3, 1)) is older
    assert book.price_for(PriceResource.product, PRODUCT, date(2026, 4, 30)) is older
    assert book.price_for(PriceResource.product, PRODUCT, date(2026, 5, 1)) is newer
    # A product price never answers for a resource, nor the other way round.
    assert book.price_for(PriceResource.product, None, date(2026, 6, 1)) is None
    assert book.price_for(PriceResource.labour_h, None, date(2026, 6, 1)) is labour
    assert book.price_for(PriceResource.machine_h, None, date(2026, 6, 1)) is None


def test_price_book_same_day_tie_goes_to_the_latest_created() -> None:
    first = _price(
        PriceResource.fuel_l, date(2026, 3, 1), "90", created=datetime(2026, 3, 1, tzinfo=UTC)
    )
    second = _price(
        PriceResource.fuel_l, date(2026, 3, 1), "95", created=datetime(2026, 3, 2, tzinfo=UTC)
    )
    assert PriceBook([first, second]).price_for(PriceResource.fuel_l, None, date(2026, 3, 9)) is (
        second
    )


def test_reentry_boundary() -> None:
    end = datetime(2026, 6, 1, 9, tzinfo=UTC)
    until = calc.reentry_until(end, 24)
    assert until == end + timedelta(hours=24)
    assert calc.reentry_until(None, 24) is None
    assert calc.reentry_until(end, None) is None
    assert calc.reentry_active(until, until - timedelta(minutes=1)) is True
    assert calc.reentry_active(until, until) is False  # the end itself is clear
    assert calc.reentry_active(None, end) is False


def test_phi_boundary_matches_preharvest_ok() -> None:
    spray = date(2026, 6, 1)
    clear_on = calc.phi_clear_on(spray, 21)
    assert clear_on == date(2026, 6, 22)
    assert calc.phi_clear_on(spray, None) is None
    assert calc.phi_active(clear_on, date(2026, 6, 21)) is True
    assert calc.phi_active(clear_on, clear_on) is False
    assert calc.phi_active(None, spray) is False
    # Same boundary as the harvest warning: harvest on the clear-on day is ok.
    for day in (date(2026, 6, 21), date(2026, 6, 22)):
        ok, _since, _needed = calc.preharvest_ok(day, spray, 21)
        assert ok is not calc.phi_active(clear_on, day)
