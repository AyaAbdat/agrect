"""Exports (P6a, D-138): four templates in Excel and Word, money, names, links and email."""

from __future__ import annotations

import json
import struct
import zlib
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO
from urllib.parse import unquote
from zipfile import ZipFile
from zoneinfo import ZoneInfo

import pytest
from docx import Document
from docx.oxml.ns import qn
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import mailer
from app.core.config import REPO_ROOT, get_settings
from app.modules.exports.models import ExportLink
from app.modules.exports.naming import file_stem, joined, safe_name, scope_part
from app.modules.exports.render import number
from app.modules.farms.models import Farm
from app.modules.inputs import calc
from tests.test_access_api import _block, _invite, _join
from tests.test_cost_settings_api import _post
from tests.test_pivot_costs_api import _pivot, season  # noqa: F401 - the fixture season

TEMPLATES = ("pivot_costs", "irrigation_log", "attendance", "stock")
YEAR = {"from": "2026-01-01", "to": "2026-12-31"}


@pytest.fixture(autouse=True)
def _outbox() -> None:
    mailer.OUTBOX.clear()


def _png(width: int = 4, height: int = 2) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    rows = b"".join(b"\x00" + b"\x10\x80\x40" * width for _ in range(height))
    head = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def _body(template: str, kind: str = "xlsx", language: str = "en", **extra: object) -> dict:
    return {"template": template, "format": kind, "language": language, **YEAR, **extra}


def _export(client: TestClient, headers, farm, body: dict):
    response = client.post(f"/v1/farms/{farm.id}/exports", headers=headers, json=body)
    assert response.status_code == 200, response.text
    return response


def _name(response) -> str:
    return unquote(response.headers["content-disposition"].split("''", 1)[1])


def _book(content: bytes):
    return load_workbook(BytesIO(content))


def _cells(sheet) -> list[object]:
    return [cell.value for row in sheet.iter_rows() for cell in row if cell.value is not None]


def _table(sheet, first: str) -> list[dict[str, object]]:
    """The rows under the heading line that starts with ``first``."""
    rows = [[cell.value for cell in row] for row in sheet.iter_rows()]
    top = next(i for i, row in enumerate(rows) if row[0] == first)
    found = []
    for row in rows[top + 1 :]:
        if row[0] is None:
            break
        found.append(dict(zip(rows[top], row, strict=True)))
    return found


def _words(content: bytes) -> str:
    document = Document(BytesIO(content))
    parts = [paragraph.text for paragraph in document.paragraphs]
    parts += [cell.text for table in document.tables for row in table.rows for cell in row.cells]
    return "\n".join(parts)


@pytest.fixture
def farm_year(client: TestClient, season: dict) -> dict:  # noqa: F811
    """The pivot season plus a logo and two attendance days."""
    farm, owner = season["farm"], season["owner"]
    logo = client.put(
        f"/v1/farms/{farm.id}/logo",
        headers=owner,
        files={"file": ("logo.png", _png(), "image/png")},
    )
    assert logo.status_code == 204, logo.text
    ali = season["ali"]["id"]
    for day, arrival in (("2026-05-10", "08:00"), ("2026-05-11", "09:00")):
        saved = client.put(
            f"/v1/farms/{farm.id}/attendance",
            headers=owner,
            json={
                "date": day,
                "items": [
                    {
                        "worker_id": ali,
                        "status": "present",
                        "arrival_time": arrival,
                        "departure_time": "16:00",
                    }
                ],
            },
        )
        assert saved.status_code == 200, saved.text
    return season


# --- names -----------------------------------------------------------------------


