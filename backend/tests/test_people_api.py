"""People: qualifications, summary tiles, person records and the training warning."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.labour.models import LabourLog, Worker, WorkerKind, WorkerRole
from app.modules.operations.models import (
    Operation,
    OperationProduct,
    OperationType,
    Product,
    ProductKind,
    ProductUnit,
    RateBasis,
)
from app.modules.people import calc
from tests.test_operations_api import _ops_block, _owner

ZONE = ZoneInfo("Africa/Algiers")


def test_calc_validity() -> None:
    day = date(2026, 6, 1)
    assert calc.valid_on(day, None, day)
    assert not calc.valid_on(day, day, day + timedelta(days=1))
    assert calc.expiring_within(day + timedelta(days=60), day, 60)
    assert not calc.expiring_within(day + timedelta(days=61), day, 60)
    assert not calc.expiring_within(day - timedelta(days=1), day, 60)


def test_people_qualifications_and_records(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, user = _owner(make_user, make_farm, auth_header, "people@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    today = datetime.now(UTC).astimezone(ZONE).date()
    karim = Worker(
        farm_id=farm.id, name="Karim", role=WorkerRole.operator, kind=WorkerKind.permanent
    )
    amel = Worker(farm_id=farm.id, name="Amel", role=WorkerRole.scout, kind=WorkerKind.seasonal)
    db.add_all([karim, amel])
    db.flush()
    product = Product(
        farm_id=farm.id, name="Copper", kind=ProductKind.crop_protection, unit=ProductUnit.kg
    )
    db.add(product)
    db.flush()
    op = Operation(
        farm_id=farm.id,
        block_id=block_id,
        type=OperationType.crop_protection_spray,
        date=today,
        area_ha=Decimal("1.5"),
        user_id=user.id,
    )
    db.add(op)
    db.flush()
    db.add(
        OperationProduct(
            operation_id=op.id,
            product_id=product.id,
            rate=Decimal("2"),
            rate_unit=ProductUnit.kg,
            rate_basis=RateBasis.per_ha,
            total_qty=Decimal("3"),
            total_unit=ProductUnit.kg,
        )
    )
    db.add(
        LabourLog(
            farm_id=farm.id,
            operation_id=op.id,
            worker_ids=[karim.id],
            hours_each=Decimal("1"),
            total_hours=Decimal("1"),
        )
    )
    db.commit()

    base = f"/v1/farms/{farm.id}"
    created = client.post(
        f"{base}/people/{karim.id}/qualifications",
        headers=headers,
        json={
            "kind": "spray_applicator",
            "title": "Certiphyto",
            "obtained_on": str(today - timedelta(days=300)),
            "expires_on": str(today + timedelta(days=30)),
        },
    )
    assert created.status_code == 201, created.text
    qual = created.json()
    assert qual["valid_today"] is True
    assert qual["expiring_60d"] is True

    future = client.post(
        f"{base}/people/{amel.id}/qualifications",
        headers=headers,
        json={"kind": "first_aid", "obtained_on": str(today + timedelta(days=1))},
    )
    assert future.json()["fields"]["obtained_on"] == "qualification.date_in_future"
    backwards = client.post(
        f"{base}/people/{amel.id}/qualifications",
        headers=headers,
        json={
            "kind": "first_aid",
            "obtained_on": str(today),
            "expires_on": str(today - timedelta(days=1)),
        },
    )
    assert backwards.json()["fields"]["expires_on"] == "qualification.expiry_before_date"

    people = client.get(f"{base}/people", headers=headers).json()
    assert people["summary"] == {
        "people": 2,
        "with_login": 0,
        "trained_spray_applicators": 1,
        "expiring_60d": 1,
        "source": "calculated",
    }
    person = client.get(f"{base}/people/{karim.id}", headers=headers).json()
    assert person["qualifications"][0]["title"] == "Certiphyto"
    assert person["records"][0]["operation_id"] == str(op.id)
    assert person["records"][0]["role"] == "applicator"

    spray = client.get(f"{base}/records/spray", headers=headers).json()
    assert spray["records"][0]["warnings"] == []

    path = f"{base}/qualifications/{qual['id']}"
    stale = client.patch(path, headers={**headers, "If-Match": "9"}, json={"title": "x"})
    assert stale.status_code == 409
    expired = client.patch(
        path,
        headers={**headers, "If-Match": "1"},
        json={"expires_on": str(today - timedelta(days=1))},
    )
    assert expired.status_code == 200
    assert expired.json()["valid_today"] is False
    spray = client.get(f"{base}/records/spray", headers=headers).json()
    assert spray["records"][0]["warnings"] == ["record.warning.applicator_not_trained"]

    _other, other_headers, _ = _owner(make_user, make_farm, auth_header, "other-people@agrect.app")
    assert client.get(f"{base}/people", headers=other_headers).status_code == 404
    assert (
        client.get(f"/v1/farms/{_other.id}/people/{karim.id}", headers=other_headers).status_code
        == 404
    )
    assert client.delete(path, headers={**headers, "If-Match": "2"}).status_code == 204
