import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from app.core.deps import CurrentFarm, CurrentUser, Db
from app.core.security import get_current_user
from app.modules.catalog.product_schemas import (
    CatalogFilter,
    CatalogProductDetailOut,
    CatalogProductListOut,
    CatalogType,
    FromCatalogIn,
    FromCatalogOut,
)
from app.modules.catalog.products import (
    add_from_catalog,
    catalog_image,
    list_catalog_products,
    read_catalog_product,
)

router = APIRouter(
    prefix="/catalog/products", tags=["catalog"], dependencies=[Depends(get_current_user)]
)
farm_router = APIRouter(prefix="/farms/{farm_id}", tags=["catalog"])

_SOURCE = {"preferred": "preferred", "timac": "timac", "mixed": "profert"}


@router.get("", response_model=CatalogProductListOut)
def get_catalog_products(
    db: Db,
    q: Annotated[str | None, Query(max_length=100)] = None,
    filter: CatalogFilter | None = None,  # noqa: A002 - the name in the API
    type: CatalogType | None = None,  # noqa: A002
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CatalogProductListOut:
    source = None if filter is None else _SOURCE[filter]
    return list_catalog_products(db, q, source, type, limit, offset)


@router.get("/{product_id}", response_model=CatalogProductDetailOut)
def get_catalog_product(product_id: uuid.UUID, db: Db) -> CatalogProductDetailOut:
    return read_catalog_product(db, product_id)


@router.get("/{product_id}/image")
def get_catalog_image(product_id: uuid.UUID, db: Db) -> FileResponse:
    return FileResponse(
        catalog_image(db, product_id),
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=86400"},
    )


@farm_router.post("/stock/from-catalog", response_model=FromCatalogOut, status_code=201)
def post_from_catalog(
    body: FromCatalogIn, farm: CurrentFarm, user: CurrentUser, db: Db
) -> FromCatalogOut:
    return add_from_catalog(db, farm, user, body)
