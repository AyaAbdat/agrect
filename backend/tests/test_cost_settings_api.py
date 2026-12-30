"""Cost settings (D-129): dated rates, count switches, implements, jobs with tractor + implement."""

from __future__ import annotations

import runpy
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text, update
from sqlalchemy.orm import Session

from app.core.access import route_rule
from app.core.seasons import label_of
from app.modules.equipment.models import MachineUse
from app.modules.inputs.models import CostLine
from app.modules.labour.models import LabourLog, OperationWage, WorkerRole
from app.modules.registry.models import RecordVersion
from app.modules.tasks.models import FarmTask
from tests.test_access_api import OWN, _invite, _join, _setup
from tests.test_operations_api import _ops_block

TODAY = datetime.now(UTC).astimezone(ZoneInfo("Africa/Algiers")).date()
# The season today falls in (D-142: default season 1 September – 31 August).
YEAR = label_of(TODAY)


def D(value: object) -> Decimal:
    return Decimal(str(value))


def _post(client: TestClient, headers, path: str, body: dict, status: int = 201) -> dict:
    response = client.post(path, headers=headers, json=body)
    assert response.status_code == status, response.text
    return response.json()


def _patch(client: TestClient, headers, path: str, version: int, body: dict, status: int = 200):
    response = client.patch(path, headers={**headers, "If-Match": str(version)}, json=body)
    assert response.status_code == status, response.text
    return response.json()


def _machine(client: TestClient, farm, headers, name: str, **extra: object) -> dict:
    body = {"type": "tractor", "name": name, **extra}
    return _post(client, headers, f"/v1/farms/{farm.id}/machines", body)


def _worker(client: TestClient, farm, headers, name: str, role: str = "operator") -> dict:
    body = {"name": name, "role": role, "kind": "permanent"}
    return _post(client, headers, f"/v1/farms/{farm.id}/workers", body)


def _wage(client: TestClient, farm, headers, amount: str, since: str, **who: object) -> dict:
    body = {"resource": "labour_h", "valid_from": since, "dzd_per_h": amount, **who}
    return _post(client, headers, f"/v1/farms/{farm.id}/worker-rates", body)


def _running(client: TestClient, farm, headers, machine: dict, amount: str, since: str) -> dict:
    body = {
        "resource": "machine_h",
        "machine_id": machine["id"],
        "valid_from": since,
        "dzd_per_h": amount,
    }
    return _post(client, headers, f"/v1/farms/{farm.id}/machine-rates", body)


def _job(client: TestClient, farm, headers, **extra: object) -> dict:
    body = {"title": "Plough", "status": "done", "hours": "4", **extra}
    return _post(client, headers, f"/v1/farms/{farm.id}/tasks", body)


def _switches(client: TestClient, farm, headers, labour: bool, equipment: bool) -> dict:
    path = f"/v1/farms/{farm.id}/cost-settings"
    version = client.get(path, headers=headers).json()["version"]
    put = client.put(
        path,
        headers={**headers, "If-Match": str(version)},
        json={"count_labour": labour, "count_equipment": equipment},
    )
    assert put.status_code == 200, put.text
    return put.json()


def _costs(client: TestClient, headers, path: str) -> dict:
    response = client.get(path, headers=headers, params={"season": YEAR})
    assert response.status_code == 200, response.text
    return response.json()


def _hours(client: TestClient, headers, machine: dict) -> Decimal:
    detail = client.get(f"/v1/machines/{machine['id']}", headers=headers).json()
    listed = client.get(f"/v1/farms/{detail['farm_id']}/machines", headers=headers).json()
    row = next(item for item in listed["machines"] if item["id"] == machine["id"])
    assert row["current_engine_hours"] == detail["current_engine_hours"]
    return D(detail["current_engine_hours"])


@pytest.fixture
def full(client: TestClient, make_user, make_farm, auth_header: OWN) -> dict:
    """A block, Ali at 300 DZD/h, a tractor at 1000 DZD/h (500 h) and a plough at 200 DZD/h."""
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = str(_ops_block(client, farm, owner)["id"])
    ali = _worker(client, farm, owner, "Ali")
    tractor = _machine(client, farm, owner, "Tractor", engine_hours_reading="500")
    plough = _machine(
        client,
        farm,
        owner,
        "Plough",
        type="other",
        category="implement",
        working_width_m="2.40",
        wear_parts="Shares",
    )
    _wage(client, farm, owner, "300", "2020-01-01", worker_id=ali["id"])
    _running(client, farm, owner, tractor, "1000", "2020-01-01")
    _running(client, farm, owner, plough, "200", "2020-01-01")
    return {
        "farm": farm,
        "owner": owner,
        "block": block,
        "ali": ali,
        "tractor": tractor,
        "plough": plough,
    }


def _full_job(client: TestClient, full: dict, **extra: object) -> dict:
    return _job(
        client,
        full["farm"],
        full["owner"],
        **{
            "block_id": full["block"],
            "done_by_worker_id": full["ali"]["id"],
            "tractor_id": full["tractor"]["id"],
            "implement_id": full["plough"]["id"],
            **extra,
        },
    )


