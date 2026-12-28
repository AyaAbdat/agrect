"""The global product catalogue (P7, D-137): loader, doses, search and add to stock."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.catalog import product_sources, products
from app.modules.catalog.models import CatalogProduct
from app.modules.catalog.product_sources import load_products, read_products
from app.modules.inputs.models import Price, StockMove
from app.modules.operations.models import Product
from tests.test_access_api import _invite, _join, _setup

# Totals stated by each file's own extraction log.
STATED = {"timac": 16, "profert": 194, "preferred": 93}
MERGED = {
    ("profert:basta", "preferred:P009"),
    ("profert:heliosol", "preferred:P039"),
    ("profert:sequestrene", "preferred:P078"),
    ("profert:tradecitrus", "preferred:P088"),
}


@pytest.fixture
def catalog(db: Session) -> Session:
    load_products(db)
    db.commit()
    return db


@pytest.fixture
def owner_header(make_user, auth_header) -> dict[str, str]:
    return auth_header(make_user("reader@agrect.app", "reader-password"))


def _row(db: Session, source: str, source_id: str) -> CatalogProduct:
    return db.scalars(
        select(CatalogProduct).where(
            CatalogProduct.source == source, CatalogProduct.source_id == source_id
        )
    ).one()


def test_loader_counts_merges_and_second_run(db: Session) -> None:
    first = load_products(db)
    db.commit()
    assert first.read == STATED
    assert {(merge.kept, merge.merged) for merge in first.merges} == MERGED
    assert first.products == sum(STATED.values()) - len(MERGED) == 299
    assert db.scalar(select(func.count()).select_from(CatalogProduct)) == 299
    before = {row.id: row.updated_at for row in db.scalars(select(CatalogProduct))}

    second = load_products(db)
    db.commit()
    db.expire_all()
    assert (second.changed, second.products, second.merges) == (0, 299, first.merges)
    assert {row.id: row.updated_at for row in db.scalars(select(CatalogProduct))} == before


def test_values_keep_their_source_and_doubts(catalog: Session) -> None:
    ksc = _row(catalog, "timac", "ksc-i")
    assert "composition" in ksc.low_confidence_fields
    assert {line["low_confidence"] for line in ksc.composition} == {True}
    assert all(claim["marketing_claim"] for claim in ksc.technology_claims)
    assert ksc.doses == []

    basta = _row(catalog, "profert", "basta")
    assert basta.brand == "BASF"
    assert (basta.composition[0]["value"], basta.composition[0]["unit"]) == ("150", "g/L")
    # Filled from the other list, which keeps its name on the line.
    assert basta.packaging == [{"size": "5", "unit": "L", "container": None, "source": "list"}]
    assert [part["source"] for part in basta.sources] == ["profert", "preferred"]

    # No figure in the sources stays no figure.
    assert _row(catalog, "preferred", "P061").composition == []
    assert "composition" in _row(catalog, "preferred", "P005").low_confidence_fields


def test_sample_rows_dropped_and_brands_kept_apart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def write(name: str, rows: list[dict]) -> None:
        (tmp_path / name).write_text(f"# x\n```json\n{json.dumps(rows)}\n```\n", encoding="utf-8")

    def row(number: int, name: str, brand: str | None) -> dict:
        return {"product_id": f"P{number}", "name": name, "brand": brand, "category": "ENGRAIS"}

    write("Products_database.md", [
        row(1, "Sample product 1", None),
        row(2, "Dupé 20", "ACME"),
        row(3, "DUPE-20", None),
        row(4, "Dupe 20", "Other"),
    ])  # fmt: skip
    monkeypatch.setattr(product_sources, "SOURCES", ("preferred",))
    found, merges, read = read_products(tmp_path, tmp_path)
    assert read == {"preferred": 3}
    assert [(p["source_id"], p["brand"]) for p in found] == [("P2", "ACME"), ("P4", "Other")]
    assert merges == [("preferred:P2", "preferred:P3")]


def test_foreign_doses_never_leave_the_api(
    client: TestClient, catalog: Session, owner_header: dict[str, str]
) -> None:
    # CHLOROFET: doses from the label sold in Jordan.
    foreign = _row(catalog, "preferred", "P015")
    assert foreign.doses and {d["dose_hidden_reason"] for d in foreign.doses} == {"foreign_label"}
    found = client.get(f"/v1/catalog/products/{foreign.id}", headers=owner_header).json()
    assert (found["doses"], found["doses_status"]) == ([], "not_enough_data")

    # Every product: only Algerian doses, and no trace of the others.
    hidden = shown = 0
    for row in catalog.scalars(select(CatalogProduct)):
        text = client.get(f"/v1/catalog/products/{row.id}", headers=owner_header).text
        body = json.loads(text)
        kept = [d for d in row.doses if d["country_source"] == "algeria"]
        assert len(body["doses"]) == len(kept)
        assert "dose_hidden_reason" not in text and "foreign_label" not in text
        shown += len(kept)
        hidden += len(row.doses) - len(kept)
    assert shown == 288 + 1  # Profert, and AMPLIGO from the Algerian index
    assert hidden == 172 - 1

    listed = client.get("/v1/catalog/products?limit=100", headers=owner_header).text
    assert "dose" not in listed


def test_profert_doses_only_from_its_own_documents(
    client: TestClient,
    db: Session,
    owner_header: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page = "https://www.profert.dz/fr/index.php/produit/x/"

    def dose(source: str | None, unit: str) -> dict:
        return {"crop": "Blé", "value_min": 1, "value_max": 2, "unit": unit, "source": source}

    def row(name: str, url: str, doses: list[dict]) -> dict:
        return {
            "id": name.lower(), "name": name, "brand": None, "category": "Nutrition",
            "subcategory": None, "source_url": url, "low_confidence": False, "dose": doses,
        }  # fmt: skip

    own = [
        dose("website", "own-1"),
        dose("Catalogue-phytosanitaire_profert.pdf p.33", "own-2"),
        dose("FT-Céréales-11-2022-Fr.pdf p.59", "own-3"),
        dose("Catalogue-Biocontrole-Fr-2026.pdf p.21", "own-4"),
    ]
    others = [
        dose("Etiquette-fabricant.pdf p.2", "other-1"),
        dose("https://www.vapco.net/x", "other-2"),
        dose("Copie Catalogue-phytosanitaire_profert.pdf p.3", "other-3"),
        dose(None, "other-4"),
    ]
    rows = [
        row("Mixed", page, own + others),
        row("Elsewhere", "https://www.maker.example/x", [dose("website", "other-5")]),
    ]
    text = f"# x\n```json\n{json.dumps(rows)}\n```\n"
    (tmp_path / "Profert_database.md").write_text(text, encoding="utf-8")
    monkeypatch.setattr(product_sources, "SOURCES", ("profert",))
    load_products(db, tmp_path, tmp_path)
    db.commit()

    mixed, elsewhere = _row(db, "profert", "mixed"), _row(db, "profert", "elsewhere")
    reasons = [d["dose_hidden_reason"] for d in mixed.doses]
    assert reasons == [None] * 4 + ["not_own_document"] * 4
    shown = client.get(f"/v1/catalog/products/{mixed.id}", headers=owner_header)
    assert [d["unit"] for d in shown.json()["doses"]] == ["own-1", "own-2", "own-3", "own-4"]
    assert "other-" not in shown.text and "not_own_document" not in shown.text
    nothing = client.get(f"/v1/catalog/products/{elsewhere.id}", headers=owner_header).json()
    assert (nothing["doses"], nothing["doses_status"]) == ([], "not_enough_data")


def test_list_search_filters_and_pages(
    client: TestClient, catalog: Session, owner_header: dict[str, str]
) -> None:
    def get(query: str = "") -> dict:
        found = client.get(f"/v1/catalog/products{query}", headers=owner_header)
        assert found.status_code == 200, found.text
        return found.json()

    totals = {name: get(f"?filter={name}")["total"] for name in ("timac", "mixed", "preferred")}
    assert totals == {"timac": 16, "mixed": 194, "preferred": 93}
    assert get()["total"] == 299
    pages = [
        p["id"]
        for offset in range(0, 299, 100)
        for p in get(f"?limit=100&offset={offset}")["products"]
    ]  # noqa: E501
    assert len(set(pages)) == 299

    assert [p["name"] for p in get("?q=FERTILEADER 954")["products"]] == ["FERTILEADER 954"]
    basta = get("?q=bàsta")["products"]
    assert [(p["name"], p["sources"]) for p in basta] == [("Basta®", ["profert", "preferred"])]
    assert get("?q=clomazone&type=crop_protection")["total"] >= 1
    assert get("?q=clomazone&type=seed")["total"] == 0
    assert get("?type=seed")["total"] == 14
    assert get("?q=%25")["total"] == 299  # nothing to search for
    assert client.get("/v1/catalog/products?filter=x", headers=owner_header).status_code == 422
    assert client.get("/v1/catalog/products").status_code == 401


def test_image_only_when_on_disk(
    client: TestClient,
    catalog: Session,
    owner_header: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    row = _row(catalog, "timac", "timasprint")
    url = f"/v1/catalog/products/{row.id}"
    if row.image_path is None:
        assert client.get(url, headers=owner_header).json()["has_image"] is False
        assert client.get(f"{url}/image", headers=owner_header).status_code == 404

    (tmp_path / "timac").mkdir()
    (tmp_path / "timac" / "timasprint_1.png").write_bytes(b"\x89PNG\r\n\x1a\nx")
    monkeypatch.setattr(products, "IMAGES_DIR", tmp_path)
    load_products(catalog, images_dir=tmp_path)
    catalog.commit()
    assert client.get(url, headers=owner_header).json()["has_image"] is True
    image = client.get(f"{url}/image", headers=owner_header)
    assert (image.status_code, image.headers["content-type"]) == (200, "image/png")
    # A path that leaves the folder is refused.
    row.image_path = "../secret.png"
    (tmp_path.parent / "secret.png").write_bytes(b"x")
    catalog.commit()
    assert client.get(f"{url}/image", headers=owner_header).status_code == 404


def test_add_from_catalog(
    client: TestClient, catalog: Session, make_user, make_farm, auth_header
) -> None:
    farm, headers = _setup(make_user, make_farm, auth_header)
    npk = _row(catalog, "preferred", "P053")  # NPK 12-12-36
    url = f"/v1/farms/{farm.id}/stock/from-catalog"
    body = {
        "catalog_product_id": str(npk.id),
        "quantity": "4",
        "unit": "kg",
        "pack_size": "25",
        "unit_price_dzd": "300",
    }
    added = client.post(url, headers=headers, json=body)
    assert added.status_code == 201, added.text
    assert (added.json()["created"], added.json()["qty"], added.json()["unit"]) == (
        True,
        "100",
        "kg",
    )
    product = catalog.scalars(select(Product).where(Product.farm_id == farm.id)).one()
    assert (product.catalog_product_id, product.name) == (npk.id, "NPK 12-12-36")
    assert (product.nutrient_n_pct, product.nutrient_p2o5_pct, product.nutrient_k2o_pct) == (
        Decimal(12),
        Decimal(12),
        Decimal(36),
    )
    move = catalog.scalars(select(StockMove)).one()
    assert (move.product_id, move.qty, move.kind.value) == (product.id, Decimal(100), "purchase")
    price = catalog.scalars(select(Price)).one()
    assert (price.product_id, price.dzd_per_unit) == (product.id, Decimal(300))

    # Again, in grams and without a price: the same product, more stock.
    more = client.post(
        url,
        headers=headers,
        json={"catalog_product_id": str(npk.id), "quantity": "500", "unit": "g"},
    )
    assert (more.json()["created"], more.json()["qty"]) == (False, "0.5")
    stock = client.get(f"/v1/farms/{farm.id}/stock", headers=headers).json()["items"]
    assert [(i["product_name"], Decimal(i["on_hand"])) for i in stock] == [
        ("NPK 12-12-36", Decimal("100.5"))
    ]
    listed = client.get(f"/v1/farms/{farm.id}/products", headers=headers).json()["products"]
    assert [(p["custom"], p["catalog_product_id"]) for p in listed] == [(False, str(npk.id))]

    def refused(**change: object) -> dict:
        found = client.post(url, headers=headers, json={**body, **change})
        assert found.status_code == 422, found.text
        return found.json()["fields"]

    assert refused(quantity="0") == {"quantity": "stock.quantity_positive"}
    assert refused(pack_size="0") == {"pack_size": "stock.pack_size_positive"}
    assert refused(unit_price_dzd="0") == {"unit_price_dzd": "inputs.price_must_be_positive"}
    assert refused(unit="l") == {"unit": "stock.unit_mismatch"}
    missing = client.post(url, headers=headers, json={**body, "catalog_product_id": str(farm.id)})
    assert missing.status_code == 404


def test_label_values_copied_only_when_sure(
    client: TestClient, catalog: Session, make_user, make_farm, auth_header
) -> None:
    farm, headers = _setup(make_user, make_farm, auth_header)

    def add(source: str, source_id: str) -> Product:
        row = _row(catalog, source, source_id)
        made = client.post(
            f"/v1/farms/{farm.id}/stock/from-catalog",
            headers=headers,
            json={"catalog_product_id": str(row.id), "quantity": "1", "unit": "kg"},
        )
        assert made.status_code == 201, made.text
        return catalog.get_one(Product, made.json()["product_id"])

    # The label was read from a picture: the farm enters the grade itself.
    assert add("timac", "ksc-i").nutrient_n_pct is None
    clomaz = add("profert", "clomaz")
    assert (clomaz.kind.value, clomaz.active_ingredient) == (
        "crop_protection",
        "Clomazone 360 g/L",
    )
    # Never from another country's label.
    foreign = add("preferred", "P015")
    assert (foreign.preharvest_interval_days, foreign.reentry_h) == (None, None)

    # A name the farm already uses for its own product.
    client.post(f"/v1/farms/{farm.id}/products", headers=headers, json={"name": "FERTILEADER 954"})
    taken = client.post(
        f"/v1/farms/{farm.id}/stock/from-catalog",
        headers=headers,
        json={
            "catalog_product_id": str(_row(catalog, "timac", "fertileader-954").id),
            "quantity": "1",
            "unit": "l",
        },
    )
    assert taken.json()["fields"] == {"name": "operations.product_name_taken"}


def test_from_catalog_access_and_money(
    client: TestClient, catalog: Session, make_user, make_farm, auth_header
) -> None:
    farm, headers = _setup(make_user, make_farm, auth_header)
    row = _row(catalog, "timac", "timasprint")
    url = f"/v1/farms/{farm.id}/stock/from-catalog"
    body = {"catalog_product_id": str(row.id), "quantity": "2", "unit": "kg", "pack_size": "50"}

    def member(name: str, **access: object) -> dict[str, str]:
        return _join(
            client,
            _invite(client, farm, headers, email=f"{name}@example.com", first_name=name, **access),
        )

    viewer = member("viewer", parts=["pests_spraying"])
    assert client.post(url, headers=viewer, json=body).status_code == 403
    other_part = member("water", parts=["irrigation_fertigation"], can_add=True)
    assert client.post(url, headers=other_part, json=body).status_code == 403
    stranger = auth_header(make_user("other@agrect.app", "other-password"))
    assert client.post(url, headers=stranger, json=body).status_code == 404

    staff = member("staff", parts=["pests_spraying"], can_add=True)
    priced = client.post(url, headers=staff, json={**body, "unit_price_dzd": "90"})
    assert (priced.status_code, priced.json()["code"]) == (403, "money.forbidden")
    assert catalog.scalar(select(func.count()).select_from(Price)) == 0
    assert client.post(url, headers=staff, json=body).status_code == 201
    buyer = member("buyer", parts=["pests_spraying"], can_add=True, money=["inputs"])
    assert client.post(url, headers=buyer, json={**body, "unit_price_dzd": "90"}).status_code == 201
    assert catalog.scalar(select(func.count()).select_from(Price)) == 1


def test_custom_product_needs_only_a_name_and_stays_in_its_farm(
    client: TestClient, catalog: Session, make_user, make_farm, auth_header
) -> None:
    farm, headers = _setup(make_user, make_farm, auth_header)
    other = make_user("other@agrect.app", "other-password")
    other_farm = make_farm(other, "Other", "35.6", "4.2")
    made = client.post(
        f"/v1/farms/{farm.id}/products", headers=headers, json={"name": "My compost tea"}
    )
    assert made.status_code == 201, made.text
    assert (made.json()["custom"], made.json()["kind"], made.json()["unit"]) == (
        True,
        "other",
        "unit",
    )
    theirs = client.get(f"/v1/farms/{other_farm.id}/products", headers=auth_header(other)).json()
    assert theirs["products"] == []
    assert (
        client.get(f"/v1/farms/{farm.id}/products", headers=auth_header(other)).status_code == 404
    )
    found = client.get("/v1/catalog/products?q=compost tea", headers=auth_header(other)).json()
    assert found["total"] == 0
