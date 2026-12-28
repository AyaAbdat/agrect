from urllib.parse import quote

from fastapi import APIRouter
from fastapi.responses import Response

from app.core.deps import CurrentFarm, CurrentUser, Db
from app.modules.exports.schemas import (
    ExportEmailIn,
    ExportEmailOut,
    ExportIn,
    ExportLinkOut,
    PrintOut,
)
from app.modules.exports.service import (
    ExportFile,
    create_link,
    email_export,
    make_export,
    open_link,
)

farm_router = APIRouter(prefix="/farms/{farm_id}/exports", tags=["exports"])
public_router = APIRouter(prefix="/exports", tags=["exports"])


def _download(file: ExportFile) -> Response:
    return Response(
        content=file.content,
        media_type=file.mime,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(file.name, safe='')}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
        },
    )


@farm_router.post("", response_model=None, responses={200: {"model": PrintOut}})
def post_export(body: ExportIn, farm: CurrentFarm, db: Db) -> Response | PrintOut:
    """The file; for `pdf`, the data of the printable page."""
    made = make_export(db, farm, body)
    return _download(made) if isinstance(made, ExportFile) else made


@farm_router.post("/link", response_model=ExportLinkOut, status_code=201)
def post_export_link(body: ExportIn, farm: CurrentFarm, user: CurrentUser, db: Db) -> ExportLinkOut:
    return create_link(db, farm, user, body)


@farm_router.post("/email", response_model=ExportEmailOut)
def post_export_email(
    body: ExportEmailIn, farm: CurrentFarm, user: CurrentUser, db: Db
) -> ExportEmailOut:
    return email_export(db, farm, user, body)


@public_router.get("/{token}")
def get_export(token: str, db: Db) -> Response:
    """No sign-in: the random token is the key, for 7 days."""
    return _download(open_link(db, token))