def test_wage_on_date_before_between_and_on_the_boundary(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    ali = _worker(client, farm, owner, "Ali")
    first, second = TODAY - timedelta(days=20), TODAY - timedelta(days=10)
    _wage(client, farm, owner, "100", first.isoformat(), worker_id=ali["id"])
    _wage(client, farm, owner, "150", second.isoformat(), worker_id=ali["id"])

    def cost(on: date) -> dict:
        job = _job(
            client, farm, owner, done_by_worker_id=ali["id"], job_date=on.isoformat(), hours="2"
        )
        return job["job"]["cost"]

    before = cost(first - timedelta(days=1))
    assert before["total_dzd"] is None and before["lines"] == []
    assert before["missing_prices"] == ["resource.labour_h"]
    assert D(cost(first)["total_dzd"]) == 200
    assert D(cost(second - timedelta(days=1))["total_dzd"]) == 200
    assert D(cost(second)["total_dzd"]) == 300
    assert D(cost(TODAY)["lines"][0]["dzd_per_h"]) == 150


def test_wage_lookup_person_then_job_then_missing(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    ali = _worker(client, farm, owner, "Ali", "mechanic")
    sara = _worker(client, farm, owner, "Sara", "mechanic")
    omar = _worker(client, farm, owner, "Omar", "scout")
    _wage(client, farm, owner, "200", "2020-01-01", role="mechanic")
    _wage(client, farm, owner, "350", "2020-01-01", worker_id=ali["id"])

    def cost(worker: dict) -> dict:
        return _job(client, farm, owner, done_by_worker_id=worker["id"], hours="1")["job"]["cost"]

    assert D(cost(ali)["total_dzd"]) == 350
    assert D(cost(sara)["total_dzd"]) == 200
    assert cost(omar)["missing_prices"] == ["resource.labour_h"]
    assert _costs(client, owner, f"/v1/farms/{farm.id}/costs")["missing_prices"] == [
        "resource.labour_h"
    ]
    # Omar becomes a mechanic: the finished task stays a scout's (D-130), a new one does not.
    _patch(client, owner, f"/v1/workers/{omar['id']}", omar["version"], {"role": "mechanic"})
    farm_costs = _costs(client, owner, f"/v1/farms/{farm.id}/costs")
    assert farm_costs["missing_prices"] == ["resource.labour_h"]
    assert D(farm_costs["total_dzd"]) == 550
    assert D(cost(omar)["total_dzd"]) == 200
    # The scouts' first rate prices the task that had none; the priced ones stay.
    _wage(client, farm, owner, "90", "2020-01-01", role="scout")
    farm_costs = _costs(client, owner, f"/v1/farms/{farm.id}/costs")
    assert farm_costs["missing_prices"] == [] and D(farm_costs["total_dzd"]) == 840


def _operation(client: TestClient, full: dict, status: int = 201, **extra: object) -> dict:
    """Ali 2 h, the tractor and the plough 2 h: 2 x (300 + 1000 + 200) = 3000 DZD."""
    body = {
        "block_id": full["block"],
        "type": "tillage",
        "date": TODAY.isoformat(),
        "labour": {"worker_ids": [full["ali"]["id"]], "hours_each": "2"},
        "machines": [
            {"machine_id": full["tractor"]["id"], "hours": "2"},
            {"machine_id": full["plough"]["id"], "hours": "2"},
        ],
        **extra,
    }
    return _post(client, full["owner"], f"/v1/farms/{full['farm'].id}/operations", body, status)


def test_operation_keeps_the_jobs_and_rates_of_its_day(
    client: TestClient, db: Session, full: dict
) -> None:
    """D-131: changing a job, a wage, a running cost or an hour price leaves past operations."""
    owner, farm = full["owner"], full["farm"]
    farm_path = f"/v1/farms/{farm.id}"
    sara = _worker(client, farm, owner, "Sara", "mechanic")
    _wage(client, farm, owner, "400", "2020-01-01", role="mechanic")
    _wage(client, farm, owner, "100", "2020-01-01", role="scout")
    helper = _worker(client, farm, owner, "Helper", "other")
    hour_price = {"resource": "labour_h", "valid_from": "2020-01-01", "dzd_per_unit": "50"}
    price = _post(client, owner, f"{farm_path}/prices", hour_price)
    people = [sara["id"], full["ali"]["id"], helper["id"]]
    operation = _operation(client, full, labour={"worker_ids": people, "hours_each": "2"})
    heads = _operation(client, full, labour={"headcount": 3, "hours_each": "2"}, machines=[])
    monday = TODAY - timedelta(days=(TODAY.weekday() + 1) % 7)

    def totals() -> tuple[Decimal, Decimal]:
        """The two operations, checked against block, farm and week review totals."""
        one, two = (
            D(client.get(f"/v1/operations/{row['id']}", headers=owner).json()["cost_dzd"])
            for row in (operation, heads)
        )
        week = client.get(
            f"{farm_path}/week-review", headers=owner, params={"week_start": monday.isoformat()}
        ).json()["farm"]["cost"]
        block = _costs(client, owner, f"/v1/blocks/{full['block']}/costs")
        whole = _costs(client, owner, f"{farm_path}/costs")
        shown = {D(week["total_dzd"]["value"]), D(block["total_dzd"]), D(whole["total_dzd"])}
        assert shown == {one + two}
        for part in (week, block, whole):
            assert part["missing_prices"] == []
        return one, two

    # 2 h x (400 + 300 + 50 + 1000 + 200), and 3 people x 2 h x 50.
    assert totals() == (3900, 300)
    _patch(client, owner, f"/v1/workers/{sara['id']}", 1, {"role": "scout"})
    edited = client.put(
        f"{farm_path}/people/{sara['id']}/access",
        headers={**owner, "If-Match": "2"},
        json={"job": "worker", "parts": []},
    )
    assert edited.status_code == 200, edited.text
    assert totals() == (3900, 300)

    for kind in ("machine-rates", "worker-rates"):
        for rate in client.get(f"{farm_path}/{kind}", headers=owner).json()["rates"]:
            path = f"/v1/{kind}/{rate['id']}"
            _patch(client, owner, path, 1, {"dzd_per_h": "7", "reason": "x"})
            assert totals() == (3900, 300)
            gone = client.delete(path, headers={**owner, "If-Match": "2"}, params={"reason": "x"})
            assert gone.status_code == 204
    _wage(client, farm, owner, "999", "2020-01-01", worker_id=sara["id"])
    _running(client, farm, owner, full["tractor"], "999", "2020-01-01")
    price_path = f"/v1/prices/{price['id']}"
    _patch(client, owner, price_path, 1, {"dzd_per_unit": "60", "reason": "x"})
    gone = client.delete(price_path, headers={**owner, "If-Match": "2"}, params={"reason": "x"})
    assert gone.status_code == 204
    assert totals() == (3900, 300)


def test_editing_an_operation_takes_current_rates_for_what_changed(
    client: TestClient, db: Session, full: dict
) -> None:
    owner, farm = full["owner"], full["farm"]
    sara = _worker(client, farm, owner, "Sara", "mechanic")
    _wage(client, farm, owner, "400", "2020-01-01", role="mechanic")
    second = _machine(client, farm, owner, "Second")
    _running(client, farm, owner, second, "2000", "2020-01-01")
    operation = _operation(client, full)
    assert D(operation["cost_dzd"]) == 3000
    earlier = TODAY - timedelta(days=10)
    today = TODAY.isoformat()
    _wage(client, farm, owner, "350", today, worker_id=full["ali"]["id"])
    _wage(client, farm, owner, "310", earlier.isoformat(), worker_id=full["ali"]["id"])
    _running(client, farm, owner, full["tractor"], "1500", today)
    _running(client, farm, owner, full["tractor"], "1100", earlier.isoformat())

    path = f"/v1/operations/{operation['id']}"
    ali, tractor, plough = full["ali"]["id"], full["tractor"]["id"], full["plough"]["id"]
    version = operation["version"]

    def edit(**body: object) -> Decimal:
        nonlocal version
        out = _patch(client, owner, path, version, {**body, "reason": "x"})
        version = out["version"]
        return D(out["cost_dzd"])

    def uses(*ids: str, hours: str = "2") -> list[dict]:
        return [{"machine_id": machine_id, "hours": hours} for machine_id in ids]

    # Notes, hours and the same people, machines and date (as the form sends them): kept.
    assert edit(notes="deep") == 3000
    same = {
        "date": today,
        "labour": {"worker_ids": [ali], "hours_each": "1"},
        "machines": uses(tractor, plough, hours="1"),
    }
    assert edit(**same) == 1500
    # Another person and another machine take their own current rates; the others keep theirs.
    assert edit(labour={"worker_ids": [ali, sara["id"]], "hours_each": "1"}) == 1900
    assert edit(machines=uses(tractor, second["id"], hours="1")) == 3700
    # Taken off and put back: valued again with current rates.
    assert edit(machines=uses(second["id"], hours="1")) == 2700
    assert edit(machines=uses(tractor, second["id"], hours="1")) == 300 + 400 + 1500 + 2000
    # Another date: every rate of that date, with the jobs stored.
    _patch(client, owner, f"/v1/workers/{sara['id']}", 1, {"role": "scout"})
    assert edit(date=earlier.isoformat()) == 310 + 400 + 1100 + 2000
    row = db.scalar(
        select(RecordVersion).where(
            RecordVersion.entity_id == operation["id"], RecordVersion.version == version
        )
    )
    assert row is not None and row.diff is not None
    assert row.diff[f"wage_dzd_per_h:{ali}"] == ["300.00", "310.00"]
    assert row.diff[f"machine_dzd_per_h:{tractor}"] == ["1500.00", "1100.00"]
    assert f"role:{sara['id']}" not in row.diff
    # People counted without names use the labour price; with no price it is missing.
    assert edit(labour={"headcount": 2, "hours_each": "1"}) == 3100
    costs = _costs(client, owner, f"/v1/blocks/{full['block']}/costs")
    assert costs["missing_prices"] == ["resource.labour_h"]


def test_a_missing_operation_rate_is_filled_once(client: TestClient, full: dict) -> None:
    owner, farm = full["owner"], full["farm"]
    omar = _worker(client, farm, owner, "Omar", "scout")
    third = _machine(client, farm, owner, "Third")
    operation = _operation(
        client,
        full,
        labour={"worker_ids": [omar["id"]], "hours_each": "1"},
        machines=[{"machine_id": third["id"], "hours": "1"}],
    )
    assert operation["cost_dzd"] is None

    def state() -> tuple[Decimal, list[str]]:
        costs = _costs(client, owner, f"/v1/blocks/{full['block']}/costs")
        return D(costs["total_dzd"]), costs["missing_prices"]

    assert state() == (0, ["resource.labour_h", "resource.machine_h"])
    # His job today does not price a day he worked as a scout.
    _wage(client, farm, owner, "400", "2020-01-01", role="mechanic")
    _patch(client, owner, f"/v1/workers/{omar['id']}", 1, {"role": "mechanic"})
    assert state() == (0, ["resource.labour_h", "resource.machine_h"])
    _wage(client, farm, owner, "90", "2020-01-01", role="scout")
    assert state() == (90, ["resource.machine_h"])
    hour_price = {"resource": "machine_h", "valid_from": "2020-01-01", "dzd_per_unit": "800"}
    _post(client, owner, f"/v1/farms/{farm.id}/prices", hour_price)
    assert state() == (890, [])
    # Its own rate comes too late: the operation already has a value.
    _running(client, farm, owner, third, "5", "2020-01-01")
    assert state() == (890, [])


def test_operation_backfill_matches_the_stored_rates(
    client: TestClient, db: Session, full: dict
) -> None:
    """0048 gives existing operations what saving them would store."""
    farm, owner = full["farm"], full["owner"]
    since = TODAY - timedelta(days=5)
    _wage(client, farm, owner, "350", since.isoformat(), worker_id=full["ali"]["id"])
    _wage(client, farm, owner, "90", since.isoformat(), role="scout")
    _running(client, farm, owner, full["tractor"], "1500", since.isoformat())
    omar = _worker(client, farm, owner, "Omar", "scout")
    third = _machine(client, farm, owner, "Third")
    for resource, start, amount in (
        ("labour_h", "2020-01-01", "50.125"),
        ("labour_h", since.isoformat(), "60"),
        ("labour_h", since.isoformat(), "65"),
        ("machine_h", since.isoformat(), "800"),
    ):
        price = {"resource": resource, "valid_from": start, "dzd_per_unit": amount}
        _post(client, owner, f"/v1/farms/{farm.id}/prices", price)
    both = {"worker_ids": [full["ali"]["id"], omar["id"]], "hours_each": "2"}
    machines = [{"machine_id": row["id"], "hours": "1"} for row in (full["tractor"], third)]
    for on in (TODAY, since - timedelta(days=1), date(2019, 12, 31)):
        day = on.isoformat()
        _operation(client, full, date=day, labour=both, machines=machines)
        _operation(client, full, date=day, labour={"headcount": 2, "hours_each": "1"}, machines=[])

    wages = select(
        OperationWage.labour_log_id,
        OperationWage.worker_id,
        OperationWage.role,
        OperationWage.dzd_per_h,
    ).order_by(OperationWage.labour_log_id, OperationWage.worker_id)
    heads = select(LabourLog.id, LabourLog.heads_dzd_per_h).order_by(LabourLog.id)
    uses = select(MachineUse.id, MachineUse.dzd_per_h).order_by(MachineUse.id)
    expected = [db.execute(read).all() for read in (wages, heads, uses)]
    assert {row.dzd_per_h for row in expected[0]} == {350, 90, 300, D("50.125"), None}
    assert {row.heads_dzd_per_h for row in expected[1]} == {65, D("50.125"), None}
    assert {row.dzd_per_h for row in expected[2]} == {1500, 800, 1000, None}

    db.execute(delete(OperationWage))
    db.execute(update(LabourLog).values(heads_dzd_per_h=None))
    db.execute(update(MachineUse).values(dzd_per_h=None))
    path = Path(__file__).parents[1] / "alembic/versions/0048_operation_rate_snapshot.py"
    migration = runpy.run_path(str(path))
    for name in ("_BACKFILL_WAGES", "_BACKFILL_HEADS", "_BACKFILL_MACHINES"):
        db.execute(text(migration[name]))
    assert [db.execute(read).all() for read in (wages, heads, uses)] == expected
    db.rollback()


def test_finished_task_keeps_the_job_and_rates_of_its_day(
    client: TestClient, db: Session, full: dict
) -> None:
    """D-130: settings changed after finishing leave the cost; marking done again takes them."""
    owner, farm = full["owner"], full["farm"]
    sara = _worker(client, farm, owner, "Sara", "mechanic")
    _wage(client, farm, owner, "400", "2020-01-01", role="mechanic")
    _wage(client, farm, owner, "100", "2020-01-01", role="scout")
    task = _full_job(client, full, done_by_worker_id=sara["id"])
    monday = TODAY - timedelta(days=(TODAY.weekday() + 1) % 7)

    def totals() -> set[Decimal]:
        listed = client.get(f"/v1/farms/{farm.id}/tasks", headers=owner).json()["tasks"]
        week = client.get(
            f"/v1/farms/{farm.id}/week-review",
            headers=owner,
            params={"week_start": monday.isoformat()},
        ).json()["farm"]
        block = _costs(client, owner, f"/v1/blocks/{full['block']}/costs")
        whole = _costs(client, owner, f"/v1/farms/{farm.id}/costs")
        assert block["missing_prices"] == whole["missing_prices"] == []
        return {
            D(listed[0]["job"]["cost"]["total_dzd"]),
            D(week["cost"]["total_dzd"]["value"]),
            D(block["total_dzd"]),
            D(whole["total_dzd"]),
        }

    # 4 h x (400 + 1000 + 200).
    assert totals() == {D(6400)}
    row = db.scalar(select(FarmTask).where(FarmTask.id == task["id"]))
    assert row is not None and row.done_role == WorkerRole.mechanic
    stored = (row.wage_dzd_per_h, row.tractor_dzd_per_h, row.implement_dzd_per_h)
    assert stored == (400, 1000, 200)

    _patch(client, owner, f"/v1/workers/{sara['id']}", sara["version"], {"role": "scout"})
    assert totals() == {D(6400)}
    rates = client.get(f"/v1/farms/{farm.id}/machine-rates", headers=owner).json()["rates"]
    ids = {rate["machine_name"]: rate["id"] for rate in rates}
    tractor_rate = f"/v1/machine-rates/{ids['Tractor']}"
    _patch(client, owner, tractor_rate, 1, {"dzd_per_h": "2000", "reason": "new cost"})
    gone = client.delete(
        f"/v1/machine-rates/{ids['Plough']}",
        headers={**owner, "If-Match": "1"},
        params={"reason": "x"},
    )
    assert gone.status_code == 204
    _wage(client, farm, owner, "999", TODAY.isoformat(), worker_id=sara["id"])
    assert totals() == {D(6400)}

    # Correcting the hours or the title keeps the rates.
    path = f"/v1/farms/{farm.id}/tasks/{task['id']}"
    edited = _patch(client, owner, path, task["version"], {"hours": "2", "title": "Deep plough"})
    assert totals() == {D(3200)}
    # Another person takes that person's rate only.
    ali = {"done_by_worker_id": full["ali"]["id"]}
    edited = _patch(client, owner, path, edited["version"], ali)
    assert totals() == {D(3000)}

    # Reopened and done again: everything is taken from today's settings.
    reopened = _patch(client, owner, path, edited["version"], {"status": "doing"})
    db.expire_all()
    assert row.done_role is None and row.wage_dzd_per_h is None and row.tractor_dzd_per_h is None
    _running(client, farm, owner, full["plough"], "250", "2020-01-01")
    again = {
        "status": "done",
        "hours": "2",
        "done_by_worker_id": sara["id"],
        "tractor_id": full["tractor"]["id"],
        "implement_id": full["plough"]["id"],
    }
    _patch(client, owner, path, reopened["version"], again)
    assert totals() == {D(2 * (999 + 2000 + 250))}
    db.expire_all()
    assert row.done_role == WorkerRole.scout


def test_new_work_date_takes_the_rates_of_that_day(client: TestClient, full: dict) -> None:
    owner, farm = full["owner"], full["farm"]
    earlier = TODAY - timedelta(days=10)
    _wage(client, farm, owner, "350", TODAY.isoformat(), worker_id=full["ali"]["id"])
    task = _job(client, farm, owner, done_by_worker_id=full["ali"]["id"], hours="1")
    assert D(task["job"]["cost"]["total_dzd"]) == 350
    path = f"/v1/farms/{farm.id}/tasks/{task['id']}"
    moved = _patch(client, owner, path, task["version"], {"job_date": earlier.isoformat()})
    assert D(moved["job"]["cost"]["total_dzd"]) == 300


def test_task_done_without_hours_keeps_the_job(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    sara = _worker(client, farm, owner, "Sara", "mechanic")
    _wage(client, farm, owner, "400", "2020-01-01", role="mechanic")
    _wage(client, farm, owner, "100", "2020-01-01", role="scout")
    task = _job(client, farm, owner, done_by_worker_id=sara["id"], hours=None)
    assert task["job"] is None
    _patch(client, owner, f"/v1/workers/{sara['id']}", sara["version"], {"role": "scout"})
    path = f"/v1/farms/{farm.id}/tasks/{task['id']}"
    later = _patch(client, owner, path, task["version"], {"hours": "1"})
    assert D(later["job"]["cost"]["total_dzd"]) == 400


def test_migration_backfill_matches_the_stored_rates(
    client: TestClient, db: Session, full: dict
) -> None:
    """0047 gives existing finished tasks what marking them done would store."""
    farm, owner = full["farm"], full["owner"]
    since = TODAY - timedelta(days=5)
    _wage(client, farm, owner, "350", since.isoformat(), worker_id=full["ali"]["id"])
    _wage(client, farm, owner, "500", "2020-01-01", role="owner")
    _running(client, farm, owner, full["tractor"], "1500", since.isoformat())
    omar = _worker(client, farm, owner, "Omar", "scout")
    _full_job(client, full)
    _full_job(client, full, job_date=(since - timedelta(days=1)).isoformat())
    _full_job(client, full, job_date="2019-12-31")
    _full_job(client, full, done_by_worker_id=None, implement_id=None)
    _full_job(client, full, done_by_worker_id=omar["id"], tractor_id=None)
    _job(client, farm, owner, hours=None)
    _job(client, farm, owner, status="todo", hours=None)

    columns = (
        FarmTask.done_role,
        FarmTask.wage_dzd_per_h,
        FarmTask.tractor_dzd_per_h,
        FarmTask.implement_dzd_per_h,
    )
    read = select(FarmTask.id, *columns).order_by(FarmTask.id)
    expected = db.execute(read).all()
    assert len({row[1:] for row in expected}) == 7
    db.execute(update(FarmTask).values(dict.fromkeys(columns)))
    path = Path(__file__).parents[1] / "alembic/versions/0047_task_rate_snapshot.py"
    migration = runpy.run_path(str(path))
    db.execute(text(migration["_BACKFILL_ROLE"]))
    db.execute(text(migration["_BACKFILL_WAGE"]))
    for item in ("tractor", "implement"):
        db.execute(text(migration["_BACKFILL_MACHINE"].format(item=item)))
    assert db.execute(read).all() == expected
    db.rollback()


def test_reopening_moves_the_meter_back_and_forward_with_history(
    client: TestClient, db: Session, full: dict
) -> None:
    owner, tractor = full["owner"], full["tractor"]
    task = _full_job(client, full)
    assert _hours(client, owner, tractor) == 504
    path = f"/v1/farms/{full['farm'].id}/tasks/{task['id']}"
    reopened = _patch(client, owner, path, task["version"], {"status": "doing"})
    assert _hours(client, owner, tractor) == 500
    again = {"status": "done", "hours": "4", "tractor_id": tractor["id"]}
    _patch(client, owner, path, reopened["version"], again)
    assert _hours(client, owner, tractor) == 504
    rows = db.scalars(
        select(RecordVersion)
        .where(RecordVersion.entity_type == "task_job", RecordVersion.entity_id == task["id"])
        .order_by(RecordVersion.version)
    ).all()
    moves = [(row.diff["hours"], row.diff["tractor_id"]) for row in rows if row.diff]
    assert moves == [
        ([None, "4"], [None, tractor["id"]]),
        (["4.00", None], [tractor["id"], None]),
        ([None, "4"], [None, tractor["id"]]),
    ]
    assert rows[1].diff is not None and rows[1].diff["tractor_dzd_per_h"] == ["1000.00", None]


def test_job_costs_each_rate_and_moves_the_tractor_meter(client: TestClient, full: dict) -> None:
    owner, farm = full["owner"], full["farm"]
    tasks = f"/v1/farms/{farm.id}/tasks"
    task = _full_job(client, full)
    job = task["job"]
    assert job["date"] == TODAY.isoformat() and D(job["hours"]) == 4
    assert job["tractor"]["name"] == "Tractor" and job["implement"]["name"] == "Plough"
    assert [(row["item"], D(row["dzd"])) for row in job["cost"]["lines"]] == [
        ("person", 1200),
        ("tractor", 4000),
        ("implement", 800),
    ]
    assert D(job["cost"]["total_dzd"]) == 6000
    # The reading and the job are of the same day: the job was logged after it.
    assert _hours(client, owner, full["tractor"]) == 504

    block = _costs(client, owner, f"/v1/blocks/{full['block']}/costs")
    assert D(block["total_dzd"]) == 6000
    assert D(block["by_source"]["machine"]) == 4800
    assert [(row["title"], D(row["dzd"])) for row in block["by_job"]] == [("Plough", 6000)]

    # Hours changed: the meter and the costs follow by the difference.
    path = f"{tasks}/{task['id']}"
    edited = _patch(client, owner, path, task["version"], {"hours": "6.5"})
    assert D(edited["job"]["cost"]["total_dzd"]) == 9750
    assert _hours(client, owner, full["tractor"]) == D("506.5")

    # Reopened: no job left, the hours leave the meter and the costs.
    reopened = _patch(client, owner, path, edited["version"], {"status": "doing"})
    assert reopened["job"] is None
    assert _hours(client, owner, full["tractor"]) == 500
    assert D(_costs(client, owner, f"/v1/blocks/{full['block']}/costs")["total_dzd"]) == 0

    done = _patch(
        client,
        owner,
        path,
        reopened["version"],
        {"status": "done", "hours": "1", "tractor_id": full["tractor"]["id"]},
    )
    assert _hours(client, owner, full["tractor"]) == 501
    deleted = client.delete(path, headers={**owner, "If-Match": str(done["version"])})
    assert deleted.status_code == 204
    assert _hours(client, owner, full["tractor"]) == 500


def test_job_history_keeps_old_values(client: TestClient, db: Session, full: dict) -> None:
    task = _full_job(client, full)
    path = f"/v1/farms/{full['farm'].id}/tasks/{task['id']}"
    _patch(client, full["owner"], path, task["version"], {"status": "todo"})
    rows = db.scalars(
        select(RecordVersion)
        .where(RecordVersion.entity_type == "task_job")
        .order_by(RecordVersion.version)
    ).all()
    assert [row.version for row in rows] == [1, 2]
    assert rows[1].diff is not None and rows[1].diff["hours"] == ["4.00", None]
    assert rows[1].diff["tractor_id"] == [full["tractor"]["id"], None]


def test_meter_with_dated_readings(client: TestClient, full: dict) -> None:
    """A job before the reading is already in it; a later one is added."""
    owner, farm = full["owner"], full["farm"]
    tractor = _machine(
        client,
        farm,
        owner,
        "Second",
        engine_hours_reading="100",
        reading_date=(TODAY - timedelta(days=5)).isoformat(),
    )
    for days, expected in ((6, 100), (4, 104), (0, 108)):
        on = (TODAY - timedelta(days=days)).isoformat()
        _job(client, farm, owner, tractor_id=tractor["id"], job_date=on)
        assert _hours(client, owner, tractor) == expected
    detail = client.get(f"/v1/machines/{tractor['id']}", headers=owner).json()
    serviced = _patch(
        client,
        owner,
        f"/v1/machines/{tractor['id']}",
        detail["version"],
        {"next_service_h": "108"},
    )
    assert D(serviced["next_service_h"]) == 108
    detail = client.get(f"/v1/machines/{tractor['id']}", headers=owner).json()
    assert detail["next_service_due"] is True
    assert (
        client.get(f"/v1/machines/{full['tractor']['id']}", headers=owner).json()[
            "next_service_due"
        ]
        is None
    )


def test_job_validation(
    client: TestClient, full: dict, make_user, make_farm, auth_header: OWN
) -> None:
    owner, farm = full["owner"], full["farm"]
    path = f"/v1/farms/{farm.id}/tasks"
    tomorrow = (TODAY + timedelta(days=1)).isoformat()
    cases = [
        ({"status": "todo", "hours": "2"}, "hours", "task.job_only_when_done"),
        ({"tractor_id": full["tractor"]["id"]}, "hours", "task.hours_required"),
        ({"hours": "2", "tractor_id": full["plough"]["id"]}, "tractor_id", "task.not_powered"),
        (
            {"hours": "2", "implement_id": full["tractor"]["id"]},
            "implement_id",
            "task.not_implement",
        ),
        ({"hours": "2", "job_date": tomorrow}, "job_date", "task.date_in_future"),
    ]
    for extra, field, code in cases:
        body = {"title": "x", "status": "done", **extra}
        refused = _post(client, owner, path, body, 422)
        assert refused["fields"][field] == code
    for hours in ("0", "-1"):
        _post(client, owner, path, {"title": "x", "status": "done", "hours": hours}, 422)

    other_owner = make_user("second@agrect.app", "owner-password")
    other = make_farm(other_owner, "Other", "35.6", "4.2")
    foreign = _machine(client, other, auth_header(other_owner), "Foreign")
    body = {"title": "x", "status": "done", "hours": "1", "tractor_id": foreign["id"]}
    refused = _post(client, owner, path, body, 422)
    assert refused["fields"]["tractor_id"] == "equipment.machine_not_in_farm"


def test_switches_leave_labour_and_equipment_out_of_every_total(
    client: TestClient, db: Session, full: dict
) -> None:
    owner, farm = full["owner"], full["farm"]
    task = _full_job(client, full)
    fuel = {"resource": "fuel_l", "valid_from": "2020-01-01", "dzd_per_unit": "30"}
    _post(client, owner, f"/v1/farms/{farm.id}/prices", fuel)
    operation = _post(
        client,
        owner,
        f"/v1/farms/{farm.id}/operations",
        {
            "block_id": full["block"],
            "type": "tillage",
            "date": TODAY.isoformat(),
            "labour": {"worker_ids": [full["ali"]["id"]], "hours_each": "2"},
            "machines": [{"machine_id": full["tractor"]["id"], "hours": "2", "fuel_l": "10"}],
        },
    )
    # 2 h x 300 + 2 h x 1000 + 10 L x 30.
    assert D(operation["cost_dzd"]) == 2900
    block_path, farm_path = f"/v1/blocks/{full['block']}/costs", f"/v1/farms/{farm.id}/costs"
    monday = TODAY - timedelta(days=(TODAY.weekday() + 1) % 7)

    def totals() -> list[Decimal]:
        block, whole = _costs(client, owner, block_path), _costs(client, owner, farm_path)
        week = client.get(
            f"/v1/farms/{farm.id}/week-review",
            headers=owner,
            params={"week_start": monday.isoformat()},
        ).json()["farm"]
        journal = client.get(f"/v1/blocks/{full['block']}/journal", headers=owner).json()
        listed = client.get(f"/v1/farms/{farm.id}/tasks", headers=owner).json()["tasks"]
        flags = {
            (part["labour_counted"], part["equipment_counted"])
            for part in (block, whole, week["cost"], listed[0]["job"]["cost"])
        }
        assert len(flags) == 1
        assert block["missing_prices"] == whole["missing_prices"] == []
        item = next(row for row in journal["items"] if row["kind"] == "operation")
        return [
            D(block["total_dzd"]),
            D(whole["total_dzd"]),
            D(item["cost_dzd"]),
            D(week["cost"]["total_dzd"]["value"]),
            D(listed[0]["job"]["cost"]["total_dzd"] or 0),
        ]

    assert totals() == [8900, 8900, 2900, 8900, 6000]
    _switches(client, farm, owner, labour=False, equipment=True)
    assert totals() == [7100, 7100, 2300, 7100, 4800]
    assert "labour" not in _costs(client, owner, block_path)["by_source"]
    _switches(client, farm, owner, labour=True, equipment=False)
    # The diesel of the operation stays: only the running cost is fixed.
    assert totals() == [2100, 2100, 900, 2100, 1200]
    _switches(client, farm, owner, labour=False, equipment=False)
    assert totals() == [300, 300, 300, 300, 0]

    # Hours are still recorded, the meter still moves and the rates are kept.
    more = _full_job(client, full, hours="3")
    assert D(more["job"]["hours"]) == 3 and more["job"]["cost"]["lines"] == []
    assert more["job"]["cost"]["missing_prices"] == []
    assert _hours(client, owner, full["tractor"]) >= 507
    assert len(client.get(f"/v1/farms/{farm.id}/worker-rates", headers=owner).json()["rates"]) == 1
    _switches(client, farm, owner, labour=True, equipment=True)
    assert totals()[0] == 8900 + 4500
    assert task["job"]["cost"]["labour_counted"] is True
    stored = db.scalars(select(CostLine).where(CostLine.farm_id == farm.id)).all()
    assert all(line.dzd > 0 for line in stored)


def test_switch_versions_and_history(client: TestClient, db: Session, full: dict) -> None:
    owner, farm = full["owner"], full["farm"]
    path = f"/v1/farms/{farm.id}/cost-settings"
    body = {"count_labour": False, "count_equipment": True}
    assert client.put(path, headers=owner, json=body).status_code == 428
    stale = client.put(path, headers={**owner, "If-Match": "99"}, json=body)
    assert stale.status_code == 409
    saved = _switches(client, farm, owner, labour=False, equipment=True)
    assert saved["count_labour"] is False
    row = db.scalar(select(RecordVersion).where(RecordVersion.entity_type == "cost_settings"))
    assert row is not None and row.diff == {"count_labour": [True, False]}


def test_job_without_block_is_a_farm_cost(client: TestClient, full: dict) -> None:
    _full_job(client, full, block_id=None)
    whole = _costs(client, full["owner"], f"/v1/farms/{full['farm'].id}/costs")
    assert D(whole["total_dzd"]) == 6000
    assert D(whole["without_block"]["total_dzd"]) == 6000
    assert all(D(row["total_dzd"]) == 0 for row in whole["blocks"])


def test_operation_people_with_and_without_a_rate(client: TestClient, full: dict) -> None:
    """A person without a rate falls back to the farm's hour price; none at all is missing."""
    owner, farm = full["owner"], full["farm"]
    omar = _worker(client, farm, owner, "Omar", "scout")
    body = {
        "block_id": full["block"],
        "type": "tillage",
        "date": TODAY.isoformat(),
        "labour": {"worker_ids": [full["ali"]["id"], omar["id"]], "hours_each": "2"},
    }
    created = _post(client, owner, f"/v1/farms/{farm.id}/operations", body)
    assert D(created["cost_dzd"]) == 600
    path = f"/v1/blocks/{full['block']}/costs"
    assert _costs(client, owner, path)["missing_prices"] == ["resource.labour_h"]
    price = {"resource": "labour_h", "valid_from": "2020-01-01", "dzd_per_unit": "100"}
    _post(client, owner, f"/v1/farms/{farm.id}/prices", price)
    costs = _costs(client, owner, path)
    assert D(costs["total_dzd"]) == 800 and costs["missing_prices"] == []


def test_rate_edit_delete_and_rules(client: TestClient, full: dict) -> None:
    owner, farm = full["owner"], full["farm"]
    _full_job(client, full)
    total = f"/v1/farms/{farm.id}/costs"
    rates = client.get(f"/v1/farms/{farm.id}/machine-rates", headers=owner).json()["rates"]
    rate = next(row for row in rates if row["machine_name"] == "Tractor")
    path = f"/v1/machine-rates/{rate['id']}"

    assert client.patch(path, headers=owner, json={"dzd_per_h": "1"}).status_code == 428
    no_reason = _patch(client, owner, path, 1, {"dzd_per_h": "500"}, 422)
    assert no_reason["fields"]["reason"] == "record.reason_required"
    changed = _patch(client, owner, path, 1, {"dzd_per_h": "500", "reason": "typo"})
    assert changed["version"] == 2
    # The finished task keeps its rate (D-130); the next one takes the new one.
    assert D(_costs(client, owner, total)["total_dzd"]) == 6000
    assert D(_full_job(client, full)["job"]["cost"]["total_dzd"]) == 4000
    _patch(client, owner, path, 1, {"dzd_per_h": "500", "reason": "x"}, 409)

    duplicate = {
        "machine_id": full["tractor"]["id"],
        "valid_from": "2020-01-01",
        "dzd_per_h": "1",
    }
    refused = _post(client, owner, f"/v1/farms/{farm.id}/machine-rates", duplicate, 422)
    assert refused["fields"]["valid_from"] == "rate.date_taken"
    zero = {**duplicate, "valid_from": "2021-01-01", "dzd_per_h": "0"}
    _post(client, owner, f"/v1/farms/{farm.id}/machine-rates", zero, 422)
    wages = f"/v1/farms/{farm.id}/worker-rates"
    base = {"valid_from": "2021-01-01", "dzd_per_h": "10"}
    for who in ({}, {"worker_id": full["ali"]["id"], "role": "scout"}):
        both = _post(client, owner, wages, {**base, **who}, 422)
        assert both["fields"]["worker_id"] == "rate.person_or_job"

    gone = client.delete(path, headers={**owner, "If-Match": "2"}, params={"reason": "sold"})
    assert gone.status_code == 204
    costs = _costs(client, owner, total)
    assert D(costs["total_dzd"]) == 10000 and costs["missing_prices"] == []
    unrated = _full_job(client, full)["job"]["cost"]
    assert D(unrated["total_dzd"]) == 2000
    assert unrated["missing_prices"] == ["resource.machine_h"]


def test_implement_has_no_engine_or_fuel(client: TestClient, full: dict) -> None:
    owner, farm = full["owner"], full["farm"]
    machines = f"/v1/farms/{farm.id}/machines"
    code = "equipment.implement_no_engine"
    for field, value in (
        ("fuel_type", "diesel"),
        ("engine_hours_reading", "10"),
        ("reading_date", "2026-01-01"),
        ("next_service_h", "250"),
    ):
        body = {"type": "other", "name": "X", "category": "implement", field: value}
        assert _post(client, owner, machines, body, 422)["fields"] == {field: code}
    plough = full["plough"]
    path = f"/v1/machines/{plough['id']}"
    assert _patch(client, owner, path, 1, {"fuel_type": "diesel"}, 422)["fields"] == {
        "fuel_type": code
    }
    refuel = {"kind": "refuel", "date": TODAY.isoformat(), "fuel_l": "10"}
    assert _post(client, owner, f"{path}/upkeep", refuel, 422)["fields"]["fuel_l"] == code
    operation = {
        "block_id": full["block"],
        "type": "tillage",
        "date": TODAY.isoformat(),
        "machines": [{"machine_id": plough["id"], "hours": "1", "fuel_l": "3"}],
    }
    refused = _post(client, owner, f"/v1/farms/{farm.id}/operations", operation, 422)
    assert refused["fields"]["machines.fuel_l"] == code
    wide = {"type": "tractor", "name": "Y", "working_width_m": "3"}
    assert _post(client, owner, machines, wide, 422)["fields"] == {
        "working_width_m": "equipment.width_only_implement"
    }
    # Its details are saved; an existing machine is powered; used machines keep their category.
    assert D(plough["working_width_m"]) == D("2.4") and plough["wear_parts"] == "Shares"
    assert full["tractor"]["category"] == "powered"
    _full_job(client, full)
    held = _patch(client, owner, path, 1, {"category": "powered"}, 422)
    assert held["fields"]["category"] == "equipment.category_in_use"
    in_use = client.delete(path, headers={**owner, "If-Match": "1"})
    assert in_use.status_code == 409 and in_use.json()["code"] == "equipment.machine_in_use"
    ali = client.delete(f"/v1/workers/{full['ali']['id']}", headers={**owner, "If-Match": "1"})
    assert ali.status_code == 409


def test_amounts_hidden_without_the_money_switch(client: TestClient, full: dict) -> None:
    owner, farm = full["owner"], full["farm"]
    tractor = f"/v1/machines/{full['tractor']['id']}"
    _patch(client, owner, tractor, 1, {"purchase_dzd": "5000000"})
    _full_job(client, full)
    parts = ["team_tasks", "farm_settings", "pivots_gensets", "growth_harvest", "blocks_maps"]
    base = f"/v1/farms/{farm.id}"

    def seen(headers) -> dict:
        def get(path: str) -> dict:
            response = client.get(path, headers=headers)
            assert response.status_code == 200, response.text
            return response.json()

        cost = get(f"{base}/tasks")["tasks"][0]["job"]["cost"]
        week = client.get(
            f"{base}/week-review",
            headers=headers,
            params={"week_start": (TODAY - timedelta(days=(TODAY.weekday() + 1) % 7)).isoformat()},
        ).json()["farm"]["cost"]
        by_source = _costs(client, headers, f"{base}/costs")["without_block"]
        assert by_source is None
        block = _costs(client, headers, f"/v1/blocks/{full['block']}/costs")
        return {
            "person": cost["lines"][0]["dzd"],
            "person_rate": cost["lines"][0]["dzd_per_h"],
            "tractor": cost["lines"][1]["dzd"],
            "total": cost["total_dzd"],
            "wage": get(f"{base}/worker-rates")["rates"][0]["dzd_per_h"],
            "running": get(f"{base}/machine-rates")["rates"][0]["dzd_per_h"],
            "purchase": get(tractor)["purchase_dzd"],
            "block_labour": block["by_source"]["labour"],
            "week_labour": week["by_category"]["labour"],
            "week_machine": week["by_category"]["machine"],
        }

    assert None not in seen(owner).values()
    none = _join(client, _invite(client, farm, owner, parts=parts, can_add=True))
    assert set(seen(none).values()) == {None}
    wages = _join(
        client,
        _invite(
            client, farm, owner, email="w@example.com", parts=parts, money=["wages"], can_add=True
        ),
    )
    shown = seen(wages)
    visible = {key for key, value in shown.items() if value is not None}
    assert visible == {"person", "person_rate", "wage", "block_labour", "week_labour"}

    # Writes that set or change a hidden amount are refused, with or without an amount sent.
    rate = client.get(f"{base}/machine-rates", headers=owner).json()["rates"][0]
    body = {
        "resource": "machine_h",
        "machine_id": full["tractor"]["id"],
        "valid_from": "2022-01-01",
        "dzd_per_h": "5",
    }
    assert _post(client, wages, f"{base}/machine-rates", body, 403)["code"] == "money.forbidden"
    deleted = client.delete(
        f"/v1/machine-rates/{rate['id']}",
        headers={**wages, "If-Match": "1"},
        params={"reason": "x"},
    )
    assert deleted.status_code == 403 and deleted.json()["code"] == "money.forbidden"
    wiped = _patch(client, wages, tractor, 2, {"purchase_dzd": None}, 403)
    assert wiped["code"] == "money.forbidden"
    _patch(client, wages, tractor, 2, {"wear_parts": "Belts"})
    allowed = {"resource": "labour_h", "role": "scout", "valid_from": "2022-01-01"}
    _post(client, wages, f"{base}/worker-rates", {**allowed, "dzd_per_h": "5"})


def test_access_and_scoping(
    client: TestClient, full: dict, make_user, make_farm, auth_header: OWN
) -> None:
    owner, farm = full["owner"], full["farm"]
    base = f"/v1/farms/{farm.id}"
    assert route_rule("/v1/farms/{farm_id}/machine-rates") == ("farm_settings", None)
    assert route_rule("/v1/farms/{farm_id}/cost-settings") == ("any", "farm_settings")
    paths = ("cost-settings", "machine-rates", "worker-rates", "task-machines")

    stranger = auth_header(make_user("stranger@agrect.app", "owner-password"))
    for path in paths:
        assert client.get(f"{base}/{path}", headers=stranger).status_code == 404
    rate = client.get(f"{base}/worker-rates", headers=owner).json()["rates"][0]
    foreign = client.patch(
        f"/v1/worker-rates/{rate['id']}",
        headers={**stranger, "If-Match": "1"},
        json={"dzd_per_h": "1", "reason": "x"},
    )
    assert foreign.status_code == 404

    # Without farm settings: the switches are readable, the rates are not.
    staff = _join(client, _invite(client, farm, owner, parts=["blocks_maps"], can_add=True))
    assert client.get(f"{base}/cost-settings", headers=staff).status_code == 200
    for path in ("machine-rates", "worker-rates", "task-machines"):
        assert client.get(f"{base}/{path}", headers=staff).status_code == 403
    switches = {"count_labour": False, "count_equipment": False}

    viewer = _join(
        client,
        _invite(
            client,
            farm,
            owner,
            email="v@example.com",
            parts=["farm_settings", "team_tasks"],
            money=["wages", "fuel_genset"],
        ),
    )
    assert client.get(f"{base}/worker-rates", headers=viewer).status_code == 200
    for headers in (staff, viewer):
        put = client.put(
            f"{base}/cost-settings", headers={**headers, "If-Match": "1"}, json=switches
        )
        assert put.status_code == 403
    wage = {
        "resource": "labour_h",
        "role": "scout",
        "valid_from": "2022-01-01",
        "dzd_per_h": "5",
    }
    assert _post(client, viewer, f"{base}/worker-rates", wage, 403)["code"] == "access.denied"
    job = {"title": "x", "status": "done", "hours": "1"}
    _post(client, viewer, f"{base}/tasks", job, 403)