def test_file_name_rule() -> None:
    start, end = date(2026, 11, 11), date(2026, 12, 10)
    pivot = scope_part("pivots", ["Pivot 4"], "fr")
    # The example of the task.
    expected = "NomFerme_CoutsPivot_Pivot4_2026-11-11_au_2026-12-10"
    assert file_stem("Nom ferme", "pivot_costs", pivot, start, end, "fr") == expected
    # Arabic files have French names; English files English ones.
    assert file_stem("Nom ferme", "pivot_costs", pivot, start, end, "ar") == expected
    assert (
        file_stem("Nom ferme", "pivot_costs", pivot, start, end, "en")
        == "NomFerme_PivotCosts_Pivot4_2026-11-11_to_2026-12-10"
    )
    assert joined("Domaine d'été & Fils n°2") == "DomaineDEteFilsN2"
    assert joined("مزرعة النخيل") == "مزرعةالنخيل"
    assert [scope_part(kind, None, "fr") for kind in ("pivots", "blocks", "people")] == [
        "TousPivots",
        "TousBlocs",
        "ToutPersonnel",
    ]
    assert scope_part("blocks", ["A", "B", "C"], "en") == "3Blocks"
    assert file_stem("///", "stock", "AllBlocks", start, end, "en").startswith("Farm_InputStock_")


def test_typed_name_is_made_safe() -> None:
    assert safe_name("My report.xlsx", "x", "xlsx") == "My report.xlsx"
    assert safe_name("report.pdf", "x", "docx") == "report.docx"
    assert safe_name('../..\\a:b*"c"\r\n', "x", "xlsx") == "-..-a-b-c-.xlsx"
    assert safe_name("  . ", "standard", "xlsx") == "standard.xlsx"
    assert safe_name(None, "standard", "pdf") == "standard.pdf"


def test_numbers_use_western_digits() -> None:
    assert number(Decimal("1234567.895"), 2, "en") == "1,234,567.90"
    assert number(Decimal("1234.5"), 2, "ar") == "1,234.50"
    assert number(Decimal("1234.5"), 2, "fr") == "1\u202f234,50"
    assert number(Decimal("0.250"), 3, "en", trim=True) == "0.25"
    assert number(1200, 0, "en", trim=True) == "1,200"


def test_per_week_vectors() -> None:
    data = json.loads((REPO_ROOT / "shared" / "test_vectors.json").read_text(encoding="utf-8"))
    for case in data["inputs"]:
        expected = Decimal(case["expected"]["per_week"])
        found = calc.per_week(Decimal(case["input"]["qty"]), int(case["input"]["days"]))
        assert found.quantize(expected, rounding=ROUND_HALF_UP) == expected, case["id"]
    with pytest.raises(calc.CalcInputError):
        calc.per_week(Decimal(1), 0)


# --- every template and format ------------------------------------------------------


@pytest.mark.parametrize("language", ["en", "fr", "ar"])
@pytest.mark.parametrize("template", TEMPLATES)
def test_each_template_opens_with_heading_and_logo(
    client: TestClient, farm_year: dict, template: str, language: str
) -> None:
    farm, owner = farm_year["farm"], farm_year["owner"]
    sheet_file = _export(client, owner, farm, _body(template, "xlsx", language))
    book = _book(sheet_file.content)
    for sheet in book:
        assert farm.name in _cells(sheet)
        assert any("2026-01-01" in str(value) for value in _cells(sheet))
        assert bool(sheet.sheet_view.rightToLeft) is (language == "ar")
    # openpyxl does not read pictures back without Pillow: count them in the file itself.
    parts = ZipFile(BytesIO(sheet_file.content)).namelist()
    pictures = [part for part in parts if part.startswith("xl/media/")]
    assert len(pictures) == len(book.sheetnames)
    assert _name(sheet_file).endswith(".xlsx") and _name(sheet_file).startswith("GreenValley_")

    word_file = _export(client, owner, farm, _body(template, "docx", language))
    document = Document(BytesIO(word_file.content))
    text = _words(word_file.content)
    assert farm.name in text and "2026-12-31" in text
    assert len(document.inline_shapes) == 1 and document.tables
    for table in document.tables:
        assert (table._tbl.tblPr.find(qn("w:bidiVisual")) is not None) is (language == "ar")

    page = _export(client, owner, farm, _body(template, "pdf", language)).json()
    # Without the mark, Arabic text would show these dates reversed.
    assert ("\u200e2026-01-01" in page["period"]) is (language == "ar")
    assert page["farm_name"] == farm.name and page["file_name"].endswith(".pdf")
    assert len(page["tables"]) == len(book.sheetnames)
    everything = text + json.dumps(page, ensure_ascii=False) + str([_cells(s) for s in book])
    assert not any("\u0660" <= sign <= "\u0669" for sign in everything)


