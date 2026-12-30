"""Crop plan (create, plan vs actual, edits with reason, deviations) and maintenance plan."""

import json
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT
from app.modules.alerts.models import Alert
from app.modules.auth.models import AppUser
from app.modules.catalog.models import StageDef
from app.modules.equipment.models import Machine, MachineType, Maintenance
from app.modules.farms.models import Farm
from app.modules.operations.models import (
    Operation,
    OperationProduct,
    OperationType,
    Product,
    ProductKind,
    ProductUnit,
    RateBasis,
)
from app.modules.phenology.models import PredictionLabel, StagePrediction
from app.modules.plans import calc
from app.modules.records import calc as records_calc
from tests.test_operations_api import _ops_block, _owner, _valve_ids
from tests.test_timeline_api import _irrigate, _observe, _season, _stage_codes
from tests.vectors import D

ZONE = ZoneInfo("Africa/Algiers")


def _create(client: TestClient, block_id: str, headers: dict[str, str], start: str, year: int):
    return client.post(
        f"/v1/blocks/{block_id}/crop-plan",
        headers=headers,
        json={"season_year": year, "start": start},
    )


def _product(db: Session, farm: Farm, name: str, kind: ProductKind, n: str | None) -> Product:
    row = Product(
        farm_id=farm.id,
        name=name,
        kind=kind,
        unit=ProductUnit.kg,
        nutrient_n_pct=None if n is None else Decimal(n),
    )
    db.add(row)
    db.flush()
    return row


def _operation(
    db: Session,
    farm: Farm,
    user: AppUser,
    block_id: str,
    on: date,
    kind: OperationType,
    product: Product,
    total_kg: str,
) -> None:
    op = Operation(
        farm_id=farm.id,
        block_id=block_id,
        type=kind,
        date=on,
        area_ha=Decimal("1.5"),
        user_id=user.id,
    )
    db.add(op)
    db.flush()
    db.add(
        OperationProduct(
            operation_id=op.id,
            product_id=product.id,
            rate=Decimal(total_kg) / Decimal("1.5"),
            rate_unit=ProductUnit.kg,
            rate_basis=RateBasis.per_ha,
            total_qty=Decimal(total_kg),
            total_unit=ProductUnit.kg,
        )
    )


def test_calc_weeks_and_nutrient() -> None:
    # Sunday weeks (D-140) of a season ending 31 August 2026 (D-142); a week goes to the season
    # of its Wednesday, so the week of Sunday 30 August (Wednesday 2 September) is not in it.
    weeks = calc.season_weeks(date(2026, 3, 4), date(2026, 8, 31))
    assert weeks[0] == date(2026, 3, 1)
    assert weeks[-1] == date(2026, 8, 23)
    assert all(week.weekday() == 6 for week in weeks)
    assert calc.season_weeks(date(2026, 3, 5), date(2026, 8, 31))[0] == date(2026, 3, 8)
    assert calc.same_week_next_season(date(2025, 3, 2)) == date(2026, 3, 1)
    assert calc.same_week_next_season(date(2024, 2, 25)) == date(2025, 2, 23)
    # 30 kg of a 46 % N product over 1.5 ha → 20 kg product/ha × 0.46 = 9.2 kg N/ha.
    assert calc.line_nutrient_kg_ha(D("30"), "kg", D("1.5"), D("46")) == D("9.2")
    assert calc.line_nutrient_kg_ha(D("30000"), "g", D("1.5"), D("46")) == D("9.2")
    assert calc.line_nutrient_kg_ha(D("30"), "l", D("1.5"), D("46")) is None
    assert calc.line_nutrient_kg_ha(D("30"), "kg", D("1.5"), None) is None


