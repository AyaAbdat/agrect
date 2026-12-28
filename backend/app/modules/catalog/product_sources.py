"""Global product catalogue (D-137): reads the three product databases into `catalog_product`.

Sources (data/catalog/sources/*.md, each with its own extraction log):
  timac      Timac Agro Algérie website
  profert    Profert Algeria website and printed catalogues ("Mixed" in the app)
  preferred  the farm adviser's own list, completed from makers' sheets ("Preferred")

Nothing is filled in: a value missing from a source stays missing. Every composition line, pack
and dose keeps its source. A dose is only shown when its source is Algerian and, for Profert
products, when the document is Profert Algeria's own; the others are stored with
`dose_hidden_reason` and never leave the API.
"""

from __future__ import annotations

import json
import re
import unicodedata
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT
from app.modules.catalog.models import CatalogProduct

SOURCES_DIR = REPO_ROOT / "data" / "catalog" / "sources"
IMAGES_DIR = REPO_ROOT / "data" / "catalog" / "images"
FILES = {
    "timac": "Timac_Agro_Algerie_database.md",
    "profert": "Profert_database.md",
    "preferred": "Products_database.md",
}
# When two sources describe the same product, the earlier one gives the main values.
SOURCES = tuple(FILES)
FOREIGN_LABEL = "foreign_label"
NOT_OWN_DOCUMENT = "not_own_document"

# Profert Algeria's own documents (extraction log, "Sources"): its website and its printed guides.
_PROFERT_SITE = "www.profert.dz"
_PROFERT_DOCUMENTS = (
    "FT-Céréales-11-2022-Fr.pdf",
    "Catalogue-phytosanitaire_profert.pdf",
    "Catalogue-Biocontrole-Fr-2026.pdf",
)

# Country whose label or index a page describes. An unknown site stops the load.
_COUNTRY_BY_HOST = {
    "timacagro.dz": "algeria",
    "www.profert.dz": "algeria",
    "www.fichier-pdf.fr": "algeria",  # copy of the Algerian index of registered products, 2015
    "www.vapco.net": "jordan",
    "www.delbon.com": "france",
    "www.anses.fr": "france",
    "www.agro.basf.fr": "france",
    "www.sag.gob.cl": "chile",
    "download.basf.com": "peru",
}
_FORMS = (("granul", "granular"), ("poudre", "powder"), ("liquid", "liquid"))
_VALUE_FIELDS = (
    "category",
    "subcategory",
    "formulation",
    "physical_form",
    "composition",
    "packaging",
    "target_crops",
    "technology_claims",
    "image_path",
    "source_url",
    "country_source",
    "doses",
)
_COLUMNS = (
    "name",
    "brand",
    "product_type",
    *_VALUE_FIELDS,
    "low_confidence_fields",
    "sources",
    "search_key",
)


class Merge(NamedTuple):
    kept: str
    merged: str


class LoadResult(NamedTuple):
    read: dict[str, int]
    merges: list[Merge]
    products: int
    changed: int


# --- reading -------------------------------------------------------------------


def _first_json_block(path: Path) -> list[dict[str, Any]]:
    """The products array: the first ```json block of the file."""
    fence: str | None = None
    lines: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        opened = re.match(r"^(`{3,})json\s*$", line)
        if fence is None:
            if opened:
                fence = opened.group(1)
        elif line.rstrip() == fence:
            break
        else:
            lines.append(line)
    rows = json.loads("\n".join(lines), parse_float=Decimal, parse_int=Decimal)
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{path.name}: no product list")
    return rows


def _num(value: Any) -> str | None:
    """A printed number as text: 360.0 -> "360"."""
    return None if value is None else format(Decimal(value).normalize(), "f")


def _text(value: Any) -> str | None:
    if isinstance(value, list):
        value = " | ".join(str(part) for part in value)
    return (str(value).strip() or None) if value is not None else None


def normalised(text: str | None) -> str:
    """Lower case, no accents, single spaces."""
    plain = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", plain).strip()


def _compact(text: str | None) -> str:
    return normalised(text).replace(" ", "")


def country_of(url: str) -> str:
    host = urlparse(url).netloc
    if host not in _COUNTRY_BY_HOST:
        raise ValueError(f"product source without a known country: {host or url}")
    return _COUNTRY_BY_HOST[host]


