import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, Header, Query, Response, UploadFile
from fastapi.responses import FileResponse

from app.core.deps import CurrentFarm, CurrentUser, Db
from app.modules.captures.models import CaptureCategory, CaptureReviewStatus
from app.modules.captures.schemas import CaptureListOut, CaptureOut, CapturePatch
from app.modules.captures.service import (
    capture_file,
    create_capture,
    delete_capture,
    list_captures,
    update_capture,
)

farm_router = APIRouter(prefix="/farms/{farm_id}", tags=["captures"])

OptionalForm = Annotated[str | None, Form()]


def _etag(response: Response, version: int) -> None:
    response.headers["ETag"] = str(version)


@farm_router.post("/captures", response_model=CaptureOut, status_code=201)
def post_capture(
    farm: CurrentFarm,
    user: CurrentUser,
    db: Db,
    response: Response,
    kind: OptionalForm = None,
    category: OptionalForm = None,
    block_id: OptionalForm = None,
    row: OptionalForm = None,
    position: OptionalForm = None,
    lat: OptionalForm = None,
    lon: OptionalForm = None,
    accuracy_m: OptionalForm = None,
    caption: OptionalForm = None,
    file: Annotated[UploadFile | None, File()] = None,
) -> CaptureOut:
    saved = create_capture(
        db,
        farm,
        user,
        kind=kind,
        category=category,
        block_id=block_id,
        row=row,
        position=position,
        lat=lat,
        lon=lon,
        accuracy_m=accuracy_m,
        caption=caption,
        file=None if file is None else file.file,
        content_type=None if file is None else file.content_type,
    )
    _etag(response, saved.version)
    return saved


@farm_router.get("/captures", response_model=CaptureListOut)
def get_captures(
    farm: CurrentFarm,
    db: Db,
    review_status: Annotated[CaptureReviewStatus | None, Query()] = None,
    block_id: Annotated[uuid.UUID | None, Query()] = None,
    category: Annotated[CaptureCategory | None, Query()] = None,
) -> CaptureListOut:
    return list_captures(
        db, farm, review_status=review_status, block_id=block_id, category=category
    )


@farm_router.get("/captures/{capture_id}/file", response_class=FileResponse)
def get_capture_file(capture_id: uuid.UUID, farm: CurrentFarm, db: Db) -> FileResponse:
    path, mime, name = capture_file(db, farm, capture_id)
    return FileResponse(
        path,
        media_type=mime,
        filename=name,
        content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@farm_router.patch("/captures/{capture_id}", response_model=CaptureOut)
def patch_capture(
    capture_id: uuid.UUID,
    body: CapturePatch,
    farm: CurrentFarm,
    user: CurrentUser,
    db: Db,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> CaptureOut:
    saved = update_capture(db, farm, user, capture_id, body, if_match)
    _etag(response, saved.version)
    return saved


@farm_router.delete("/captures/{capture_id}", status_code=204)
def remove_capture(
    capture_id: uuid.UUID,
    farm: CurrentFarm,
    db: Db,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> Response:
    delete_capture(db, farm, capture_id, if_match)
    return Response(status_code=204)