def test_pivot_costs_figures_match_the_costs_page(client: TestClient, farm_year: dict) -> None:
    farm, owner = farm_year["farm"], farm_year["owner"]
    _pivot(client, farm, owner, "Pivot 2", None)
    made = _export(client, owner, farm, _body("pivot_costs"))
    assert _name(made) == "GreenValley_PivotCosts_AllPivots_2026-01-01_to_2026-12-31.xlsx"
    rows = _table(_book(made.content).worksheets[0], "Pivot")
    assert [row["Pivot"] for row in rows] == ["Pivot 1", "Pivot 2", "Total"]
    # The hand-checked season of test_pivot_costs_api.
    assert (rows[0]["Inputs (DZD)"], rows[0]["Sprays (DZD)"]) == (28000, 20000)
    assert (rows[0]["Diesel (DZD)"], rows[0]["Genset (DZD)"]) == (8070, 18000)
    assert (rows[0]["Total (DZD)"], rows[0]["DZD per ha"]) == (81770, 2044.25)
    assert str(rows[2]["Total (DZD)"]).startswith("=SUM(")

    one = _body("pivot_costs", "pdf", "fr", block_ids=[farm_year["block"]])
    page = _export(client, owner, farm, one).json()
    assert page["file_name"] == "GreenValley_CoutsPivot_Pivot1_2026-01-01_au_2026-12-31.pdf"
    assert [row[0] for row in page["tables"][0]["rows"]] == ["Pivot 1"]
    assert "81\u202f770,00" in page["tables"][0]["rows"][0]


def test_irrigation_log_has_runs_fertigation_and_filters(
    client: TestClient, farm_year: dict
) -> None:
    farm, owner = farm_year["farm"], farm_year["owner"]
    book = _book(_export(client, owner, farm, _body("irrigation_log")).content)
    assert book.sheetnames == ["Irrigation", "Pivot runs", "Fertigation"]
    runs = _table(book["Pivot runs"], "Date")
    assert [(row["Type"], row["Run hours"]) for row in runs[:2]] == [
        ("Irrigation", 24),
        ("Fertigation", 12),
    ]
    assert runs[0]["Date"].date() == date(2026, 5, 10)
    fertigation = _table(book["Fertigation"], "Date")
    assert fertigation[0]["Products"] == "Urea 100 kg"
    # Only June, and only what Ali did (the owner logged everything).
    june = _body("irrigation_log", **{"from": "2026-06-01", "to": "2026-06-30"})
    rows = _table(_book(_export(client, owner, farm, june).content)["Pivot runs"], "Date")
    assert [row["Type"] for row in rows] == ["Fertigation"]
    ali = _body("irrigation_log", worker_ids=[farm_year["ali"]["id"]])
    made = _export(client, owner, farm, ali)
    assert "Nothing in this period" in _cells(_book(made.content)["Pivot runs"])


