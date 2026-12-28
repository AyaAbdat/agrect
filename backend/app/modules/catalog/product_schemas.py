from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.modules.inputs.schemas import DecimalIn
from app.modules.operations.models import ProductUnit
from app.modules.operations.schemas import ApiModel, OptionalDecimal

CatalogSource = Literal["timac", "profert", "preferred"]
# Names used in the app: Mixed = the Profert file (19 Dec).
CatalogFilter = Literal["preferred", "timac", "mixed"]
CatalogType = Literal[
    "fertiliser",
    "biostimulant",
    "soil_amendment",
    "crop_protection",
    "biocontrol",
    "seed",
]


class CatalogProductOut(ApiModel):
    id: uuid.UUID
    name: str
    brand: str | None
    product_type: CatalogType
    category: str | None
    subcategory: str | None
    sources: list[CatalogSource]
    has_image: bool


class CatalogProductListOut(ApiModel):
    total: int
    products: list[CatalogProductOut]


class CatalogCompositionOut(ApiModel):
    element: str
    value: str | None
    unit: str | None
    form: str | None
    source: str
    low_confidence: bool


class CatalogPackOut(ApiModel):
    size: str
    unit: str
    container: str | None
    source: str


class CatalogClaimOut(ApiModel):
    """The maker's own wording, never AGRECT advice."""

    text: str
    text_en: str | None
    marketing_claim: Literal[True]


class CatalogDoseOut(ApiModel):
    """A dose of an Algerian source; for Profert products, of Profert Algeria's own document.

    The other doses have no output at all."""

    crop: str | None
    target: str | None
    method: str | None
    value_min: str | None
    value_max: str | None
    unit: str | None
    value_raw: str | None
    stage: str | None
    notes: str | None
    source: str
    country_source: Literal["algeria"]
    low_confidence: bool


class CatalogSourceOut(ApiModel):
    source: CatalogSource
    name: str
    source_url: str | None
    country_source: str | None


class CatalogProductDetailOut(CatalogProductOut):
    formulation: str | None
    physical_form: str | None
    composition: list[CatalogCompositionOut]
    packaging: list[CatalogPackOut]
    target_crops: list[str]
    technology_claims: list[CatalogClaimOut]
    source_url: str | None
    country_source: str | None
    low_confidence_fields: list[str]
    doses: list[CatalogDoseOut]
    doses_status: Literal["ok", "not_enough_data"]
    source_rows: list[CatalogSourceOut]


class FromCatalogIn(BaseModel):
    catalog_product_id: uuid.UUID
    # Number of packs when pack_size is given, else the amount in `unit`.
    quantity: DecimalIn
    unit: ProductUnit
    pack_size: OptionalDecimal = None
    # Per `unit`; needs the inputs money switch (D-124).
    unit_price_dzd: OptionalDecimal = None


class FromCatalogOut(ApiModel):
    product_id: uuid.UUID
    product_name: str
    # False when the farm already had this catalogue product: only the stock grew.
    created: bool
    stock_move_id: uuid.UUID
    qty: Decimal
    unit: str
