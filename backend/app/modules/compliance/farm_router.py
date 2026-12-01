import uuid
from typing import Annotated

from fastapi import APIRouter, File, Header, Query, Response, UploadFile
from fastapi.responses import FileResponse

from app.core.deps import CurrentFarm, Db
from app.modules.compliance.farmdata import (
    audit_pack,
    audit_zip,
    create_feature,
    delete_feature,
    delete_permit_file,
    feature_file,
    list_features,
    list_water,
    permit_file,
    put_feature_file,
    put_permit_file,
    update_feature,
    update_permit,
)
from app.modules.compliance.schemas import (
    AuditPackOut,
    FeatureIn,
    FeatureListOut,
    FeatureOut,
    FeaturePatch,
    PermitPatch,
    WaterSourceRowOut,
    WaterSourcesOut,
)

IfMatch = Annotated[str | None, Header(alias="If-Match")]
router = APIRouter(prefix="/farms/{farm_id}/compliance", tags=["compliance"])
_PRIVATE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}


def _file(found: tuple) -> FileResponse:
    path, mime, name = found
    return FileResponse(
        path, media_type=mime, filename=name, content_disposition_type="inline", headers=_PRIVATE
    )


@router.get("/water-sources", response_model=WaterSourcesOut)
def read_water(farm: CurrentFarm, db: Db) -> WaterSourcesOut:
    return list_water(db, farm)


@router.patch("/water-sources/{source_id}/permit", response_model=WaterSourceRowOut)
def patch_permit(
    source_id: uuid.UUID, body: PermitPatch, farm: CurrentFarm, db: Db, if_match: IfMatch = None
) -> WaterSourceRowOut:
    return update_permit(db, farm, source_id, body, if_match)


@router.put("/water-sources/{source_id}/permit/file", response_model=WaterSourceRowOut)
def put_permit(
    source_id: uuid.UUID,
    farm: CurrentFarm,
    db: Db,
    file: Annotated[UploadFile, File()],
    if_match: IfMatch = None,
) -> WaterSourceRowOut:
    return put_permit_file(db, farm, source_id, file.file, file.content_type, if_match)


@router.get("/water-sources/{source_id}/permit/file", response_class=FileResponse)
def read_permit_file(source_id: uuid.UUID, farm: CurrentFarm, db: Db) -> FileResponse:
    return _file(permit_file(db, farm, source_id))


@router.delete("/water-sources/{source_id}/permit/file", response_model=WaterSourceRowOut)
def remove_permit_file(
    source_id: uuid.UUID, farm: CurrentFarm, db: Db, if_match: IfMatch = None
) -> WaterSourceRowOut:
    return delete_permit_file(db, farm, source_id, if_match)


@router.get("/features", response_model=FeatureListOut)
def read_features(farm: CurrentFarm, db: Db) -> FeatureListOut:
    return list_features(db, farm)


@router.post("/features", response_model=FeatureOut, status_code=201)
def post_feature(body: FeatureIn, farm: CurrentFarm, db: Db) -> FeatureOut:
    return create_feature(db, farm, body)


@router.patch("/features/{feature_id}", response_model=FeatureOut)
def patch_feature(
    feature_id: uuid.UUID, body: FeaturePatch, farm: CurrentFarm, db: Db, if_match: IfMatch = None
) -> FeatureOut:
    return update_feature(db, farm, feature_id, body, if_match)


@router.delete("/features/{feature_id}", status_code=204)
def remove_feature(
    feature_id: uuid.UUID, farm: CurrentFarm, db: Db, if_match: IfMatch = None
) -> Response:
    delete_feature(db, farm, feature_id, if_match)
    return Response(status_code=204)


@router.put("/features/{feature_id}/file", response_model=FeatureOut)
def put_feature(
    feature_id: uuid.UUID,
    farm: CurrentFarm,
    db: Db,
    file: Annotated[UploadFile, File()],
    if_match: IfMatch = None,
) -> FeatureOut:
    return put_feature_file(db, farm, feature_id, file.file, file.content_type, if_match)


@router.get("/features/{feature_id}/file", response_class=FileResponse)
def read_feature_file(feature_id: uuid.UUID, farm: CurrentFarm, db: Db) -> FileResponse:
    return _file(feature_file(db, farm, feature_id))


@router.get("/audit-pack", response_model=AuditPackOut)
def read_audit_pack(farm: CurrentFarm, db: Db, season: Annotated[int, Query()]) -> AuditPackOut:
    return audit_pack(db, farm, season)


@router.get("/audit-pack/attachments.zip")
def read_audit_zip(farm: CurrentFarm, db: Db, season: Annotated[int, Query()]) -> Response:
    data, name = audit_zip(db, farm, season)
    return Response(
        data,
        media_type="application/zip",
        headers={**_PRIVATE, "Content-Disposition": f'attachment; filename="{name}"'},
    )