def test_attendance_file(client: TestClient, farm_year: dict) -> None:
    farm, owner = farm_year["farm"], farm_year["owner"]
    may = {"from": "2026-05-01", "to": "2026-05-31"}
    made = _export(client, owner, farm, _body("attendance", **may))
    assert _name(made) == "GreenValley_Attendance_AllStaff_2026-05-01_to_2026-05-31.xlsx"
    book = _book(made.content)
    ali = next(row for row in _table(book["Per person"], "Person") if row["Person"] == "Ali")
    assert (ali["Present (days)"], ali["Hours"], ali["Labour cost (DZD)"]) == (2, 15, 4500)
    days = _table(book["Per day"], "Date")
    assert [(row["Arrival"], row["Hours"], row["Hours: source"]) for row in days] == [
        ("08:00", 8, "Calculated"),
        ("09:00", 7, "Calculated"),
    ]
    one = _body("attendance", language="fr", worker_ids=[farm_year["ali"]["id"]], **may)
    assert (
        _name(_export(client, owner, farm, one))
        == "GreenValley_Presences_Ali_2026-05-01_au_2026-05-31.xlsx"
    )


def test_stock_file_has_two_parts_with_formulas(client: TestClient, farm_year: dict) -> None:
    farm, owner = farm_year["farm"], farm_year["owner"]
    _post(
        client,
        owner,
        f"/v1/farms/{farm.id}/stock-moves",
        {
            "product_id": farm_year["urea"],
            "date": "2026-05-01",
            "qty": "400",
            "kind": "purchase",
        },
    )
    june = _body("stock", **{"from": "2026-06-01", "to": "2026-06-30"})
    book = _book(_export(client, owner, farm, june).content)
    now = {row["Product"]: row for row in _table(book["Stock now"], "Product")}
    assert (now["Urea"]["Amount"], now["Urea"]["Unit price (DZD)"]) == (300, 120)
    value = str(now["Urea"]["Value (DZD)"])
    assert value.startswith("=B") and "*D" in value
    assert str(now["Total"]["Value (DZD)"]).startswith("=SUM(E")
    (used,) = _table(book["Use in the period"], "Product")
    assert (used["Product"], used["Amount used"], used["Cost (DZD)"]) == ("Urea", 100, 12000)
    assert str(used["Per week"]).endswith("*7/30")
    # The printed page shows the same figures, calculated.
    page = _export(client, owner, farm, {**june, "format": "pdf"}).json()
    assert "23.333" in page["tables"][1]["rows"][0]
    urea = next(row for row in page["tables"][0]["rows"] if row[0] == "Urea")
    assert urea[-1] == "36,000.00"


def test_a_name_never_becomes_a_formula(client: TestClient, farm_year: dict) -> None:
    farm, owner = farm_year["farm"], farm_year["owner"]
    _post(client, owner, f"/v1/farms/{farm.id}/products", {"name": '=HYPERLINK("http://x";"y")'})
    sheet = _book(_export(client, owner, farm, _body("stock")).content)["Stock now"]
    (cell,) = [c for row in sheet.iter_rows() for c in row if "HYPERLINK" in str(c.value)]
    assert cell.data_type == "s"


def test_damaged_logo_does_not_stop_the_export(client: TestClient, farm_year: dict) -> None:
    farm, owner = farm_year["farm"], farm_year["owner"]
    broken = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    client.put(
        f"/v1/farms/{farm.id}/logo",
        headers=owner,
        files={"file": ("logo.png", broken, "image/png")},
    )
    for kind in ("xlsx", "docx"):
        assert _export(client, owner, farm, _body("stock", kind)).content[:2] == b"PK"


# --- access, blocks and money -------------------------------------------------------


def _member(client: TestClient, season: dict, name: str, **access: object):  # noqa: F811
    invite = _invite(
        client,
        season["farm"],
        season["owner"],
        email=f"{name}@example.com",
        first_name=name,
        **access,
    )
    return _join(client, invite)


