"""Records: spray (audit checks, PHI and re-entry), fertiliser (nutrients), irrigation, scoping."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.auth.models import AppUser
from app.modules.equipment.models import Machine, MachineType, MachineUse
from app.modules.farms.models import Farm
from app.modules.labour.models import LabourLog, Worker, WorkerKind, WorkerRole
from app.modules.operations.models import (
    Operation,
    OperationProduct,
    OperationSafety,
    OperationType,
    Product,
    ProductKind,
    ProductUnit,
    RateBasis,
)
from tests.test_operations_api import _ops_block, _owner, _valve_ids
from tests.test_timeline_api import _irrigate
from tests.vectors import D

ZONE = ZoneInfo("Africa/Algiers")


def _op(
    db: Session,
    farm: Farm,
    user: AppUser,
    block_id: str,
    on: date,
    kind: OperationType,
    product: Product,
    total: str,
    *,
    start: datetime | None = None,
    duration: int | None = None,
    phi: int | None = None,
    reentry: int | None = None,
) -> Operation:
    op = Operation(
        farm_id=farm.id,
        block_id=block_id,
        type=kind,
        date=on,
        start_at=start,
        duration_min=duration,
        area_ha=Decimal("1.5"),
        user_id=user.id,
        target="Powdery mildew" if kind == OperationType.crop_protection_spray else None,
    )
    db.add(op)
    db.flush()
    db.add(
        OperationProduct(
            operation_id=op.id,
            product_id=product.id,
            rate=Decimal(total) / Decimal("1.5"),
            rate_unit=ProductUnit.kg,
            rate_basis=RateBasis.per_ha,
            total_qty=Decimal(total),
            total_unit=ProductUnit.kg,
        )
    )
    if phi is not None or reentry is not None:
        db.add(OperationSafety(operation_id=op.id, preharvest_interval_days=phi, reentry_h=reentry))
    return op


def test_records_spray_fertiliser_irrigation(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, user = _owner(make_user, make_farm, auth_header, "records@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    valve, _ = _valve_ids(db, block_id)
    now = datetime.now(UTC)
    today = now.astimezone(ZONE).date()
    copper = Product(
        farm_id=farm.id, name="Copper", kind=ProductKind.crop_protection, unit=ProductUnit.kg
    )
    urea = Product(
        farm_id=farm.id,
        name="Urea 46",
        kind=ProductKind.fertiliser,
        unit=ProductUnit.kg,
        nutrient_n_pct=Decimal("46"),
    )
    db.add_all([copper, urea])
    db.flush()
    complete = _op(
        db,
        farm,
        user,
        block_id,
        today,
        OperationType.crop_protection_spray,
        copper,
        "3",
        start=now - timedelta(hours=2),
        duration=60,
        phi=21,
        reentry=48,
    )
    worker = Worker(
        farm_id=farm.id, name="Karim", role=WorkerRole.operator, kind=WorkerKind.permanent
    )
    sprayer = Machine(farm_id=farm.id, type=MachineType.sprayer, name="Atomiser")
    db.add_all([worker, sprayer])
    db.flush()
    db.add(
        LabourLog(
            farm_id=farm.id,
            operation_id=complete.id,
            worker_ids=[worker.id],
            hours_each=Decimal("1"),
            total_hours=Decimal("1"),
        )
    )
    db.add(
        MachineUse(
            farm_id=farm.id, operation_id=complete.id, machine_id=sprayer.id, hours=Decimal("1")
        )
    )
    _op(db, farm, user, block_id, today, OperationType.herbicide, copper, "1")
    _op(db, farm, user, block_id, today, OperationType.fertigation, urea, "30")
    _irrigate(db, farm, user, block_id, valve, today)
    db.commit()

    spray = client.get(f"/v1/farms/{farm.id}/records/spray", headers=headers)
    assert spray.status_code == 200, spray.text
    body = spray.json()
    assert body["summary"]["records"] == 2
    assert body["summary"]["missing_fields"] == 1
    assert body["summary"]["blocks_in_phi"] == 1
    assert body["summary"]["blocks_reentry_closed"] == 1
    rows = {row["type"]: row for row in body["records"]}
    full = rows["crop_protection_spray"]
    assert full["status"] == "audit_ready"
    assert full["applicators"] == ["Karim"]
    assert full["equipment"] == ["Atomiser"]
    assert full["harvest_from"] == str(today + timedelta(days=21))
    assert full["warnings"] == ["record.warning.applicator_not_trained"]
    bare = rows["herbicide"]
    assert bare["status"] == "incomplete"
    assert bare["missing"] == [
        "record.missing.start_time",
        "record.missing.end_time",
        "record.missing.applicator",
        "record.missing.equipment",
        "record.missing.phi",
    ]

    fert = client.get(f"/v1/farms/{farm.id}/records/fertiliser", headers=headers).json()
    assert len(fert["records"]) == 1
    # 30 kg × 46 % = 13.8 kg N over 1.5 ha worked = 9.2 kg/ha; season over the 1.5 ha block.
    assert D(fert["records"][0]["n_kg_ha"]) == D("9.2")
    assert fert["records"][0]["p2o5_kg_ha"] is None
    assert D(fert["summary"]["n_kg_ha"]) == D("9.2")

    irrigation = client.get(f"/v1/farms/{farm.id}/records/irrigation", headers=headers).json()
    assert irrigation["summary"]["events"] == 1
    assert D(irrigation["summary"]["volume_m3"]) == D("10")

    last_year = client.get(
        f"/v1/farms/{farm.id}/records/spray?from={today.year - 1}-01-01&to={today.year - 1}-12-31",
        headers=headers,
    ).json()
    assert last_year["records"] == []
    bad = client.get(
        f"/v1/farms/{farm.id}/records/spray?from=2026-05-01&to=2026-04-01", headers=headers
    )
    assert bad.json()["fields"]["to"] == "records.range_invalid"

    _other, other_headers, _ = _owner(make_user, make_farm, auth_header, "other-rec@agrect.app")
    assert (
        client.get(f"/v1/farms/{farm.id}/records/spray", headers=other_headers).status_code == 404
    )
    assert (
        client.get(
            f"/v1/farms/{_other.id}/records/spray?block_id={block_id}", headers=other_headers
        ).status_code
        == 404
    )
