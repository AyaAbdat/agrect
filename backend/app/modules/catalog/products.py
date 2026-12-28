"""Reading the product catalogue and adding from it to a farm's stock (D-137)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.auth.models import AppUser
from app.modules.catalog.models import CatalogProduct
from app.modules.catalog.product_schemas import (
    CatalogClaimOut,
    CatalogCompositionOut,
    CatalogDoseOut,
    CatalogPackOut,
    CatalogProductDetailOut,
    CatalogProductListOut,
    CatalogProductOut,
    CatalogSourceOut,
    FromCatalogIn,
    FromCatalogOut,
)
from app.modules.catalog.product_sources import IMAGES_DIR, normalised
from app.modules.farms.models import Farm
from app.modules.inputs import calc
from app.modules.inputs.models import PriceResource, StockMoveKind
from app.modules.inputs.schemas import PriceIn, StockMoveIn
from app.modules.inputs.service import create_price, create_stock_move
from app.modules.operations.models import Product, ProductKind, ProductUnit
from app.modules.operations.schemas import ProductIn
from app.modules.operations.service import create_product

_KIND = {
    "fertiliser": ProductKind.fertiliser,
    "biostimulant": ProductKind.fertiliser,
    "soil_amendment": ProductKind.fertiliser,
    "crop_protection": ProductKind.crop_protection,
    "biocontrol": ProductKind.crop_protection,
    "seed": ProductKind.seed,
}
# Biocontrol that is not a product to spray: traps and bumblebee hives.
_NOT_SPRAYED = ("Piégeage", "pollinisateurs")
_PERCENT = ("%", "% w/w")
_NUTRIENTS = {
    "nutrient_n_pct": ("N", "N total"),
    "nutrient_p2o5_pct": ("P2O5",),
    "nutrient_k2o_pct": ("K2O",),
}


def _has_image(row: CatalogProduct) -> bool:
    return row.image_path is not None and (IMAGES_DIR / row.image_path).is_file()


def _card(row: CatalogProduct) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "brand": row.brand,
        "product_type": row.product_type,
        "category": row.category,
        "subcategory": row.subcategory,
        "sources": [part["source"] for part in row.sources],
        "has_image": _has_image(row),
    }


def _visible_doses(row: CatalogProduct) -> list[dict[str, Any]]:
    """Only doses of an Algerian source (D-137); the others never leave, whatever the reader."""
    return [
        dose
        for dose in row.doses
        if dose["dose_hidden_reason"] is None and dose["country_source"] == "algeria"
    ]


def list_catalog_products(
    db: Session,
    q: str | None,
    source: str | None,
    product_type: str | None,
    limit: int,
    offset: int,
) -> CatalogProductListOut:
    stmt = select(CatalogProduct)
    for word in normalised(q).split():
        stmt = stmt.where(CatalogProduct.search_key.contains(word, autoescape=True))
    if source is not None:
        stmt = stmt.where(CatalogProduct.sources.contains([{"source": source}]))
    if product_type is not None:
        stmt = stmt.where(CatalogProduct.product_type == product_type)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(func.lower(CatalogProduct.name), CatalogProduct.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return CatalogProductListOut(
        total=total, products=[CatalogProductOut(**_card(row)) for row in rows]
    )


def _product_or_404(db: Session, product_id: uuid.UUID) -> CatalogProduct:
    row = db.get(CatalogProduct, product_id)
    if row is None:
        raise AppError("catalog.product_not_found", 404)
    return row


def read_catalog_product(db: Session, product_id: uuid.UUID) -> CatalogProductDetailOut:
    row = _product_or_404(db, product_id)
    doses = _visible_doses(row)
    return CatalogProductDetailOut(
        **_card(row),
        formulation=row.formulation,
        physical_form=row.physical_form,
        composition=[CatalogCompositionOut(**line) for line in row.composition],
        packaging=[CatalogPackOut(**pack) for pack in row.packaging],
        target_crops=row.target_crops,
        technology_claims=[CatalogClaimOut(**claim) for claim in row.technology_claims],
        source_url=row.source_url,
        country_source=row.country_source,
        low_confidence_fields=row.low_confidence_fields,
        doses=[CatalogDoseOut(**dose) for dose in doses],
        doses_status="ok" if doses else "not_enough_data",
        source_rows=[
            CatalogSourceOut(
                source=part["source"],
                name=part["name"],
                source_url=part["source_url"],
                country_source=part["country_source"],
            )
            for part in row.sources
        ],
    )


def catalog_image(db: Session, product_id: uuid.UUID) -> Path:
    row = _product_or_404(db, product_id)
    path = None if row.image_path is None else (IMAGES_DIR / row.image_path).resolve()
    if path is None or not path.is_relative_to(IMAGES_DIR.resolve()) or not path.is_file():
        raise AppError("catalog.image_not_found", 404)
    return path


# --- add to my stock -----------------------------------------------------------


def _label_values(row: CatalogProduct) -> dict[str, Any]:
    """Label values the farm product can take. A doubtful one is left for the farm to enter."""
    sure = [line for line in row.composition if line["value"] is not None]
    values: dict[str, Any] = {}
    if row.product_type in ("crop_protection", "biocontrol"):
        named = [
            " ".join(filter(None, (line["element"], line["value"], line["unit"]))) for line in sure
        ]
        values["active_ingredient"] = "; ".join(named) or None
        return values
    for field, elements in _NUTRIENTS.items():
        found = [
            line
            for line in sure
            if line["element"] in elements
            and line["unit"] in _PERCENT
            and not line["low_confidence"]
        ]
        values[field] = found[0]["value"] if len(found) == 1 else None
    return values


def _kind(row: CatalogProduct) -> ProductKind:
    if any(word in (row.subcategory or "") for word in _NOT_SPRAYED):
        return ProductKind.other
    return _KIND[row.product_type]


def add_from_catalog(db: Session, farm: Farm, user: AppUser, body: FromCatalogIn) -> FromCatalogOut:
    """The farm's product linked to the catalogue row (made once) and an "in" stock move."""
    if body.quantity <= 0:
        raise AppError("validation_error", 422, {"quantity": "stock.quantity_positive"})
    if body.pack_size is not None and body.pack_size <= 0:
        raise AppError("validation_error", 422, {"pack_size": "stock.pack_size_positive"})
    if body.unit_price_dzd is not None and body.unit_price_dzd <= 0:
        raise AppError("validation_error", 422, {"unit_price_dzd": "inputs.price_must_be_positive"})
    source = _product_or_404(db, body.catalog_product_id)
    product = db.scalar(
        select(Product).where(Product.farm_id == farm.id, Product.catalog_product_id == source.id)
    )
    added = body.quantity * (Decimal(1) if body.pack_size is None else body.pack_size)
    if product is not None and not calc.units_compatible(body.unit.value, product.unit.value):
        raise AppError("validation_error", 422, {"unit": "stock.unit_mismatch"})
    today = datetime.now(UTC).astimezone(ZoneInfo(farm.timezone)).date()
    created = product is None
    if product is None:
        saved = create_product(
            db,
            farm,
            user,
            ProductIn(
                name=source.name, kind=_kind(source), unit=body.unit, **_label_values(source)
            ),
            catalog_product_id=source.id,
            commit=False,
        )
        product = db.get_one(Product, saved.id)
    unit = ProductUnit(product.unit).value
    move = create_stock_move(
        db,
        farm,
        user,
        StockMoveIn(
            product_id=product.id,
            date=today,
            qty=calc.convert_qty(added, body.unit.value, unit),
            kind=StockMoveKind.purchase,
        ),
        commit=False,
    )
    if body.unit_price_dzd is not None:
        # The price is per unit entered; the farm keeps it per unit of its own product.
        create_price(
            db,
            farm,
            user,
            PriceIn(
                resource=PriceResource.product,
                product_id=product.id,
                valid_from=today,
                dzd_per_unit=body.unit_price_dzd
                / calc.convert_qty(Decimal(1), body.unit.value, unit),
            ),
            commit=False,
        )
    db.commit()
    return FromCatalogOut(
        product_id=product.id,
        product_name=product.name,
        created=created,
        stock_move_id=move.id,
        qty=move.qty,
        unit=unit,
    )