def test_parts_farms_and_refused_filters(
    client: TestClient, farm_year: dict, make_user, make_farm, auth_header
) -> None:
    farm, owner = farm_year["farm"], farm_year["owner"]
    url = f"/v1/farms/{farm.id}/exports"
    stranger = make_user("other@agrect.app", "other-password")
    other_farm = make_farm(stranger, "Other", "35.6", "4.2")
    other = auth_header(stranger)
    parts = {
        "pivot_costs": "pivots_gensets",
        "irrigation_log": "irrigation_fertigation",
        "attendance": "team_tasks",
        "stock": "pests_spraying",
    }
    for template, part in parts.items():
        assert client.post(url, json=_body(template)).status_code == 401
        assert client.post(url, headers=other, json=_body(template)).status_code == 404
        # A viewer with the part may export; one with every other part may not.
        viewer = _member(client, farm_year, f"v-{template}", parts=[part])
        assert client.post(url, headers=viewer, json=_body(template)).status_code == 200
        rest = [row for row in parts.values() if row != part]
        without = _member(client, farm_year, f"w-{template}", parts=rest)
        for path, body in (
            (url, _body(template)),
            (f"{url}/link", _body(template)),
            (f"{url}/email", _body(template, email_to="a@b.dz", subject="x")),
        ):
            assert client.post(path, headers=without, json=body).status_code == 403, template

    def fields(**change: object) -> dict:
        found = client.post(url, headers=owner, json={**_body("stock"), **change})
        assert found.status_code == 422, found.text
        return found.json()["fields"]

    ali = farm_year["ali"]["id"]
    assert fields(to="2025-12-31") == {"to": "records.range_invalid"}
    assert fields(**{"from": "2020-01-01"}) == {"to": "records.range_too_long"}
    assert fields(worker_ids=[ali]) == {"worker_ids": "export.filter_not_used"}
    assert fields(template="attendance", block_ids=[farm_year["block"]]) == {
        "block_ids": "export.filter_not_used"
    }
    drip = _block(client, farm, owner, "Drip")
    assert fields(template="pivot_costs", block_ids=[drip]) == {"block_ids": "export.not_a_pivot"}
    foreign = _block(client, other_farm, other, "Theirs")
    gone = client.post(url, headers=owner, json=_body("stock", block_ids=[foreign]))
    assert gone.status_code == 404
    unknown = client.post(url, headers=owner, json=_body("attendance", worker_ids=[foreign]))
    assert unknown.status_code == 404


def test_chosen_block_member_sees_only_their_blocks(client: TestClient, farm_year: dict) -> None:
    farm, owner, mine = farm_year["farm"], farm_year["owner"], farm_year["block"]
    hidden = _pivot(client, farm, owner, "Hidden pivot", None)
    _post(
        client,
        owner,
        f"/v1/blocks/{hidden}/pivot/logs",
        {
            "kind": "fertigation",
            "date": "2026-06-20",
            "speed_pct": 100,
            "direction": "forward",
            "hours": "12",
            "products": [{"product_id": farm_year["urea"], "quantity": "50", "unit": "kg"}],
        },
    )
    member = _member(
        client,
        farm_year,
        "limited",
        parts=["pivots_gensets", "irrigation_fertigation", "pests_spraying"],
        all_blocks=False,
        block_ids=[mine],
    )
    for template in ("pivot_costs", "irrigation_log"):
        made = _export(client, member, farm, _body(template, "pdf"))
        assert "Hidden pivot" not in made.text and "Pivot 1" in made.text
        assert "_Pivot1_" in made.json()["file_name"]
        refused = client.post(
            f"/v1/farms/{farm.id}/exports", headers=member, json=_body(template, block_ids=[hidden])
        )
        assert refused.status_code == 404

    def urea_used(headers) -> str:
        page = _export(client, headers, farm, _body("stock", "pdf")).json()
        return next(row[1] for row in page["tables"][1]["rows"] if row[0] == "Urea")

    assert (urea_used(owner), urea_used(member)) == ("150.000", "100.000")


