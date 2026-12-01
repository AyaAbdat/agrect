import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Query, Response

from app.core.deps import CurrentBlock, Db
from app.modules.maps.schemas import PatchIn, PatchListOut, PatchOut, PatchPatch
from app.modules.maps.service import create_patch, delete_patch, list_patches, update_patch

IfMatch = Annotated[str | None, Header(alias="If-Match")]
blocks_router = APIRouter(prefix="/blocks/{block_id}/map-patches", tags=["maps"])


@blocks_router.get("", response_model=PatchListOut)
def read_patches(
    block: CurrentBlock, db: Db, layer: Annotated[Literal["weeds"], Query()] = "weeds"
) -> PatchListOut:
    return list_patches(db, block, layer)


@blocks_router.post("", response_model=PatchOut, status_code=201)
def post_patch(body: PatchIn, block: CurrentBlock, db: Db) -> PatchOut:
    return create_patch(db, block, body)


@blocks_router.patch("/{patch_id}", response_model=PatchOut)
def patch_patch(
    patch_id: uuid.UUID, body: PatchPatch, block: CurrentBlock, db: Db, if_match: IfMatch = None
) -> PatchOut:
    return update_patch(db, block, patch_id, body, if_match)


@blocks_router.delete("/{patch_id}", status_code=204)
def remove_patch(
    patch_id: uuid.UUID, block: CurrentBlock, db: Db, if_match: IfMatch = None
) -> Response:
    delete_patch(db, block, patch_id, if_match)
    return Response(status_code=204)
