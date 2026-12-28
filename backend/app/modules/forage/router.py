import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Response

from app.core.deps import CurrentBlock, CurrentUser, Db
from app.modules.forage.schemas import ForageCutIn, ForageCutListOut, ForageCutOut
from app.modules.forage.service import create_cut, delete_cut, list_cuts, update_cut

router = APIRouter(prefix="/blocks/{block_id}/forage-cuts", tags=["forage"])

IfMatch = Annotated[str | None, Header(alias="If-Match")]


@router.get("", response_model=ForageCutListOut)
def get_cuts(block: CurrentBlock, db: Db) -> ForageCutListOut:
    return list_cuts(db, block)


@router.post("", response_model=ForageCutOut, status_code=201)
def post_cut(
    body: ForageCutIn, block: CurrentBlock, user: CurrentUser, db: Db, response: Response
) -> ForageCutOut:
    saved = create_cut(db, block, user, body)
    response.headers["ETag"] = str(saved.version)
    return saved


@router.put("/{cut_id}", response_model=ForageCutOut)
def put_cut(
    cut_id: uuid.UUID,
    body: ForageCutIn,
    block: CurrentBlock,
    user: CurrentUser,
    db: Db,
    response: Response,
    if_match: IfMatch = None,
) -> ForageCutOut:
    saved = update_cut(db, block, user, cut_id, body, if_match)
    response.headers["ETag"] = str(saved.version)
    return saved


@router.delete("/{cut_id}", status_code=204)
def remove_cut(
    cut_id: uuid.UUID, block: CurrentBlock, user: CurrentUser, db: Db, if_match: IfMatch = None
) -> Response:
    delete_cut(db, block, user, cut_id, if_match)
    return Response(status_code=204)
