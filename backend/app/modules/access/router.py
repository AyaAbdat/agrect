import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Header, Response, UploadFile
from fastapi.responses import FileResponse

from app.core.config import get_settings
from app.core.deps import CurrentFarm, CurrentUser, Db
from app.core.errors import AppError
from app.modules.access import service
from app.modules.access.files import image_path
from app.modules.access.schemas import (
    AcceptIn,
    AccessIn,
    ClientCreatedOut,
    ClientIn,
    ClientListOut,
    InviteIn,
    InviteOut,
    InvitePublicOut,
    MyAccessOut,
    PasswordIn,
    ResetOut,
)
from app.modules.auth.models import AppUser
from app.modules.auth.schemas import TokenOut
from app.modules.labour.schemas import WorkerOut

IfMatch = Annotated[str | None, Header(alias="If-Match")]
_NO_STORE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}

farm_router = APIRouter(prefix="/farms/{farm_id}", tags=["access"])
public_router = APIRouter(tags=["access"])
me_router = APIRouter(tags=["access"])


def _image(path: str, mime: str) -> FileResponse:
    return FileResponse(
        image_path(get_settings().media_dir, path),
        media_type=mime,
        content_disposition_type="inline",
        headers=_NO_STORE,
    )


# --- farm: my access, invites, access switches, photos, logo -------------


@farm_router.get("/access", response_model=MyAccessOut)
def read_my_access(farm: CurrentFarm, user: CurrentUser, db: Db) -> MyAccessOut:
    return service.my_access(db, user, farm)


@farm_router.post("/invites", response_model=InviteOut, status_code=201)
def post_invite(body: InviteIn, farm: CurrentFarm, user: CurrentUser, db: Db) -> InviteOut:
    return service.invite(db, farm, user, body)


@farm_router.post("/people/{worker_id}/invite/resend", response_model=InviteOut)
def post_resend(worker_id: uuid.UUID, farm: CurrentFarm, user: CurrentUser, db: Db) -> InviteOut:
    return service.resend_invite(db, farm, user, worker_id)


@farm_router.put("/people/{worker_id}/access", response_model=WorkerOut)
def put_access(
    worker_id: uuid.UUID,
    body: AccessIn,
    farm: CurrentFarm,
    user: CurrentUser,
    db: Db,
    if_match: IfMatch = None,
) -> object:
    return service.update_access(db, farm, user, worker_id, body, if_match)


@farm_router.delete("/people/{worker_id}/access", response_model=WorkerOut)
def delete_access(
    worker_id: uuid.UUID, farm: CurrentFarm, user: CurrentUser, db: Db, if_match: IfMatch = None
) -> object:
    return service.remove_access(db, farm, user, worker_id, if_match)


@farm_router.put("/people/{worker_id}/photo", response_model=WorkerOut)
def put_person_photo(
    worker_id: uuid.UUID, farm: CurrentFarm, db: Db, file: Annotated[UploadFile, File()]
) -> object:
    return service.set_person_photo(db, farm, worker_id, file.file, file.content_type)


@farm_router.delete("/people/{worker_id}/photo", response_model=WorkerOut)
def delete_person_photo(worker_id: uuid.UUID, farm: CurrentFarm, db: Db) -> object:
    return service.clear_person_photo(db, farm, worker_id)


@farm_router.get("/people/{worker_id}/photo", response_class=FileResponse)
def read_person_photo(worker_id: uuid.UUID, farm: CurrentFarm, db: Db) -> FileResponse:
    path, mime = service.person_photo(db, farm, worker_id)
    return _image(path, mime)


@farm_router.put("/logo", status_code=204)
def put_logo(farm: CurrentFarm, db: Db, file: Annotated[UploadFile, File()]) -> Response:
    service.set_logo(db, farm, file.file, file.content_type)
    return Response(status_code=204)


@farm_router.delete("/logo", status_code=204)
def delete_logo(farm: CurrentFarm, db: Db) -> Response:
    service.clear_logo(db, farm)
    return Response(status_code=204)


@farm_router.get("/logo", response_class=FileResponse)
def read_logo(farm: CurrentFarm) -> FileResponse:
    if not farm.logo_path or not farm.logo_mime:
        raise AppError("image.not_found", 404)
    return _image(farm.logo_path, farm.logo_mime)


# --- public: invite links and password reset ------------------------------


@public_router.get("/invites/{token}", response_model=InvitePublicOut)
def read_invite(token: str, db: Db) -> InvitePublicOut:
    return service.read_invite(db, token)


@public_router.post("/invites/{token}/accept", response_model=TokenOut)
def accept_invite(token: str, body: AcceptIn, db: Db) -> TokenOut:
    return service.accept_invite(db, token, body)


@public_router.post("/auth/password-reset/{token}", response_model=TokenOut)
def use_reset(token: str, body: PasswordIn, db: Db) -> TokenOut:
    return service.use_password_reset(db, token, body.password)


# --- me: own photo ---------------------------------------------------------


@me_router.put("/me/photo", status_code=204)
def put_my_photo(user: CurrentUser, db: Db, file: Annotated[UploadFile, File()]) -> Response:
    service.set_my_photo(db, user, file.file, file.content_type)
    return Response(status_code=204)


@me_router.delete("/me/photo", status_code=204)
def delete_my_photo(user: CurrentUser, db: Db) -> Response:
    service.clear_my_photo(db, user)
    return Response(status_code=204)


@me_router.get("/me/photo", response_class=FileResponse)
def read_my_photo(user: CurrentUser) -> FileResponse:
    if not user.photo_path or not user.photo_mime:
        raise AppError("image.not_found", 404)
    return _image(user.photo_path, user.photo_mime)


# --- admin -----------------------------------------------------------------


def require_admin(user: CurrentUser) -> AppUser:
    if not user.is_admin:
        raise AppError("admin.required", 403)
    return user


admin_router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@admin_router.get("/clients", response_model=ClientListOut)
def read_clients(db: Db) -> ClientListOut:
    return service.list_clients(db)


@admin_router.post("/clients", response_model=ClientCreatedOut, status_code=201)
def post_client(body: ClientIn, db: Db) -> ClientCreatedOut:
    return service.create_client(db, body)


@admin_router.post("/farms/{farm_id}/suspend", status_code=204)
def suspend(farm_id: uuid.UUID, db: Db) -> Response:
    service.set_suspended(db, service.admin_farm(db, farm_id), True)
    return Response(status_code=204)


@admin_router.delete("/farms/{farm_id}/suspend", status_code=204)
def unsuspend(farm_id: uuid.UUID, db: Db) -> Response:
    service.set_suspended(db, service.admin_farm(db, farm_id), False)
    return Response(status_code=204)


@admin_router.put("/farms/{farm_id}/logo", status_code=204)
def admin_put_logo(farm_id: uuid.UUID, db: Db, file: Annotated[UploadFile, File()]) -> Response:
    service.set_logo(db, service.admin_farm(db, farm_id), file.file, file.content_type)
    return Response(status_code=204)


@admin_router.delete("/farms/{farm_id}/logo", status_code=204)
def admin_delete_logo(farm_id: uuid.UUID, db: Db) -> Response:
    service.clear_logo(db, service.admin_farm(db, farm_id))
    return Response(status_code=204)


@admin_router.post("/users/{user_id}/password-reset", response_model=ResetOut)
def admin_reset(user_id: uuid.UUID, db: Db) -> ResetOut:
    return service.password_reset(db, user_id)
