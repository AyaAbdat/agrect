import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Response

from app.core.deps import CurrentBlock, CurrentUser, Db
from app.modules.pests.schemas import CountIn, TrapDetailOut, TrapIn, TrapListOut, TrapPatch
from app.modules.pests.service import (
    add_count,
    create_trap,
    delete_count,
    delete_trap,
    get_trap,
    list_traps,
    update_trap,
)

IfMatch = Annotated[str | None, Header(alias="If-Match")]
blocks_router = APIRouter(prefix="/blocks/{block_id}/traps", tags=["pests"])


@blocks_router.get("", response_model=TrapListOut)
def read_traps(block: CurrentBlock, db: Db) -> TrapListOut:
    return list_traps(db, block)


@blocks_router.post("", response_model=TrapDetailOut, status_code=201)
def post_trap(body: TrapIn, block: CurrentBlock, db: Db) -> TrapDetailOut:
    return create_trap(db, block, body)


@blocks_router.get("/{trap_id}", response_model=TrapDetailOut)
def read_trap(trap_id: uuid.UUID, block: CurrentBlock, db: Db) -> TrapDetailOut:
    return get_trap(db, block, trap_id)


@blocks_router.patch("/{trap_id}", response_model=TrapDetailOut)
def patch_trap(
    trap_id: uuid.UUID, body: TrapPatch, block: CurrentBlock, db: Db, if_match: IfMatch = None
) -> TrapDetailOut:
    return update_trap(db, block, trap_id, body, if_match)


@blocks_router.delete("/{trap_id}", status_code=204)
def remove_trap(
    trap_id: uuid.UUID, block: CurrentBlock, db: Db, if_match: IfMatch = None
) -> Response:
    delete_trap(db, block, trap_id, if_match)
    return Response(status_code=204)


@blocks_router.post("/{trap_id}/counts", response_model=TrapDetailOut, status_code=201)
def post_count(
    trap_id: uuid.UUID, body: CountIn, block: CurrentBlock, user: CurrentUser, db: Db
) -> TrapDetailOut:
    return add_count(db, block, trap_id, body, user)


@blocks_router.delete("/{trap_id}/counts/{count_id}", status_code=204)
def remove_count(trap_id: uuid.UUID, count_id: uuid.UUID, block: CurrentBlock, db: Db) -> Response:
    delete_count(db, block, trap_id, count_id)
    return Response(status_code=204)
