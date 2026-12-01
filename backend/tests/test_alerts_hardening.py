"""Alerts hardening: evaluation never breaks a save; concurrent evaluations never collide."""

import logging
import threading
import time
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.core.errors import AppError
from app.modules.alerts import service as alerts_service
from app.modules.alerts.models import Alert, AlertSettings, AlertState
from app.modules.alerts.schemas import AlertSettingsIn
from app.modules.alerts.trigger import schedule_evaluation
from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.inputs.models import StockMove
from app.modules.operations.models import Operation
from app.modules.weather import service as weather_service
from app.modules.weather.models import FarmThresholds
from tests import test_water_balance as wb
from tests.test_operations_api import _ops_block, _owner


def _live(db: Session, farm: Farm) -> list[Alert]:
    db.expire_all()
    return list(
        db.scalars(
            select(Alert).where(Alert.farm_id == farm.id, Alert.state != AlertState.resolved)
        ).all()
    )


def _product(client: TestClient, farm: Farm, headers: dict[str, str], **extra: object):
    created = client.post(
        f"/v1/farms/{farm.id}/products",
        headers=headers,
        json={"name": "Copper", "kind": "crop_protection", "unit": "l", **extra},
    )
    assert created.status_code == 201, created.text
    return created.json()


def test_failing_evaluation_never_breaks_a_save(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "harden-fail@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    product = _product(client, farm, headers)
    calls: list[str] = []

    def broken(_db: Session, _farm: Farm, now: object = None) -> None:
        calls.append(str(_farm.id))
        raise RuntimeError("evaluation exploded")

    monkeypatch.setattr(alerts_service, "evaluate_farm", broken)
    # conftest runs Alembic in-process; its fileConfig disables loggers that already
    # exist (production runs Alembic as a separate process). Re-enable this one.
    monkeypatch.setattr(logging.getLogger("app.modules.alerts.trigger"), "disabled", False)
    caplog.set_level(logging.ERROR, logger="app.modules.alerts.trigger")

    saved = client.post(
        f"/v1/farms/{farm.id}/operations",
        headers=headers,
        json={"block_id": block_id, "type": "pruning", "date": "2026-03-10"},
    )
    assert saved.status_code == 201, saved.text
    moved = client.post(
        f"/v1/farms/{farm.id}/stock-moves",
        headers=headers,
        json={"product_id": product["id"], "date": "2026-03-01", "qty": "3", "kind": "purchase"},
    )
    assert moved.status_code == 201, moved.text

    # Both saves are stored, and the evaluation did run (after commit) and failed.
    db.expire_all()
    assert db.get(Operation, saved.json()["id"]) is not None
    assert db.get(StockMove, moved.json()["id"]) is not None
    assert calls == [str(farm.id), str(farm.id)]
    messages = [record.getMessage() for record in caplog.records]
    assert f"alert evaluation failed (farm_id={farm.id}, trigger=operation.logged)" in messages
    assert f"alert evaluation failed (farm_id={farm.id}, trigger=stock.moved)" in messages


def test_rollback_drops_and_commit_runs_the_scheduled_evaluation(
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = make_user("harden-rollback@agrect.app", "password-harden")
    farm = make_farm(user, "Rollback farm", Decimal("36.5"), Decimal("3.2"))
    calls: list[object] = []
    monkeypatch.setattr(
        alerts_service, "evaluate_farm", lambda _db, target, now=None: calls.append(target.id)
    )
    session = SessionLocal()
    try:
        schedule_evaluation(session, farm.id, "test")
        assert calls == []  # never inside the caller's transaction
        session.rollback()
        session.commit()  # nothing pending any more
        assert calls == []
        schedule_evaluation(session, farm.id, "test")
        schedule_evaluation(session, farm.id, "other")  # once per farm per commit
        session.commit()
        assert calls == [farm.id]
    finally:
        session.close()


def _concurrent_evaluations(farm_id: object, workers: int) -> list[BaseException]:
    barrier = threading.Barrier(workers)
    errors: list[BaseException] = []

    def work() -> None:
        session = SessionLocal()
        try:
            farm = session.get(Farm, farm_id)
            assert farm is not None
            barrier.wait(timeout=10)
            alerts_service.evaluate_farm(session, farm)
            session.commit()
        except BaseException as exc:  # noqa: BLE001 - collected for the assertion
            session.rollback()
            errors.append(exc)
        finally:
            session.close()

    threads = [threading.Thread(target=work) for _ in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return errors


def _setup_conditions(
    client: TestClient,
    farm: Farm,
    headers: dict[str, str],
) -> None:
    # Low stock (min 5, none on hand) and weather_stale (location, never refreshed).
    _product(client, farm, headers, min_stock="5")


def test_concurrent_evaluations_one_alert_per_key(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "harden-race@agrect.app")
    _setup_conditions(client, farm, headers)
    db.execute(Alert.__table__.delete().where(Alert.farm_id == farm.id))
    db.commit()

    assert _concurrent_evaluations(farm.id, 6) == []
    live = _live(db, farm)
    assert sorted(alert.kind for alert in live) == ["low_stock", "weather_stale"]
    assert all(count == 1 for count in Counter(alert.dedupe_key for alert in live).values())


def test_on_conflict_guards_without_the_lock(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "harden-conflict@agrect.app")
    _setup_conditions(client, farm, headers)
    db.execute(Alert.__table__.delete().where(Alert.farm_id == farm.id))
    db.commit()
    # Second guard alone: with the farm lock disabled, concurrent inserts still never collide.
    monkeypatch.setattr(alerts_service, "_lock_farm", lambda _db, _farm_id: None)

    assert _concurrent_evaluations(farm.id, 6) == []
    keys = Counter(alert.dedupe_key for alert in _live(db, farm))
    assert len(keys) == 2
    assert all(count == 1 for count in keys.values())


def test_min_stock_change_opens_and_resolves_at_once(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "harden-min@agrect.app")
    product = _product(client, farm, headers)
    bought = client.post(
        f"/v1/farms/{farm.id}/stock-moves",
        headers=headers,
        json={"product_id": product["id"], "date": "2026-03-01", "qty": "3", "kind": "purchase"},
    )
    assert bought.status_code == 201

    def low_states() -> list[AlertState]:
        db.expire_all()
        return [
            row.state
            for row in db.scalars(
                select(Alert)
                .where(Alert.farm_id == farm.id, Alert.kind == "low_stock")
                .order_by(Alert.first_seen)
            )
        ]

    assert low_states() == []
    raised = client.patch(
        f"/v1/products/{product['id']}",
        headers={**headers, "If-Match": str(product["version"])},
        json={"min_stock": "5"},
    )
    assert raised.status_code == 200, raised.text
    assert low_states() == [AlertState.open]

    lowered = client.patch(
        f"/v1/products/{product['id']}",
        headers={**headers, "If-Match": str(raised.json()["version"])},
        json={"min_stock": "2.5"},
    )
    assert lowered.status_code == 200
    assert low_states() == [AlertState.resolved]

    # A change to another field does not need an evaluation and leaves alerts as they are.
    renamed = client.patch(
        f"/v1/products/{product['id']}",
        headers={**headers, "If-Match": str(lowered.json()["version"])},
        json={"name": "Copper 50"},
    )
    assert renamed.status_code == 200
    assert low_states() == [AlertState.resolved]
    assert Decimal(str(renamed.json()["min_stock"])) == Decimal("2.5")


@pytest.mark.parametrize("saved_first", [False, True], ids=["first_save", "later_save"])
def test_concurrent_settings_saves_one_wins_nothing_half_saved(
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
    saved_first: bool,
) -> None:
    farm, _headers, _user = _owner(make_user, make_farm, auth_header, "settings-race@agrect.app")
    version = 0
    if saved_first:
        alerts_service.put_settings(db, farm, AlertSettingsIn(weather_stale_hours=6), "0")
        version = 1
    db.close()

    # The first save pauses after writing its thresholds, still inside its transaction.
    inside, release = threading.Event(), threading.Event()
    original = weather_service.apply_thresholds

    def paused(*args: object, **kwargs: object) -> FarmThresholds:
        row = original(*args, **kwargs)  # type: ignore[arg-type]
        if not inside.is_set():
            inside.set()
            release.wait(timeout=10)
        return row

    monkeypatch.setattr(weather_service, "apply_thresholds", paused)
    results: dict[str, object] = {}

    def save(name: str, frost: str, hours: int) -> None:
        session = SessionLocal()
        try:
            row = session.get(Farm, farm.id)
            assert row is not None
            body = AlertSettingsIn(frost_threshold_c=Decimal(frost), weather_stale_hours=hours)
            results[name] = alerts_service.put_settings(session, row, body, str(version))
        except AppError as exc:
            session.rollback()
            results[name] = exc
        finally:
            session.close()

    first = threading.Thread(target=save, args=("first", "-1", 12))
    second = threading.Thread(target=save, args=("second", "-3", 24))
    first.start()
    assert inside.wait(timeout=10)
    second.start()
    time.sleep(0.5)  # the second save reaches its version check while the first is open
    release.set()
    first.join(timeout=30)
    second.join(timeout=30)

    assert not isinstance(results["first"], AppError)
    conflict = results["second"]
    assert isinstance(conflict, AppError)
    assert conflict.code == "conflict.version"
    assert conflict.status_code == 409
    check = SessionLocal()
    try:
        settings = check.get(AlertSettings, farm.id)
        thresholds = check.get(FarmThresholds, farm.id)
        assert settings is not None and thresholds is not None
        assert (settings.version, settings.weather_stale_hours) == (version + 1, 12)
        assert thresholds.frost_c == Decimal("-1")
    finally:
        check.close()


def _states(db: Session, farm: Farm, kind: str) -> list[AlertState]:
    db.expire_all()
    return [
        row.state
        for row in db.scalars(
            select(Alert)
            .where(Alert.farm_id == farm.id, Alert.kind == kind)
            .order_by(Alert.first_seen)
        )
    ]


def test_deleting_a_product_resolves_its_low_stock_alert_at_once(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "harden-delete@agrect.app")
    product = _product(client, farm, headers, min_stock="5")
    assert _states(db, farm, "low_stock") == [AlertState.open]

    removed = client.delete(
        f"/v1/products/{product['id']}",
        headers={**headers, "If-Match": str(product["version"])},
    )
    assert removed.status_code == 204, removed.text
    assert _states(db, farm, "low_stock") == [AlertState.resolved]


def test_irrigation_log_and_delete_resolve_and_reopen_irrigate_soon_at_once(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "harden-irr@agrect.app")
    block_id = wb._block(client, farm, headers)
    for offset in range(-5, 0):
        wb._weather(db, farm, wb._day(offset), "40", "0", forecast=False)
    wb._weather(db, farm, wb._day(0), "1", "0", forecast=True)
    valve_ids = wb._layout_and_valves(db, farm, block_id)
    wb._soil(client, block_id, headers, wb._texture_id(db), wb._day(-5).isoformat())
    wb._settings(client, block_id, headers, kc="1")
    session = SessionLocal()
    try:
        alerts_service.evaluate_farm(session, session.get(Farm, farm.id))  # type: ignore[arg-type]
        session.commit()
    finally:
        session.close()
    assert _states(db, farm, "irrigate_soon") == [AlertState.open]

    start = datetime.combine(wb._day(-1), datetime.min.time(), tzinfo=wb._ZONE).replace(hour=8)
    logged = client.post(
        f"/v1/blocks/{block_id}/irrigation-events",
        headers=headers,
        json={"valve_ids": valve_ids, "start_at": start.isoformat(), "duration_min": 900},
    )
    assert logged.status_code == 200, logged.text
    assert _states(db, farm, "irrigate_soon") == [AlertState.resolved]

    removed = client.delete(
        f"/v1/blocks/{block_id}/irrigation-events/{logged.json()['id']}",
        headers={**headers, "If-Match": "1"},
    )
    assert removed.status_code == 204
    assert _states(db, farm, "irrigate_soon") == [AlertState.resolved, AlertState.open]


def test_maintenance_saves_open_and_resolve_maintenance_due_at_once(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "harden-maint@agrect.app")
    today = datetime.now(wb._ZONE).date()
    machine = client.post(
        f"/v1/farms/{farm.id}/machines", headers=headers, json={"type": "tractor", "name": "T1"}
    ).json()

    def overdue(task: str) -> dict[str, object]:
        created = client.post(
            f"/v1/machines/{machine['id']}/maintenance",
            headers=headers,
            json={
                "task": task,
                "interval_days": 30,
                "last_done_date": (today - timedelta(days=40)).isoformat(),
            },
        )
        assert created.status_code == 201, created.text
        return created.json()

    filters = overdue("Filters")
    assert _states(db, farm, "maintenance_due") == [AlertState.open]
    done = client.post(
        f"/v1/maintenance/{filters['id']}/done",
        headers={**headers, "If-Match": str(filters["version"])},
        json={"date": today.isoformat()},
    )
    assert done.status_code == 200, done.text
    assert _states(db, farm, "maintenance_due") == [AlertState.resolved]

    oil = overdue("Oil")
    assert _states(db, farm, "maintenance_due") == [AlertState.resolved, AlertState.open]
    removed = client.delete(
        f"/v1/maintenance/{oil['id']}", headers={**headers, "If-Match": str(oil["version"])}
    )
    assert removed.status_code == 204, removed.text
    assert _states(db, farm, "maintenance_due") == [AlertState.resolved, AlertState.resolved]
