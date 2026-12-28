"""The daily attendance sheet (P5a, D-136): sheet, workday times, reminder, monthly totals."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.labour import attendance as sheet
from app.modules.registry.models import RecordVersion
from tests.test_access_api import _invite, _join, _setup

DAY = "2026-03-10"
Headers = dict[str, str]
Own = Callable[[AppUser], Headers]


@pytest.fixture
def farm_owner(make_user, make_farm, auth_header: Own) -> tuple[Farm, Headers]:
    return _setup(make_user, make_farm, auth_header)


def _person(client: TestClient, farm: Farm, headers: Headers, name: str, **extra: object) -> str:
    body = {"name": name, "role": "operator", "kind": "permanent", **extra}
    created = client.post(f"/v1/farms/{farm.id}/workers", headers=headers, json=body)
    assert created.status_code == 201, created.text
    return created.json()["id"]


def _put(
    client: TestClient,
    farm: Farm,
    headers: Headers,
    items: list[dict],
    day: str = DAY,
    version: int | None = None,
):
    if version is not None:
        headers = {**headers, "If-Match": str(version)}
    return client.put(
        f"/v1/farms/{farm.id}/attendance", headers=headers, json={"date": day, "items": items}
    )


def _get(client: TestClient, farm: Farm, headers: Headers, day: str = DAY) -> dict:
    found = client.get(f"/v1/farms/{farm.id}/attendance?date={day}", headers=headers)
    assert found.status_code == 200, found.text
    return found.json()


def _workday(client: TestClient, farm: Farm, headers: Headers, **times: str | None) -> dict:
    url = f"/v1/farms/{farm.id}/workday"
    version = client.get(url, headers=headers).json()["version"]
    saved = client.put(url, headers={**headers, "If-Match": str(version)}, json=times)
    assert saved.status_code == 200, saved.text
    return saved.json()


def _rate(client: TestClient, farm: Farm, headers: Headers, **body: object) -> None:
    made = client.post(f"/v1/farms/{farm.id}/worker-rates", headers=headers, json=body)
    assert made.status_code == 201, made.text


def _month(client: TestClient, farm: Farm, headers: Headers, worker: str, month: str = "2026-03"):
    return client.get(
        f"/v1/farms/{farm.id}/people/{worker}/attendance?month={month}", headers=headers
    )


def test_everyone_active_is_on_the_sheet(client: TestClient, farm_owner) -> None:
    farm, headers = farm_owner
    no_app = _person(client, farm, headers, "Ali")
    _person(client, farm, headers, "Left", active=False)
    _join(client, _invite(client, farm, headers))

    empty = _get(client, farm, headers)
    assert (empty["version"], empty["items"], empty["filled_by_name"]) == (None, [], None)
    assert [(p["worker_name"], p["has_app"]) for p in empty["people"]] == [
        ("Ali", False),
        ("Ali Benali", True),
    ]
    everyone = [{"worker_id": p["worker_id"], "status": "present"} for p in empty["people"]]
    saved = _put(client, farm, headers, everyone)
    assert saved.status_code == 200, saved.text
    assert {i["worker_id"]: i["status"] for i in saved.json()["items"]}[no_app] == "present"
    assert len(saved.json()["items"]) == 2


def test_times_give_late_early_and_hours(client: TestClient, farm_owner) -> None:
    farm, headers = farm_owner
    ids = {name: _person(client, farm, headers, name) for name in "ABCDE"}
    times = {"workday_start": "07:30", "workday_end": "16:30", "late_after": "08:00"}
    _workday(client, farm, headers, **times)
    saved = _put(
        client,
        farm,
        headers,
        [
            {"worker_id": ids["A"], "status": "present", "arrival_time": "08:10"},
            {
                "worker_id": ids["B"],
                "status": "present",
                "arrival_time": "07:30",
                "departure_time": "15:00",
            },
            {
                "worker_id": ids["C"],
                "status": "half_day",
                "arrival_time": "12:30",
                "departure_time": "16:20",
            },
            {"worker_id": ids["D"], "status": "leave", "note": " Wedding "},
            {"worker_id": ids["E"], "status": "absent"},
        ],
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["workday"] == times
    rows = {i["worker_name"]: i for i in saved.json()["items"]}
    shown = {n: (r["late"], r["left_early"], r["hours"], r["source"]) for n, r in rows.items()}
    assert shown == {
        "A": (True, None, None, "entered"),
        "B": (False, True, "7.50", "calculated"),
        "C": (None, None, "3.83", "calculated"),
        "D": (None, None, None, "entered"),
        "E": (None, None, None, "entered"),
    }
    assert rows["A"]["arrival_time"] == "08:10" and rows["D"]["note"] == "Wedding"

    # A later change of the settings leaves the saved day as it was.
    _workday(client, farm, headers, workday_start="06:00", workday_end="14:00", late_after="09:00")
    again = _get(client, farm, headers)
    assert again["workday"] == times
    assert {i["worker_name"]: i["late"] for i in again["items"]}["A"] is True


def test_filled_by_then_edited_by(client: TestClient, db: Session, farm_owner) -> None:
    farm, headers = farm_owner
    ali = _person(client, farm, headers, "Ali")
    chief = _join(
        client,
        _invite(client, farm, headers, email="chief@example.com", actions=["set_attendance"]),
    )
    first = _put(client, farm, chief, [{"worker_id": ali, "status": "present"}]).json()
    assert (first["filled_by_name"], first["edited_by_name"], first["version"]) == (
        "Ali Benali",
        None,
        1,
    )
    absent = [{"worker_id": ali, "status": "absent"}]
    assert _put(client, farm, headers, absent).status_code == 428
    assert _put(client, farm, headers, absent, version=9).status_code == 409
    same = _put(client, farm, headers, [{"worker_id": ali, "status": "present"}], version=1).json()
    assert (same["version"], same["edited_by_name"]) == (1, None)

    edited = _put(client, farm, headers, absent, version=1).json()
    assert edited["version"] == 2
    assert edited["filled_by_name"] == "Ali Benali"
    assert edited["edited_by_name"] == "owner@agrect.app" and edited["edited_at"] is not None
    history = db.scalars(
        select(RecordVersion)
        .where(RecordVersion.entity_type == "attendance_day")
        .order_by(RecordVersion.version)
    ).all()
    assert [row.diff for row in history] == [
        {f"{ali}.status": [None, "present"]},
        {f"{ali}.status": ["present", "absent"]},
    ]


def test_sheet_errors(client: TestClient, farm_owner, make_user, make_farm, auth_header) -> None:
    farm, headers = farm_owner
    ali = _person(client, farm, headers, "Ali")
    other = make_user("other@agrect.app", "other-password")
    other_farm = make_farm(other, "Other", "35.6", "4.2")
    foreign = _person(client, other_farm, auth_header(other), "Foreign")
    tomorrow = (datetime.now(UTC) + timedelta(days=2)).date().isoformat()

    def errors(item: dict, day: str = DAY) -> dict:
        refused = _put(client, farm, headers, [{"worker_id": ali, **item}], day)
        assert refused.status_code == 422, refused.text
        return refused.json()["fields"]

    assert errors({"status": "present"}, tomorrow) == {"date": "attendance.date_in_future"}
    assert errors({"status": "leave", "arrival_time": "08:00"}) == {
        "items.0.arrival_time": "attendance.times_only_at_work"
    }
    assert errors({"status": "present", "arrival_time": "09:00", "departure_time": "08:00"}) == {
        "items.0.departure_time": "attendance.departure_before_arrival"
    }
    assert errors({}) == {"items.0.status": "attendance.status_required"}
    assert errors({"worker_id": foreign, "status": "present"}) == {
        "items": "labour.worker_not_in_farm"
    }
    twice = [{"worker_id": ali, "status": "present"}] * 2
    assert _put(client, farm, headers, twice).json()["fields"] == {
        "items": "attendance.person_twice"
    }
    assert _put(client, farm, headers, []).json()["fields"] == {
        "items": "attendance.items_required"
    }
    for item in ({"status": "late"}, {"status": "present", "arrival_time": "25:00"}):
        assert _put(client, farm, headers, [{"worker_id": ali, **item}]).status_code == 422
    assert _get(client, farm, headers)["version"] is None


def test_workday_settings(client: TestClient, farm_owner) -> None:
    farm, headers = farm_owner
    url = f"/v1/farms/{farm.id}/workday"
    before = client.get(url, headers=headers).json()
    assert (before["workday_start"], before["workday_end"], before["late_after"]) == (None,) * 3
    body = {"workday_start": "08:00", "workday_end": "16:00", "late_after": "08:15"}
    assert client.put(url, headers=headers, json=body).status_code == 428
    match = {**headers, "If-Match": str(before["version"])}
    wrong = client.put(url, headers=match, json={**body, "workday_end": "08:00"})
    assert wrong.json()["fields"]["workday_end"] == "workday.end_before_start"
    wrong = client.put(url, headers=match, json={**body, "late_after": "07:59"})
    assert wrong.json()["fields"] == {"late_after": "workday.late_outside_workday"}
    saved = client.put(url, headers=match, json=body)
    assert saved.json() == {**body, "version": before["version"] + 1}

    viewer = _join(client, _invite(client, farm, headers, parts=["farm_settings"]))
    assert client.get(url, headers=viewer).status_code == 200
    late = client.put(url, headers={**viewer, "If-Match": "1"}, json=body)
    assert late.status_code == 403


def test_today_reminder(
    client: TestClient, db: Session, farm_owner, monkeypatch: pytest.MonkeyPatch
) -> None:
    farm, headers = farm_owner  # Africa/Algiers: UTC+1
    chief = _join(
        client,
        _invite(client, farm, headers, email="chief@example.com", actions=["set_attendance"]),
    )
    team = _join(
        client,
        _invite(
            client,
            farm,
            headers,
            email="team@example.com",
            first_name="Team",
            parts=["team_tasks"],
            can_add=True,
        ),
    )
    nobody = _join(
        client, _invite(client, farm, headers, email="none@example.com", first_name="None")
    )

    def due(who: Headers, at: datetime) -> bool:
        monkeypatch.setattr(sheet, "_now", lambda: at)
        found = client.get(f"/v1/farms/{farm.id}/attendance/today", headers=who)
        assert found.status_code == 200, found.text
        return found.json()["due"]

    before, after = datetime(2026, 5, 4, 6, 59, tzinfo=UTC), datetime(2026, 5, 4, 7, 0, tzinfo=UTC)
    assert due(headers, after) is False  # no workday start set
    _workday(client, farm, headers, workday_start="08:00")
    assert (due(headers, before), due(headers, after), due(chief, after)) == (False, True, True)
    assert due(team, after) is False
    assert client.get(f"/v1/farms/{farm.id}/attendance/today", headers=nobody).status_code == 403
    person = _get(client, farm, headers, "2026-05-04")["people"][0]["worker_id"]
    done = _put(client, farm, chief, [{"worker_id": person, "status": "present"}], day="2026-05-04")
    assert done.status_code == 200, done.text
    assert (due(headers, after), due(chief, after)) == (False, False)


def test_monthly_totals_and_labour_cost(client: TestClient, farm_owner) -> None:
    farm, headers = farm_owner
    ali = _person(client, farm, headers, "Ali")
    _workday(client, farm, headers, workday_start="08:00", workday_end="16:00", late_after="08:10")
    _rate(client, farm, headers, role="operator", valid_from="2026-03-02", dzd_per_h="200")
    full = {"arrival_time": "08:00", "departure_time": "16:00"}
    for day, item in {
        "2026-02-28": {"status": "present", **full},
        "2026-03-01": {"status": "present", **full},  # before the first wage
        "2026-03-02": {"status": "present", "arrival_time": "08:30", "departure_time": "15:45"},
        "2026-03-03": {"status": "half_day", "arrival_time": "08:00", "departure_time": "12:00"},
        "2026-03-04": {"status": "present"},
        "2026-03-05": {"status": "leave"},
        "2026-03-06": {"status": "absent"},
    }.items():
        assert _put(client, farm, headers, [{"worker_id": ali, **item}], day).status_code == 200

    month = _month(client, farm, headers, ali).json()
    totals = {k: v for k, v in month["totals"].items() if not k.startswith("worker_")}
    assert totals == {
        "days_present": 3,
        "half_days": 1,
        "leave_days": 1,
        "absent_days": 1,
        "late_days": 1,
        "early_days": 1,
        "hours": "19.25",
        "days_without_hours": 1,
        "labour_dzd": "2250.0000",
        "days_without_wage": 1,
        "source": "calculated",
    }
    assert [d["date"] for d in month["days"]][0] == "2026-03-01" and len(month["days"]) == 6
    listed = client.get(
        f"/v1/farms/{farm.id}/attendance/summary?from=2026-03-01&to=2026-03-31", headers=headers
    ).json()
    assert listed["workers"] == [month["totals"]]

    # Another job, and a later wage for the same job: past days keep theirs (D-131).
    worker = client.get(f"/v1/farms/{farm.id}/workers", headers=headers).json()["workers"][0]
    changed = client.patch(
        f"/v1/workers/{ali}",
        headers={**headers, "If-Match": str(worker["version"])},
        json={"role": "mechanic", "reason": "New job"},
    )
    assert changed.status_code == 200, changed.text
    # The day that had no wage takes one that is valid on it.
    _rate(client, farm, headers, role="operator", valid_from="2026-03-01", dzd_per_h="100")
    after = _month(client, farm, headers, ali).json()["totals"]
    assert (after["labour_dzd"], after["days_without_wage"]) == ("3050.0000", 0)

    settings = client.get(f"/v1/farms/{farm.id}/cost-settings", headers=headers).json()
    off = client.put(
        f"/v1/farms/{farm.id}/cost-settings",
        headers={**headers, "If-Match": str(settings["version"])},
        json={"count_labour": False, "count_equipment": True},
    )
    assert off.status_code == 200, off.text
    fixed = _month(client, farm, headers, ali).json()
    assert fixed["labour_counted"] is False
    assert (fixed["totals"]["labour_dzd"], fixed["totals"]["hours"]) == (None, "19.25")


def test_access_to_the_sheet(
    client: TestClient, farm_owner, make_user, make_farm, auth_header: Own
) -> None:
    farm, headers = farm_owner
    ali = _person(client, farm, headers, "Ali")
    _rate(client, farm, headers, role="operator", valid_from="2026-01-01", dzd_per_h="200")
    row = {
        "worker_id": ali,
        "status": "present",
        "arrival_time": "08:00",
        "departure_time": "10:00",
    }
    assert _put(client, farm, headers, [row]).status_code == 200

    def member(email: str, **access: object) -> Headers:
        name = email.split("@")[0]
        return _join(client, _invite(client, farm, headers, email=email, last_name=name, **access))

    viewer = member("viewer@example.com", parts=["team_tasks"])
    assert _get(client, farm, viewer)["version"] == 1
    assert _put(client, farm, viewer, [row], version=1).status_code == 403
    seen = _month(client, farm, viewer, ali).json()["totals"]
    assert (seen["labour_dzd"], seen["hours"]) == (None, "2.00")
    paid = member("paid@example.com", parts=["team_tasks"], money=["wages"])
    assert _month(client, farm, paid, ali).json()["totals"]["labour_dzd"] == "400.0000"

    blocks_only = member("blocks@example.com", parts=["blocks_maps"], can_add=True)
    assert _put(client, farm, blocks_only, [row], version=1).status_code == 403
    assert _month(client, farm, blocks_only, ali).status_code == 403
    chief = member("chief@example.com", parts=["blocks_maps"], actions=["set_attendance"])
    note = {**row, "note": "Checked"}
    assert _put(client, farm, chief, [note], version=1).status_code == 200

    other = make_user("other@agrect.app", "other-password")
    other_farm = make_farm(other, "Other", "35.6", "4.2")
    stranger = auth_header(other)
    base = f"/v1/farms/{farm.id}"
    for path in (f"/attendance?date={DAY}", "/attendance/today", "/workday"):
        assert client.get(base + path, headers=stranger).status_code == 404
    assert _put(client, farm, stranger, [row], version=2).status_code == 404
    assert _month(client, farm, stranger, ali).status_code == 404
    assert _month(client, other_farm, stranger, ali).status_code == 404
    assert _month(client, farm, headers, ali, "2026-13").status_code == 422
    assert date.fromisoformat(_get(client, farm, headers)["date"]) == date(2026, 3, 10)
