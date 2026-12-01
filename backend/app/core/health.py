from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.db import engine

router = APIRouter()

APP_VERSION = "0.1.0"
_COMMIT_FILE = Path(__file__).resolve().parent.parent / "BUILD_COMMIT"


def _version() -> str:
    """App version plus the deployed commit when deploy.sh wrote it (e.g. 0.1.0+872c287)."""
    try:
        commit = _COMMIT_FILE.read_text(encoding="ascii").strip()
    except OSError:
        return APP_VERSION
    return f"{APP_VERSION}+{commit}" if commit else APP_VERSION


class HealthOut(BaseModel):
    status: str
    db: str
    postgis: str | None
    version: str


@router.get("/health", response_model=HealthOut)
def health() -> HealthOut | JSONResponse:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            postgis = connection.execute(text("SELECT postgis_lib_version()")).scalar_one()
    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "db": "down",
                "postgis": None,
                "version": _version(),
            },
        )
    return HealthOut(status="ok", db="ok", postgis=str(postgis), version=_version())