def _physical_form(value: Any) -> str | None:
    plain = normalised(_text(value))
    return next((form for hint, form in _FORMS if hint in plain), _text(value))


def _image(source: str, names: list[str], images_dir: Path) -> str | None:
    """The first listed picture that is on disk, relative to the images folder."""
    for name in names:
        relative = f"{source}/{Path(name).name}"
        if (images_dir / relative).is_file():
            return relative
    return None


def _composition(rows: list[dict[str, Any]] | None, source: str, low: bool) -> list[dict[str, Any]]:
    return [
        {
            "element": row["element"],
            "value": _num(row.get("value")),
            "unit": row.get("unit"),
            "form": row.get("form"),
            "source": source,
            "low_confidence": low,
        }
        for row in rows or []
    ]


def profert_own(source: str | None, page_url: str | None) -> bool:
    """True when a dose was read in Profert Algeria's own website or printed guide.

    "website" means the product's page; a document is written "<file> p.<page>". Anything else,
    and a dose that names no document, is not Profert's own.
    """
    if source == "website":
        return urlparse(page_url or "").netloc == _PROFERT_SITE
    file = re.sub(r"\s+p\.\s*\d+(\s*-\s*\d+)?$", "", unicodedata.normalize("NFC", source or ""))
    return file in _PROFERT_DOCUMENTS


def _dose(
    row: dict[str, Any], source: str, country: str | None, low: bool, hidden: str | None = None
) -> dict[str, Any]:
    if hidden is None and country != "algeria":
        hidden = FOREIGN_LABEL
    return {
        "crop": row.get("crop"),
        "target": row.get("target"),
        "method": row.get("method"),
        "value_min": _num(row.get("value_min")),
        "value_max": _num(row.get("value_max")),
        "unit": row.get("unit"),
        "value_raw": row.get("value_raw"),
        "stage": row.get("stage"),
        "notes": row.get("notes"),
        "source": source,
        "country_source": country,
        "low_confidence": low,
        "dose_hidden_reason": hidden,
    }


def _timac(row: dict[str, Any], images_dir: Path) -> dict[str, Any]:
    low = [field for field in row.get("low_confidence_fields") or [] if field in _VALUE_FIELDS]
    return {
        "source": "timac",
        "source_id": row["id"],
        "name": row["name"],
        "brand": row["brand"],
        "product_type": "biostimulant" if row["category"] == "Biostimulant" else "fertiliser",
        "category": row["category"],
        "subcategory": row["subcategory"],
        "formulation": _text(row.get("formulation")),
        "physical_form": row.get("physical_form"),
        "composition": [
            {**line, "source": raw.get("source") or "website"}
            for line, raw in zip(
                _composition(row["composition"], "website", "composition" in low),
                row["composition"],
                strict=True,
            )
        ],
        "packaging": [
            {
                "size": _num(pack["size"]),
                "unit": pack["unit"],
                "container": pack.get("container"),
                "source": "website",
            }
            for pack in row.get("packaging") or []
        ],
        "target_crops": row.get("target_crops") or [],
        "technology_claims": [
            {"text": claim["text"], "text_en": claim.get("text_en"), "marketing_claim": True}
            for claim in row.get("technology_claims") or []
        ],
        "image_path": _image("timac", row.get("image_files_expected") or [], images_dir),
        "source_url": row["source_url"],
        "country_source": row["country_source"].lower(),
        # The site publishes none; a future one would come from the Algerian site.
        "doses": [
            _dose(dose, "website", country_of(row["source_url"]), False)
            for dose in row.get("dose") or []
        ],
        "low_confidence_fields": low,
    }


def _profert_type(row: dict[str, Any]) -> str:
    category, subcategory = row["category"], row["subcategory"] or ""
    if category == "Semences":
        return "seed"
    if "Biocontrôles" in category:
        return "biocontrol"
    if category == "Phytosanitaires":
        return "crop_protection"
    if category == "Amendement organique":
        return "soil_amendment"
    if "Bio-stimulants" in subcategory or "Anti-stress" in subcategory:
        return "biostimulant"
    return "fertiliser"


