import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Query, Response

from app.core.deps import CurrentFarm, CurrentUser, Db
from app.modules.tasks.schemas import TaskIn, TaskListOut, TaskMachineListOut, TaskOut, TaskPatch
from app.modules.tasks.service import (
    create_task,
    delete_task,
    list_task_machines,
    list_tasks,
    update_task,
)

IfMatch = Annotated[str | None, Header(alias="If-Match")]
farm_router = APIRouter(prefix="/farms/{farm_id}/tasks", tags=["tasks"])

machines_router = APIRouter(prefix="/farms/{farm_id}/task-machines", tags=["tasks"])


@machines_router.get("", response_model=TaskMachineListOut)
def read_task_machines(farm: CurrentFarm, db: Db) -> TaskMachineListOut:
    return list_task_machines(db, farm)


@farm_router.get("", response_model=TaskListOut)
def read_tasks(
    farm: CurrentFarm,
    db: Db,
    block_id: Annotated[uuid.UUID | None, Query()] = None,
    worker_id: Annotated[uuid.UUID | None, Query()] = None,
) -> TaskListOut:
    return list_tasks(db, farm, block_id, worker_id)


@farm_router.post("", response_model=TaskOut, status_code=201)
def post_task(body: TaskIn, farm: CurrentFarm, user: CurrentUser, db: Db) -> TaskOut:
    return create_task(db, farm, user, body)


@farm_router.patch("/{task_id}", response_model=TaskOut)
def patch_task(
    task_id: uuid.UUID,
    body: TaskPatch,
    farm: CurrentFarm,
    user: CurrentUser,
    db: Db,
    if_match: IfMatch = None,
) -> TaskOut:
    return update_task(db, farm, user, task_id, body, if_match)


@farm_router.delete("/{task_id}", status_code=204)
def remove_task(
    task_id: uuid.UUID, farm: CurrentFarm, user: CurrentUser, db: Db, if_match: IfMatch = None
) -> Response:
    delete_task(db, farm, user, task_id, if_match)
    return Response(status_code=204)
