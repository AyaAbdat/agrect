"""Team tasks: create, filter, move between columns with If-Match, overdue, scoping."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.labour.models import Worker, WorkerKind, WorkerRole
from tests.test_operations_api import _ops_block, _owner

ZONE = ZoneInfo("Africa/Algiers")


def test_tasks_board(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "tasks@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    worker = Worker(farm_id=farm.id, name="Nadia", role=WorkerRole.scout, kind=WorkerKind.permanent)
    db.add(worker)
    db.commit()
    today = datetime.now(UTC).astimezone(ZONE).date()
    base = f"/v1/farms/{farm.id}/tasks"

    assert client.post(base, headers=headers, json={"title": "  "}).json()["fields"]["title"] == (
        "task.title_required"
    )
    late = client.post(
        base,
        headers=headers,
        json={
            "title": "Check traps",
            "block_id": block_id,
            "worker_id": str(worker.id),
            "due_on": str(today - timedelta(days=1)),
        },
    )
    assert late.status_code == 201, late.text
    task = late.json()
    assert task["status"] == "todo"
    assert task["overdue"] is True
    assert task["block_name"] == "North"
    assert task["worker_name"] == "Nadia"
    client.post(base, headers=headers, json={"title": "Order fertiliser"})

    assert len(client.get(base, headers=headers).json()["tasks"]) == 2
    mine = client.get(f"{base}?worker_id={worker.id}", headers=headers).json()["tasks"]
    assert [row["title"] for row in mine] == ["Check traps"]

    path = f"{base}/{task['id']}"
    assert (
        client.patch(
            path, headers={**headers, "If-Match": "5"}, json={"status": "doing"}
        ).status_code
        == 409
    )
    doing = client.patch(
        path, headers={**headers, "If-Match": "1"}, json={"status": "doing"}
    ).json()
    assert doing["status"] == "doing"
    done = client.patch(path, headers={**headers, "If-Match": "2"}, json={"status": "done"}).json()
    assert done["status"] == "done"
    assert done["done_at"] is not None
    assert done["overdue"] is False

    _other, other_headers, _ = _owner(make_user, make_farm, auth_header, "other-tasks@agrect.app")
    assert client.get(base, headers=other_headers).status_code == 404
    foreign = client.post(
        f"/v1/farms/{_other.id}/tasks",
        headers=other_headers,
        json={"title": "x", "block_id": block_id},
    )
    assert foreign.status_code == 404
    assert client.delete(path, headers={**headers, "If-Match": "3"}).status_code == 204
