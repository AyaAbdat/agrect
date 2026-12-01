import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Header, Query, Response, UploadFile
from fastapi.responses import FileResponse

from app.core.deps import CurrentFarm, Db
from app.modules.compliance.schemas import RecordListOut, RecordOut, RecordPatch
from app.modules.compliance.service import (
    create_record,
    delete_record,
    list_records,
    record_file,
    update_record,
)

IfMatch = Annotated[str | None, Header(alias="If-Match")]
OptionalForm = Annotated[str | None, Form()]
farm_router = APIRouter(prefix="/farms/{farm_id}/compliance/records", tags=["compliance"])


@farm_router.get("", response_model=RecordListOut)
def read_records(
    farm: CurrentFarm,
    db: Db,
    record_type: Annotated[
        Literal["document", "lab_analysis", "equipment_check"], Query(alias="type")
    ],
) -> RecordListOut:
    return list_records(db, farm, record_type)


@farm_router.post("", response_model=RecordOut, status_code=201)
def post_record(
    farm: CurrentFarm,
    db: Db,
    record_type: OptionalForm = None,
    kind: OptionalForm = None,
    title: OptionalForm = None,
    block_id: OptionalForm = None,
    record_date: OptionalForm = None,
    due_on: OptionalForm = None,
    result: OptionalForm = None,
    provider: OptionalForm = None,
    version_label: OptionalForm = None,
    notes: OptionalForm = None,
    file: Annotated[UploadFile | None, File()] = None,
) -> RecordOut:
    return create_record(
        db,
        farm,
        record_type=record_type,
        kind=kind,
        title=title,
        block_id=block_id,
        record_date=record_date,
        due_on=due_on,
        result=result,
        provider=provider,
        version_label=version_label,
        notes=notes,
        file=None if file is None else file.file,
        content_type=None if file is None else file.content_type,
    )


@farm_router.patch("/{record_id}", response_model=RecordOut)
def patch_record(
    record_id: uuid.UUID, body: RecordPatch, farm: CurrentFarm, db: Db, if_match: IfMatch = None
) -> RecordOut:
    return update_record(db, farm, record_id, body, if_match)


@farm_router.delete("/{record_id}", status_code=204)
def remove_record(
    record_id: uuid.UUID, farm: CurrentFarm, db: Db, if_match: IfMatch = None
) -> Response:
    delete_record(db, farm, record_id, if_match)
    return Response(status_code=204)


@farm_router.get("/{record_id}/file", response_class=FileResponse)
def read_record_file(record_id: uuid.UUID, farm: CurrentFarm, db: Db) -> FileResponse:
    path, mime, name = record_file(db, farm, record_id)
    return FileResponse(
        path,
        media_type=mime,
        filename=name,
        content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