def test_pivot_runs_need_the_pivot_part(client: TestClient, farm_year: dict) -> None:
    member = _member(client, farm_year, "irrigator", parts=["irrigation_fertigation"])
    page = _export(client, member, farm_year["farm"], _body("irrigation_log", "pdf")).json()
    assert [table["title"] for table in page["tables"]] == ["Irrigation", "Fertigation"]
    assert page["tables"][1]["rows"] == []
    assert any("does not include pivots" in note for note in page["notes"])


def _headings(client: TestClient, headers, farm, template: str) -> list[str]:
    """Column names in the three formats, which must agree."""
    page = _export(client, headers, farm, _body(template, "pdf")).json()
    labels = [column["label"] for table in page["tables"] for column in table["columns"]]
    book = _book(_export(client, headers, farm, _body(template)).content)
    cells = [value for sheet in book for value in _cells(sheet)]
    words = _words(_export(client, headers, farm, _body(template, "docx")).content)
    assert all(label in cells and label in words for label in labels)
    if not any("DZD" in label for label in labels):
        assert "DZD" not in words and not any("DZD" in str(value) for value in cells)
    return labels


def test_money_columns_absent_without_the_switch(client: TestClient, farm_year: dict) -> None:
    farm, owner = farm_year["farm"], farm_year["owner"]
    parts = ["pivots_gensets", "team_tasks", "pests_spraying"]
    none = _member(client, farm_year, "nomoney", parts=parts)
    for template in ("pivot_costs", "attendance", "stock"):
        assert any("DZD" in label for label in _headings(client, owner, farm, template))
        assert not any("DZD" in label for label in _headings(client, none, farm, template))

    # Each switch shows its own columns; totals mix kinds and need every switch.
    inputs = _member(client, farm_year, "inputs", parts=parts, money=["inputs"])
    money = [name for name in _headings(client, inputs, farm, "pivot_costs") if "DZD" in name]
    assert money == ["Inputs (DZD)", "Sprays (DZD)"]
    assert "Value (DZD)" in _headings(client, inputs, farm, "stock")
    assert "Labour cost (DZD)" not in _headings(client, inputs, farm, "attendance")
    wages = _member(client, farm_year, "wages", parts=parts, money=["wages"])
    assert "Labour cost (DZD)" in _headings(client, wages, farm, "attendance")

    # Shared and emailed files follow the person who made them.
    url = f"/v1/farms/{farm.id}/exports"
    link = client.post(f"{url}/link", headers=none, json=_body("stock")).json()["url"]
    opened = client.get("/v1/exports/" + link.rsplit("/", 1)[1])
    assert opened.status_code == 200
    mail = client.post(
        f"{url}/email",
        headers=none,
        json=_body("stock", email_to="boss@example.com", subject="Stock"),
    )
    assert mail.status_code == 200, mail.text
    (attached,) = mailer.OUTBOX[-1].attachments
    for content in (opened.content, attached.content):
        assert not any("DZD" in str(value) for sheet in _book(content) for value in _cells(sheet))


# --- links and email ----------------------------------------------------------------