def _profert_dose(dose: dict[str, Any], url: str | None, low: bool) -> dict[str, Any]:
    source = dose.get("source")
    if profert_own(source, url):
        return _dose(dose, source, "algeria", low)
    # Whose document it is, and for which country, is not known: hidden like a foreign label.
    return _dose(dose, source or "unknown", None, low, NOT_OWN_DOCUMENT)


def _profert(row: dict[str, Any], images_dir: Path) -> dict[str, Any]:
    url = row["source_url"]
    source = (row.get("field_sources") or {}).get("composition") or "website"
    packs = [
        {
            "size": _num(pack["size"]),
            "unit": pack["unit"],
            "container": pack.get("container"),
            "source": (row.get("field_sources") or {}).get("packaging") or "website",
        }
        for pack in row.get("packaging") or []
    ]
    mapped = {
        "source": "profert",
        "source_id": row["id"],
        "name": row["name"],
        "brand": row["brand"],
        "product_type": _profert_type(row),
        "category": row["category"],
        "subcategory": row["subcategory"],
        "formulation": _text(row.get("formulation")),
        "physical_form": row.get("physical_form"),
        "composition": _composition(row.get("composition"), source, row["low_confidence"]),
        "packaging": packs,
        "target_crops": row.get("target_crops") or [],
        "technology_claims": [],
        "image_path": _image("profert", row.get("image_files") or [], images_dir),
        "source_url": url,
        "country_source": "algeria",
        "doses": [
            _profert_dose(dose, url, row["low_confidence"]) for dose in row.get("dose") or []
        ],
    }
    # Read by OCR: every value of the record needs a check against the label.
    mapped["low_confidence_fields"] = (
        [field for field in ("formulation", "composition", "packaging", "doses") if mapped[field]]
        if row["low_confidence"]
        else []
    )
    return mapped


def _preferred(row: dict[str, Any], images_dir: Path) -> dict[str, Any]:
    origin: dict[str, dict[str, Any]] = row.get("field_sources") or {}
    flags = " ".join(row.get("data_quality_flags") or [])
    renamed = {"formulation": "formulation_code", "doses": "dose", "packaging": "packaging_sizes"}

    def low(field: str) -> bool:
        return bool(origin.get(renamed.get(field, field), {}).get("low_confidence"))

    low_fields = {field for field in _VALUE_FIELDS if low(field)}
    # Doubts written in the list's own audit (data_quality_flags).
    if "contenance du nom" in flags:
        low_fields.add("packaging")
    if "somme" in flags or "suspect" in flags:
        low_fields.add("composition")

    def named_source(field: str) -> str:
        return origin.get(renamed.get(field, field), {}).get("source") or "list"

    subcategory = row.get("subcategory")
    if row["category"] != "ENGRAIS":
        product_type = "crop_protection"
    elif "Biostimulant" in (subcategory or ""):
        product_type = "biostimulant"
    else:
        product_type = "fertiliser"
    doses = row.get("dose") or []
    url = row.get("source_url")
    crops = row.get("target_crops") or []
    return {
        "source": "preferred",
        "source_id": row["product_id"],
        "name": row["name"],
        "brand": row.get("brand"),
        "product_type": product_type,
        "category": row["category"],
        "subcategory": subcategory,
        "formulation": row.get("formulation_code"),
        "physical_form": _physical_form(row.get("physical_form")),
        "composition": _composition(
            row.get("composition"), named_source("composition"), "composition" in low_fields
        ),
        "packaging": [
            {"size": _num(pack["value"]), "unit": pack["unit"], "container": None, "source": "list"}
            for pack in row.get("packaging_sizes") or []
        ],
        "target_crops": crops,
        "technology_claims": [],
        "image_path": _image(
            "preferred", [image["url"] for image in row.get("images") or []], images_dir
        ),
        "source_url": url,
        "country_source": None if url is None else country_of(url),
        "doses": [
            _dose(dose, named_source("doses"), country_of(named_source("doses")), low("doses"))
            for dose in doses
        ],
        "low_confidence_fields": [field for field in _VALUE_FIELDS if field in low_fields],
    }


_READERS = {"timac": _timac, "profert": _profert, "preferred": _preferred}


# --- merging -------------------------------------------------------------------