def test_liquid_nutrients_use_the_label_density() -> None:
    data = json.loads((REPO_ROOT / "shared" / "test_vectors.json").read_text(encoding="utf-8"))
    (case,) = [row for row in data["records"] if row["id"] == "records.nutrient_kg_ha_liquid"]
    litres, density, pct, area = (
        D(case["input"][key]) for key in ("quantity_l", "density_kg_l", "analysis_pct", "area_ha")
    )
    total, per_ha = (D(case["expected"][key]) for key in ("nutrient_kg", "nutrient_kg_ha"))
    assert records_calc.nutrient_kg(litres, "l", pct, density) == total
    assert records_calc.nutrient_kg(litres * 1000, "ml", pct, density) == total
    assert calc.line_nutrient_kg_ha(litres, "l", area, pct, density) == per_ha
    # Never assumed; never applied to kg lines or counts.
    assert records_calc.nutrient_kg(litres, "l", pct) is None
    assert records_calc.nutrient_kg(litres, "kg", pct, density) == D("9")
    assert records_calc.nutrient_kg(litres, "unit", pct, density) is None


def test_plan_actuals_count_a_liquid_fertiliser(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, user = _owner(make_user, make_farm, auth_header, "liquid@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    season = _season(db, farm, block_id, date(2026, 3, 4))
    _observe(db, farm, user, season, _stage_codes(db)[0], date(2026, 3, 18))
    uan = _product(db, farm, "UAN", ProductKind.fertiliser, "30")
    uan.unit = ProductUnit.l
    _operation(db, farm, user, block_id, date(2026, 3, 18), OperationType.fertigation, uan, "30")
    for line in db.scalars(select(OperationProduct).where(OperationProduct.product_id == uan.id)):
        line.rate_unit = line.total_unit = ProductUnit.l
    db.commit()

    assert _create(client, block_id, headers, "stages", 2026).status_code == 201

    def nitrogen() -> tuple[object, object]:
        plan = client.get(
            f"/v1/blocks/{block_id}/crop-plan?season_year=2026", headers=headers
        ).json()
        week = next(row for row in plan["weeks"] if row["week_start"] == "2026-03-15")
        found = client.get(
            f"/v1/farms/{farm.id}/records/fertiliser?from=2026-01-01&to=2026-12-31",
            headers=headers,
        ).json()
        return week["actual"]["n_kg_ha"], found["records"][0]["n_kg_ha"]

    assert nitrogen() == (None, None)
    uan.density_kg_l = Decimal("1.32")
    db.commit()
    assert [D(str(value)) for value in nitrogen()] == [D("7.92"), D("7.92")]


def test_crop_plan_from_stages_plan_vs_actual_and_deviations(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, user = _owner(make_user, make_farm, auth_header, "plan@agrect.app")
    block = _ops_block(client, farm, headers)
    block_id = str(block["id"])
    valve, _ = _valve_ids(db, block_id)
    codes = _stage_codes(db)
    season = _season(db, farm, block_id, date(2026, 3, 4))
    _observe(db, farm, user, season, codes[0], date(2026, 3, 18))
    second = db.scalar(select(StageDef).where(StageDef.code == codes[1]))
    assert second is not None
    db.add(
        StagePrediction(
            block_season_id=season.id,
            stage_def_id=second.id,
            farm_id=farm.id,
            label=PredictionLabel.predicted,
            predicted_on=date(2026, 4, 22),
            run_at=datetime.now(UTC),
            inputs_hash="0" * 64,
        )
    )
    _irrigate(db, farm, user, block_id, valve, date(2026, 3, 17))
    _irrigate(db, farm, user, block_id, valve, date(2026, 3, 19))
    urea = _product(db, farm, "Urea 46", ProductKind.fertiliser, "46")
    spray = _product(db, farm, "Copper", ProductKind.crop_protection, None)
    _operation(db, farm, user, block_id, date(2026, 3, 18), OperationType.fertigation, urea, "30")
    _operation(
        db, farm, user, block_id, date(2026, 3, 20), OperationType.crop_protection_spray, spray, "3"
    )
    db.commit()

    created = _create(client, block_id, headers, "stages", 2026)
    assert created.status_code == 201, created.text
    plan = created.json()
    assert plan["weeks"][0]["week_start"] == "2026-03-01"  # Sunday of the season start week
    assert plan["season_start"] == "2025-09-01" and plan["season_end"] == "2026-08-31"
    by_week = {row["week_start"]: row for row in plan["weeks"]}
    assert by_week["2026-03-15"]["plan"]["stage_code"] == codes[0]
    assert by_week["2026-04-19"]["plan"]["stage_code"] == codes[1]  # predicted stage
    # Plan values are never generated.
    assert all(
        row["plan"][key] is None
        for row in plan["weeks"]
        for key in ("irrigation_mm", "n_kg_ha", "p_kg_ha", "k_kg_ha", "treatments")
    )
    actual = by_week["2026-03-15"]["actual"]
    assert D(actual["irrigation_mm"]) == D("10")
    assert D(actual["n_kg_ha"]) == D("9.2")
    assert actual["p_kg_ha"] is None
    assert actual["treatments"] == ["Copper"]
    assert actual["stage_confirmed"] == codes[0]
    assert by_week["2026-03-08"]["actual"]["irrigation_mm"] is None

    again = _create(client, block_id, headers, "stages", 2026)
    assert again.status_code == 409
    assert again.json()["code"] == "crop_plan.already_exists"

    path = f"/v1/blocks/{block_id}/crop-plan/weeks/2026-03-15"
    no_reason = client.patch(
        path, headers={**headers, "If-Match": "1"}, json={"irrigation_mm": "12"}
    )
    assert no_reason.status_code == 422
    assert no_reason.json()["fields"]["reason"] == "crop_plan.reason_required"
    negative = client.patch(
        path,
        headers={**headers, "If-Match": "1"},
        json={"irrigation_mm": "-1", "reason": "typo"},
    )
    assert negative.json()["fields"]["irrigation_mm"] == "crop_plan.invalid_number"
    saved = client.patch(
        path,
        headers={**headers, "If-Match": "1"},
        json={"irrigation_mm": "12", "n_kg_ha": "10", "reason": "Heat wave forecast"},
    )
    assert saved.status_code == 200, saved.text
    assert saved.headers["ETag"] == "2"
    row = next(w for w in saved.json()["weeks"] if w["week_start"] == "2026-03-15")
    assert D(row["plan"]["irrigation_mm"]) == D("12")
    stale = client.patch(
        path, headers={**headers, "If-Match": "1"}, json={"notes": "x", "reason": "r"}
    )
    assert stale.status_code == 409

    deviations = client.get(
        f"/v1/blocks/{block_id}/crop-plan/deviations?season_year=2026", headers=headers
    ).json()["deviations"]
    assert len(deviations) == 1
    assert deviations[0]["what_changed"] == ["irrigation_mm", "n_kg_ha"]
    assert deviations[0]["changes"][0] == {"field": "irrigation_mm", "old": None, "new": "12"}
    assert deviations[0]["reason"] == "Heat wave forecast"
    assert deviations[0]["week_start"] == "2026-03-15"

    missing_week = client.patch(
        f"/v1/blocks/{block_id}/crop-plan/weeks/2026-03-16",
        headers={**headers, "If-Match": "2"},
        json={"notes": "x", "reason": "r"},
    )
    assert missing_week.status_code == 404


def test_crop_plan_copy_last_empty_and_errors(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "copy@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])

    no_last = _create(client, block_id, headers, "copy_last", 2026)
    assert no_last.status_code == 422
    assert no_last.json()["code"] == "crop_plan.no_last_season"
    assert (
        client.get(f"/v1/blocks/{block_id}/crop-plan?season_year=2025", headers=headers).status_code
        == 404
    )

    empty = _create(client, block_id, headers, "empty", 2025)
    assert empty.status_code == 201
    # Season 2025 runs 1 September 2024 – 31 August 2025 (D-142); 1 September 2024 is a Sunday.
    assert empty.json()["weeks"][0]["week_start"] == "2024-09-01"
    client.patch(
        f"/v1/blocks/{block_id}/crop-plan/weeks/2025-03-02",
        headers={**headers, "If-Match": "1"},
        json={"irrigation_mm": "8", "treatments": "Sulphur", "reason": "Initial plan"},
    )
    copied = _create(client, block_id, headers, "copy_last", 2026)
    assert copied.status_code == 201
    week = next(w for w in copied.json()["weeks"] if w["week_start"] == "2026-03-01")
    assert D(week["plan"]["irrigation_mm"]) == D("8")
    assert week["plan"]["treatments"] == "Sulphur"

    other_farm, other_headers, _ = _owner(make_user, make_farm, auth_header, "other@agrect.app")
    assert (
        client.get(
            f"/v1/blocks/{block_id}/crop-plan?season_year=2026", headers=other_headers
        ).status_code
        == 404
    )
    assert other_farm.id != farm.id


def test_maintenance_plan_machines_and_assets(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "maint@agrect.app")
    today = datetime.now(UTC).astimezone(ZONE).date()
    tractor = Machine(farm_id=farm.id, type=MachineType.tractor, name="Tractor")
    db.add(tractor)
    db.flush()
    db.add(
        Maintenance(
            farm_id=farm.id,
            machine_id=tractor.id,
            task="Oil change",
            interval_days=30,
            last_done_date=today - timedelta(days=40),
        )
    )
    db.commit()

    created = client.post(
        f"/v1/farms/{farm.id}/maintenance-items",
        headers=headers,
        json={
            "asset_kind": "filter",
            "name": "Disc filter",
            "task": "Backwash and clean",
            "interval_days": 7,
            "last_done_date": str(today - timedelta(days=10)),
        },
    )
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["overdue"] is True
    assert item["work_order"]["status"] == "open"
    assert item["interval"] == "7 d"

    no_interval = client.post(
        f"/v1/farms/{farm.id}/maintenance-items",
        headers=headers,
        json={"asset_kind": "pump", "name": "Main pump", "task": "Check seals"},
    ).json()
    assert no_interval["interval"] is None
    assert no_interval["work_order"] is None

    plan = client.get(f"/v1/farms/{farm.id}/maintenance-plan", headers=headers).json()["items"]
    kinds = {row["equipment"]: row for row in plan}
    assert kinds["Tractor"]["kind"] == "machine"
    assert kinds["Tractor"]["overdue"] is True
    assert kinds["Tractor"]["work_order"]["status"] == "open"
    assert kinds["Tractor"]["editable"] is False
    assert kinds["Disc filter"]["next_due"] == str(today - timedelta(days=3))

    # The overdue filter feeds the maintenance alert.
    alerts = db.query(Alert).filter(Alert.farm_id == farm.id, Alert.kind == "maintenance_due")
    assert any(a.dedupe_key == f"maintenance_due:{item['id']}" for a in alerts)

    path = f"/v1/farms/{farm.id}/maintenance-items/{item['id']}"
    no_reason = client.patch(path, headers={**headers, "If-Match": "1"}, json={"interval_days": 14})
    assert no_reason.json()["fields"]["reason"] == "maintenance_item.reason_required"
    changed = client.patch(
        path,
        headers={**headers, "If-Match": "1"},
        json={"interval_days": 14, "reason": "Cleaner water this month"},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["overdue"] is False
    done = client.post(f"{path}/done", headers={**headers, "If-Match": "2"}, json={})
    assert done.status_code == 200
    assert done.json()["last_done"] == str(today)
    assert done.json()["work_order"] is None

    deviations = client.get(
        f"/v1/farms/{farm.id}/maintenance-plan/deviations", headers=headers
    ).json()["deviations"]
    assert deviations[0]["what_changed"] == ["interval_days"]
    assert deviations[0]["item_name"] == "Disc filter"

    _other_farm, other_headers, _ = _owner(make_user, make_farm, auth_header, "x@agrect.app")
    assert (
        client.get(f"/v1/farms/{farm.id}/maintenance-plan", headers=other_headers).status_code
        == 404
    )
    deleted = client.delete(path, headers={**headers, "If-Match": "3"})
    assert deleted.status_code == 204


def test_season_review_and_protocols(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    from app.modules.harvest.models import HarvestBasis, HarvestEntry, HarvestQuality, HarvestUnit
    from app.modules.labour.models import Worker, WorkerKind, WorkerRole

    farm, headers, user = _owner(make_user, make_farm, auth_header, "season@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    valve, _ = _valve_ids(db, block_id)
    _irrigate(db, farm, user, block_id, valve, date(2025, 6, 2))
    copper = _product(db, farm, "Copper", ProductKind.crop_protection, None)
    _operation(
        db, farm, user, block_id, date(2025, 5, 5), OperationType.crop_protection_spray, copper, "3"
    )
    for kg, waste in (("9000", "10"), ("6000", None)):
        entry = HarvestEntry(
            farm_id=farm.id,
            block_id=block_id,
            date=date(2025, 8, 1),
            pass_no=1 if waste else 2,
            quantity=Decimal(kg),
            unit=HarvestUnit.kg,
            basis=HarvestBasis.block,
            kg=Decimal(kg),
            kg_ha=Decimal(kg) / Decimal("1.5"),
            area_ha=Decimal("1.5"),
            inputs_hash="0" * 64,
            user_id=user.id,
        )
        db.add(entry)
        db.flush()
        if waste:
            db.add(HarvestQuality(harvest_entry_id=entry.id, waste_pct=Decimal(waste)))
    db.commit()

    _create(client, block_id, headers, "empty", 2025)
    target = client.patch(
        f"/v1/blocks/{block_id}/crop-plan?season_year=2025",
        headers={**headers, "If-Match": "1"},
        json={"target_yield_kg_ha": "12000", "reason": "Last year's average"},
    )
    assert target.status_code == 200, target.text
    review = client.get(
        f"/v1/blocks/{block_id}/season-review?season_year=2025", headers=headers
    ).json()
    assert D(review["yield_kg_ha"]) == D("10000")  # 15 000 kg ÷ 1.5 ha
    assert D(review["target_yield_kg_ha"]) == D("12000")
    assert D(review["marketable_pct"]) == D("90")  # only graded entries count
    assert D(review["water_m3_ha"]) == D("10") / D("1.5")
    assert review["treatments"] == 1
    assert review["deviations"][0]["field"] == "target_yield_kg_ha"
    assert review["deviations"][0]["why"] == "Last year's average"
    assert review["next_season_plan_exists"] is False

    base = f"/v1/farms/{farm.id}/protocols"
    assert (
        client.post(base, headers=headers, json={"job": "Pruning", "rules": " "}).json()["fields"][
            "rules"
        ]
        == "protocol.rules_required"
    )
    protocol = client.post(
        base, headers=headers, json={"job": "Pruning", "rules": "Disinfect shears between rows"}
    ).json()
    worker = Worker(
        farm_id=farm.id, name="Karim", role=WorkerRole.operator, kind=WorkerKind.permanent
    )
    db.add(worker)
    db.commit()
    signed = client.post(
        f"{base}/{protocol['id']}/signoffs", headers=headers, json={"worker_id": str(worker.id)}
    ).json()
    assert signed["signoffs"][0]["worker_name"] == "Karim"
    edited = client.patch(
        f"{base}/{protocol['id']}",
        headers={**headers, "If-Match": "1"},
        json={"rules": "Disinfect shears between trees", "reason": "Fire blight found"},
    ).json()
    assert edited["signoffs"] == []  # new rules must be read again
    deviations = client.get(f"{base}/deviations", headers=headers).json()["deviations"]
    assert deviations[0]["item_name"] == "Pruning"
    assert deviations[0]["what_changed"] == ["rules"]