def test_link_is_hashed_expires_and_stops_with_the_farm(
    client: TestClient, db: Session, farm_year: dict
) -> None:
    farm, owner = farm_year["farm"], farm_year["owner"]
    url = f"/v1/farms/{farm.id}/exports/link"
    made = client.post(url, headers=owner, json=_body("stock", "pdf", file_name="My stock.pdf"))
    assert made.status_code == 201, made.text
    # A PDF is made by the browser: the link gives the Excel version.
    assert made.json()["file_name"] == "My stock.xlsx"
    assert made.json()["url"].startswith(get_settings().app_url)
    token = made.json()["url"].rsplit("/", 1)[1]
    row = db.scalars(select(ExportLink)).one()
    assert row.token_hash != token and token not in row.token_hash and len(row.token_hash) == 64
    left = row.expires_at - datetime.now(UTC)
    assert timedelta(hours=23, minutes=59) < left <= timedelta(hours=24)

    opened = client.get(f"/v1/exports/{token}")
    assert (opened.status_code, _name(opened)) == (200, "My stock.xlsx")
    assert _book(opened.content).sheetnames == ["Stock now", "Use in the period"]
    assert client.get(f"/v1/exports/{token}x").status_code == 404

    db.execute(update(Farm).where(Farm.id == farm.id).values(suspended_at=datetime.now(UTC)))
    db.commit()
    assert client.get(f"/v1/exports/{token}").status_code == 404
    db.execute(update(Farm).where(Farm.id == farm.id).values(suspended_at=None))
    db.execute(update(ExportLink).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    assert client.get(f"/v1/exports/{token}").status_code == 404
    # The next link removes the expired file; the line in the log stays.
    client.post(url, headers=owner, json=_body("stock"))
    db.expire_all()
    rows = db.scalars(select(ExportLink).order_by(ExportLink.created_at)).all()
    assert [row.content is None for row in rows] == [True, False]


def _link(client: TestClient, headers, farm, template: str = "stock", **extra: object) -> str:
    made = client.post(
        f"/v1/farms/{farm.id}/exports/link", headers=headers, json=_body(template, **extra)
    )
    assert made.status_code == 201, made.text
    return "/v1/exports/" + made.json()["url"].rsplit("/", 1)[1]


def _has_money(content: bytes) -> bool:
    return any("DZD" in str(value) for sheet in _book(content) for value in _cells(sheet))


def test_shared_files_hold_amounts_only_when_asked(client: TestClient, farm_year: dict) -> None:
    farm, owner = farm_year["farm"], farm_year["owner"]
    parts = ["pivots_gensets", "team_tasks", "pests_spraying"]
    none = _member(client, farm_year, "noamounts", parts=parts)
    for template in ("pivot_costs", "attendance", "stock"):
        # The owner's own download has them; a link does not, unless the box is ticked.
        assert _has_money(_export(client, owner, farm, _body(template)).content)
        for extra, shown in (({}, False), ({"include_amounts": True}, True)):
            for kind in ("xlsx", "pdf"):
                link = _link(client, owner, farm, template, format=kind, **extra)
                assert _has_money(client.get(link).content) is shown, (template, extra)
            client.post(
                f"/v1/farms/{farm.id}/exports/email",
                headers=owner,
                json=_body(template, email_to="a@b.dz", subject="x", **extra),
            )
            assert _has_money(mailer.OUTBOX[-1].attachments[0].content) is shown
        # The box gives nobody amounts they may not see themselves.
        link = _link(client, none, farm, template, include_amounts=True)
        assert not _has_money(client.get(link).content)


def test_owner_sees_who_shared_and_revokes(
    client: TestClient, db: Session, farm_year: dict, make_user, make_farm, auth_header
) -> None:
    farm, owner = farm_year["farm"], farm_year["owner"]
    member = _member(client, farm_year, "Sara", parts=["pests_spraying"], can_add=True)
    first = _link(client, member, farm, file_name="One")
    second = _link(client, owner, farm, file_name="Two", include_amounts=True)
    url = f"/v1/farms/{farm.id}/exports/links"
    listed = client.get(url, headers=owner).json()["links"]
    assert [(row["file_name"], row["include_amounts"], row["status"]) for row in listed] == [
        ("Two.xlsx", True, "active"),
        ("One.xlsx", False, "active"),
    ]
    mine = listed[1]
    assert mine["created_by_name"] == client.get("/v1/me", headers=member).json()["name"]
    made, ends = (datetime.fromisoformat(mine[key]) for key in ("created_at", "expires_at"))
    assert ends - made == timedelta(hours=24)
    assert timedelta(0) <= datetime.now(UTC) - made < timedelta(minutes=5)
    assert "token" not in json.dumps(listed)

    # Only the farm's owner reads the log or revokes.
    one = f"{url}/{mine['id']}"
    stranger = make_user("other@agrect.app", "other-password")
    theirs = make_farm(stranger, "Other", "35.6", "4.2")
    other = auth_header(stranger)
    match = {"If-Match": str(mine["version"])}
    admin = make_user("support@agrect.app", "support-password")
    admin.is_admin = True
    db.commit()
    support = auth_header(admin)
    for headers, status in ((member, 403), (other, 404), (support, 403)):
        assert client.get(url, headers=headers).status_code == status
        assert client.delete(one, headers={**headers, **match}).status_code == status
    wrong_farm = f"/v1/farms/{theirs.id}/exports/links/{mine['id']}"
    assert client.delete(wrong_farm, headers={**other, **match}).status_code == 404

    assert client.delete(one, headers=owner).status_code == 428
    assert client.delete(one, headers={**owner, "If-Match": "9"}).status_code == 409
    assert client.get(first).status_code == 200
    gone = client.delete(one, headers={**owner, **match})
    assert (gone.status_code, gone.json()["status"]) == (200, "revoked")
    assert client.get(first).status_code == 404
    assert client.get(second).status_code == 200
    db.expire_all()
    row = db.scalars(select(ExportLink).where(ExportLink.file_name == "One.xlsx")).one()
    assert row.content is None and row.revoked_by is not None

    # The log keeps the ended links.
    db.execute(update(ExportLink).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    after = client.get(url, headers=owner).json()["links"]
    assert [row["status"] for row in after] == ["expired", "revoked"]
    assert after[1]["revoked_at"] is not None and after[1]["revoked_by_name"]


def test_email_attaches_the_file_or_links_the_excel_version(
    client: TestClient, db: Session, farm_year: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    farm, owner = farm_year["farm"], farm_year["owner"]
    url = f"/v1/farms/{farm.id}/exports/email"

    def send(**change: object):
        body = _body("stock", "docx", email_to="buyer@example.com", subject="Stock <b>")
        return client.post(url, headers=owner, json={**body, **change})

    assert send(email_to="nobody").json()["fields"] == {"email_to": "export.email_invalid"}
    assert send(email_to="a@b.dz, c@d.dz").json()["fields"] == {"email_to": "export.email_invalid"}
    assert send(subject=" ").json()["fields"] == {"subject": "export.subject_required"}
    assert mailer.OUTBOX == []

    # No mail key in tests: nothing is sent, and the answer says so.
    word = send(subject="Stock\r\nBcc: x@y.dz")
    assert (word.status_code, word.json()["sent"]) == (200, False)
    mail = mailer.OUTBOX[-1]
    assert mail.subject == "Stock Bcc: x@y.dz"
    assert [file.name for file in mail.attachments] == [word.json()["file_name"]]
    assert farm.name in _words(mail.attachments[0].content)
    assert db.scalars(select(ExportLink)).all() == []

    send(format="pdf")
    mail = mailer.OUTBOX[-1]
    link = db.scalars(select(ExportLink)).one()
    assert mail.attachments == () and link.file_name.endswith(".xlsx")
    token = mail.text.rsplit("/", 1)[1].strip()
    end = link.expires_at.astimezone(ZoneInfo(farm.timezone))
    assert f"until {end:%Y-%m-%d %H:%M}:" in mail.text
    assert client.get(f"/v1/exports/{token}").status_code == 200

    # With a key, Brevo gets the file in base64.
    sent: list[dict] = []

    class _Accepted:
        status_code = 201

    monkeypatch.setattr(get_settings(), "brevo_api_key", "test-key")
    monkeypatch.setattr(
        mailer.httpx, "post", lambda _url, **call: sent.append(call["json"]) or _Accepted()
    )
    assert send().json()["sent"] is True
    (file,) = sent[0]["attachment"]
    assert file["name"].endswith(".docx") and file["content"].startswith("UEs")