def _stated_brand(row: dict[str, Any]) -> str:
    """The brand to compare; a brand that only repeats the product name says nothing more."""
    brand = _compact(row["brand"])
    return "" if brand == _compact(row["name"]) else brand


def _same_product(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if _compact(a["name"]) != _compact(b["name"]):
        return False
    brands = {_stated_brand(a), _stated_brand(b)} - {""}
    return len(brands) < 2


def _part(row: dict[str, Any]) -> dict[str, Any]:
    """What one source says, kept whole next to the main values."""
    return {
        "source": row["source"],
        "source_id": row["source_id"],
        "name": row["name"],
        "brand": row["brand"],
        "low_confidence_fields": row["low_confidence_fields"],
        **{field: row[field] for field in _VALUE_FIELDS},
    }


def _merge_into(kept: dict[str, Any], other: dict[str, Any]) -> None:
    """The kept row's own values stay; the other source only fills what it left empty."""
    if _stated_brand(other) and not _stated_brand(kept):
        kept["brand"] = other["brand"]
    for field in _VALUE_FIELDS:
        if field == "doses":
            kept["doses"] = kept["doses"] + other["doses"]
        elif not kept[field] and other[field]:
            # Crops of another country's label are not mixed with Algerian ones.
            if field == "target_crops" and other["country_source"] not in (None, "algeria"):
                continue
            kept[field] = other[field]
            if field in other["low_confidence_fields"]:
                kept["low_confidence_fields"] = [*kept["low_confidence_fields"], field]
    kept["sources"].append(_part(other))


def _search_key(row: dict[str, Any]) -> str:
    names = [part["name"] for part in row["sources"]] + [part["brand"] for part in row["sources"]]
    elements = [line["element"] for line in row["composition"]]
    words = [row["name"], row["brand"], row["category"], row["subcategory"], *names, *elements]
    return " ".join(dict.fromkeys(filter(None, (normalised(word) for word in words))))


def read_products(
    sources_dir: Path = SOURCES_DIR, images_dir: Path = IMAGES_DIR
) -> tuple[list[dict[str, Any]], list[Merge], dict[str, int]]:
    """Every product once, what was merged, and how many rows each file holds."""
    products: list[dict[str, Any]] = []
    merges: list[Merge] = []
    read: dict[str, int] = {}
    for source in SOURCES:
        rows = [
            _READERS[source](row, images_dir)
            for row in _first_json_block(sources_dir / FILES[source])
            if not normalised(str(row["name"])).startswith("sample product")
        ]
        read[source] = len(rows)
        for row in rows:
            row["sources"] = [_part(row)]
            kept = next((product for product in products if _same_product(product, row)), None)
            if kept is None:
                products.append(row)
            else:
                _merge_into(kept, row)
                merges.append(
                    Merge(
                        f"{kept['source']}:{kept['source_id']}",
                        f"{row['source']}:{row['source_id']}",
                    )
                )
    for product in products:
        product["search_key"] = _search_key(product)
    return products, merges, read


def load_products(
    db: Session, sources_dir: Path = SOURCES_DIR, images_dir: Path = IMAGES_DIR
) -> LoadResult:
    """Insert or update by (source, source_id); an unchanged row is not touched."""
    products, merges, read = read_products(sources_dir, images_dir)
    stored = {(row.source, row.source_id): row for row in db.scalars(select(CatalogProduct))}
    changed = 0
    for product in products:
        row = stored.get((product["source"], product["source_id"]))
        if row is None:
            row = CatalogProduct(
                id=uuid.uuid4(), source=product["source"], source_id=product["source_id"]
            )
            db.add(row)
        elif all(getattr(row, column) == product[column] for column in _COLUMNS):
            continue
        for column in _COLUMNS:
            setattr(row, column, product[column])
        row.updated_at = datetime.now(UTC)
        changed += 1
    db.flush()
    return LoadResult(read, merges, len(products), changed)


def summary(result: LoadResult) -> str:
    counts = ", ".join(f"{source} {count}" for source, count in result.read.items())
    merged = "".join(f"\n  merged {row.merged} into {row.kept}" for row in result.merges)
    return (
        f"product catalog ok: {result.products} products ({counts}, "
        f"{len(result.merges)} merged), {result.changed} added or changed{merged}"
    )
