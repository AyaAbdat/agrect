import uuid
from typing import Annotated

from fastapi import APIRouter, File, Header, Response, UploadFile
from fastapi.responses import FileResponse

from app.core.deps import CurrentFarm, Db
from app.modules.compliance.farmdata import (
    certificate_file,
    delete_certificate,
    put_certificate,
)
from app.modules.people.schemas import (
    PeopleOut,
    PersonOut,
    QualificationIn,
    QualificationOut,
    QualificationPatch,
)
from app.modules.people.service import (
    _out,
    _today,
    add_qualification,
    delete_qualification,
    get_person,
    list_people,
    update_qualification,
)

IfMatch = Annotated[str | None, Header(alias="If-Match")]
farm_router = APIRouter(prefix="/farms/{farm_id}", tags=["people"])


@farm_router.get("/people", response_model=PeopleOut)
def read_people(farm: CurrentFarm, db: Db) -> PeopleOut:
    return list_people(db, farm)


@farm_router.get("/people/{worker_id}", response_model=PersonOut)
def read_person(worker_id: uuid.UUID, farm: CurrentFarm, db: Db) -> PersonOut:
    return get_person(db, farm, worker_id)


@farm_router.post(
    "/people/{worker_id}/qualifications", response_model=QualificationOut, status_code=201
)
def post_qualification(
    worker_id: uuid.UUID, body: QualificationIn, farm: CurrentFarm, db: Db
) -> QualificationOut:
    return add_qualification(db, farm, worker_id, body)


@farm_router.patch("/qualifications/{qual_id}", response_model=QualificationOut)
def patch_qualification(
    qual_id: uuid.UUID,
    body: QualificationPatch,
    farm: CurrentFarm,
    db: Db,
    if_match: IfMatch = None,
) -> QualificationOut:
    return update_qualification(db, farm, qual_id, body, if_match)


@farm_router.delete("/qualifications/{qual_id}", status_code=204)
def remove_qualification(
    qual_id: uuid.UUID, farm: CurrentFarm, db: Db, if_match: IfMatch = None
) -> Response:
    delete_qualification(db, farm, qual_id, if_match)
    return Response(status_code=204)


@farm_router.put("/qualifications/{qual_id}/file", response_model=QualificationOut)
def put_qualification_file(
    qual_id: uuid.UUID,
    farm: CurrentFarm,
    db: Db,
    file: Annotated[UploadFile, File()],
    if_match: IfMatch = None,
) -> QualificationOut:
    row = put_certificate(db, farm, qual_id, file.file, file.content_type, if_match)
    return _out(row, _today(farm))


@farm_router.delete("/qualifications/{qual_id}/file", response_model=QualificationOut)
def remove_qualification_file(
    qual_id: uuid.UUID, farm: CurrentFarm, db: Db, if_match: IfMatch = None
) -> QualificationOut:
    return _out(delete_certificate(db, farm, qual_id, if_match), _today(farm))


@farm_router.get("/qualifications/{qual_id}/file", response_class=FileResponse)
def read_qualification_file(qual_id: uuid.UUID, farm: CurrentFarm, db: Db) -> FileResponse:
    path, mime, name = certificate_file(db, farm, qual_id)
    return FileResponse(
        path,
        media_type=mime,
        filename=name,
        content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
