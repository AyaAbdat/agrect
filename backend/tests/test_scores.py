"""Plan-vs-actual scores: week formula, soil share, weighting, bands, farm endpoint (D-116)."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.plans.models import CropPlan, CropPlanWeek
from app.modules.scores import calc
from tests.test_operations_api import _ops_block, _owner, _valve_ids
from tests.test_timeline_api import _irrigate

D = Decimal


def test_week_score() -> None:
    assert calc.week_score(D(10), D(10)) == D(100)
    assert calc.week_score(D(10), D(8)) == D(80)  # 20 % under plan
    assert calc.week_score(D(10), D(13)) == D(70)  # 30 % over plan
    assert calc.week_score(D(10), D(25)) == D(0)  # floored at 0
    assert calc.week_score(D(10), None) == D(0)  # planned, nothing done
    assert calc.week_score(D(0), None) == D(100)
    assert calc.week_score(D(0), D(2)) == D(0)
    assert calc.week_score(None, D(5)) is None


def test_crop_soil_weighting_and_bands() -> None:
    plan = calc.WeekPlan(date(2026, 3, 2), None, D(10), D(4), None)
    got = calc.WeekActual(None, D(9), D(4), D(3))
    assert calc.crop_week(plan, got) == D(95)  # mean of 90 and 100; K not planned
    assert calc.soil_share(["ok", "ok", "irrigate_soon", "no_data"]) == D(200) / D(3)
    assert calc.soil_share(["no_data"]) is None
    assert calc.weighted([(D(90), D(3)), (D(60), D(1))]) == D("82.5")
    assert calc.weighted([(D(90), D(3)), (D(60), None)]) == D(75)
    assert calc.weighted([(None, D(2))]) is None
    assert [calc.band(D(x)) for x in ("80", "79.9", "65", "64.9")] == [
        "green",
        "amber",
        "amber",
        "red",
    ]
    weeks = calc.weeks_before(date(2026, 6, 17))  # a Wednesday; weeks start on Sunday (D-140)
    assert weeks[-1] == date(2026, 6, 7)
    assert weeks[0] == date(2026, 4, 19)
    assert len(weeks) == 8


def test_farm_scores_endpoint(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, user = _owner(make_user, make_farm, auth_header, "scores@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    empty = client.get(f"/v1/farms/{farm.id}/scores", headers=headers)
    assert empty.status_code == 200, empty.text
    assert empty.json()["farm"]["score"] is None
    assert empty.json()["blocks"][0]["has_plan"] is False

    today = datetime.now(UTC).astimezone(ZoneInfo(farm.timezone)).date()
    weeks = calc.weeks_before(today)
    plan = CropPlan(farm_id=farm.id, block_id=block_id, season_year=weeks[-1].year)
    db.add(plan)
    db.flush()
    db.add(CropPlanWeek(plan_id=plan.id, week_start=weeks[-1], irrigation_mm=D(10)))
    valve, _ = _valve_ids(db, block_id)
    _irrigate(db, farm, user, block_id, valve, weeks[-1] + timedelta(days=1))  # 5 mm
    db.commit()

    body = client.get(f"/v1/farms/{farm.id}/scores", headers=headers).json()
    row = body["blocks"][0]
    assert row["has_plan"] is True
    assert Decimal(row["water"]) == D(50)  # 5 mm of 10 planned
    assert row["crop"] is None
    assert Decimal(body["farm"]["water"]) == D(50)
    assert body["farm"]["band"] == "red"
    assert len(body["weeks"]) == 8
    assert Decimal(body["weeks"][-1]["water"]) == D(50)
    assert body["weeks"][0]["score"] is None

    _o, other_headers, _ = _owner(make_user, make_farm, auth_header, "other-scores@agrect.app")
    assert client.get(f"/v1/farms/{farm.id}/scores", headers=other_headers).status_code in (
        403,
        404,
    )
