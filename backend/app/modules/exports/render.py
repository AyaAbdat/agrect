"""A report as an Excel file, a Word file or the data of the printable page.

Every number uses Western digits, in Arabic too. Arabic files read right to left.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO
from typing import Any

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.image.image import Image as DocxImage
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell
from openpyxl.drawing.image import Image as SheetImage
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.modules.exports.reports import Column, Report, Table
from app.modules.exports.schemas import PrintColumnOut, PrintOut, PrintTableOut
from app.modules.exports.texts import tx

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_LOGO_PX = 56
_HEAD_FILL = PatternFill("solid", fgColor="E3F4E6")


# --- values --------------------------------------------------------------------


def number(value: Decimal | int, digits: int, language: str, trim: bool = False) -> str:
    """1234.5 -> 1,234.50 (English, Arabic) or 1 234,50 (French)."""
    rounded = Decimal(value).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    text = f"{rounded:,.{digits}f}"
    if trim and "." in text:
        text = text.rstrip("0").rstrip(".")
    if language == "fr":
        text = text.replace(",", "\u202f").replace(".", ",")
    return text


def shown(value: Any, column: Column, language: str) -> str:
    if value is None or value == "":
        return "—"
    if column.kind == "number":
        return number(value, column.digits, language)
    return value.isoformat() if isinstance(value, date) else str(value)


def _sum(table: Table, column: Column) -> Decimal | None:
    known = [Decimal(row[column.key]) for row in table.rows if row.get(column.key) is not None]
    return sum(known, Decimal(0)) if known else None


def _has_total(table: Table) -> bool:
    return len(table.rows) > 1 and any(column.summed for column in table.columns)


def _total_texts(table: Table, language: str) -> list[str]:
    first, *others = table.columns
    return [
        tx(language, "total"),
        *(shown(_sum(table, col), col, language) if col.summed else "" for col in others),
    ]


# --- printable page --------------------------------------------------------------


def print_data(report: Report, file_name: str) -> PrintOut:
    return PrintOut(
        file_name=file_name,
        farm_name=report.farm_name,
        title=report.title,
        period=report.period,
        scope=report.scope,
        notes=report.notes,
        tables=[
            PrintTableOut(
                title=table.title,
                columns=[
                    PrintColumnOut(label=col.label, numeric=col.kind == "number")
                    for col in table.columns
                ],
                rows=[
                    [shown(row.get(col.key), col, report.language) for col in table.columns]
                    for row in table.rows
                ],
                total=_total_texts(table, report.language) if _has_total(table) else None,
                empty=table.empty,
            )
            for table in report.tables
        ],
    )


# --- Excel ---------------------------------------------------------------------


class _Logo(SheetImage):
    """A picture given as bytes with its size (openpyxl reads sizes with a library we skip)."""

    def __init__(self, blob: bytes, kind: str, width: int, height: int) -> None:
        self.ref = BytesIO(blob)
        self.blob = blob
        self.format = kind
        self.width, self.height = width, height
        self.anchor = "A1"

    def _data(self) -> bytes:
        return self.blob


def _put(cell: Cell, value: Any, column: Column | None = None) -> None:
    if isinstance(value, str):
        # Always text: a name starting with "=" must never run as a formula.
        cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
        cell.data_type = "s"
    else:
        cell.value = value
    if column is not None and column.kind == "number":
        cell.number_format = "#,##0" + ("." + "0" * column.digits if column.digits else "")
    elif column is not None and column.kind == "date":
        cell.number_format = "yyyy-mm-dd"


def _sheet_head(sheet: Worksheet, report: Report, logo: bytes | None) -> int:
    """Logo, farm, title, period and scope; returns the row of the table's headings."""
    row = 1
    if logo is not None:
        image = DocxImage.from_blob(logo)
        scale = _LOGO_PX / max(image.px_width, image.px_height)
        sheet.add_image(
            _Logo(logo, image.ext, round(image.px_width * scale), round(image.px_height * scale)),
            "A1",
        )
        sheet.row_dimensions[1].height = 46
        row = 2
    for text, font in (
        (report.farm_name, Font(bold=True, size=14)),
        (report.title, Font(bold=True, size=12)),
        (report.period, Font()),
        (report.scope, Font()),
    ):
        _put(sheet.cell(row, 1), text)
        sheet.cell(row, 1).font = font
        row += 1
    return row + 1


def _sheet_table(sheet: Worksheet, report: Report, table: Table, top: int) -> int:
    columns = table.columns
    letters = {col.key: get_column_letter(i) for i, col in enumerate(columns, start=1)}
    for index, col in enumerate(columns, start=1):
        cell = sheet.cell(top, index)
        _put(cell, col.label)
        cell.font = Font(bold=True)
        cell.fill = _HEAD_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        widest = max(
            (len(shown(row.get(col.key), col, report.language)) for row in table.rows), default=0
        )
        sheet.column_dimensions[letters[col.key]].width = min(max(widest, 10) + 3, 50)
    if not table.rows:
        _put(sheet.cell(top + 1, 1), table.empty)
        return top + 2
    for line, row in enumerate(table.rows, start=top + 1):
        for index, col in enumerate(columns, start=1):
            value = row.get(col.key)
            if value is not None and col.formula is not None:
                value = None
                sheet.cell(line, index).value = "=" + col.formula.format(r=line, **letters)
            if value is not None:
                _put(sheet.cell(line, index), value, col)
            elif col.formula is not None:
                sheet.cell(line, index).number_format = "#,##0." + "0" * col.digits
    end = top + len(table.rows)
    if _has_total(table):
        _put(sheet.cell(end + 1, 1), tx(report.language, "total"))
        for index, col in enumerate(columns, start=1):
            if col.summed and _sum(table, col) is not None:
                cell = sheet.cell(end + 1, index)
                letter = letters[col.key]
                cell.value = f"=SUM({letter}{top + 1}:{letter}{end})"
                cell.number_format = "#,##0" + ("." + "0" * col.digits if col.digits else "")
            sheet.cell(end + 1, index).font = Font(bold=True)
        end += 1
    return end + 1


def to_xlsx(report: Report, logo: bytes | None) -> bytes:
    """One sheet per table, each with the farm's heading."""
    book = Workbook()
    book.remove(book.active)
    for table in report.tables:
        sheet = book.create_sheet(table.title[:31])
        sheet.sheet_view.rightToLeft = report.language == "ar"
        top = _sheet_head(sheet, report, logo)
        end = _sheet_table(sheet, report, table, top)
        sheet.freeze_panes = sheet.cell(top + 1, 1)
        for offset, note in enumerate(report.notes, start=1):
            _put(sheet.cell(end + offset, 1), note)
            sheet.cell(end + offset, 1).font = Font(italic=True, color="6B7280")
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = 1, 0
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
    out = BytesIO()
    book.save(out)
    return out.getvalue()


# --- Word ----------------------------------------------------------------------


def _flag(parent: Any, name: str) -> None:
    parent.append(OxmlElement(name))


def _write(paragraph: Any, text: str, rtl: bool, *, size: float, bold: bool = False) -> None:
    run = paragraph.add_run(ILLEGAL_CHARACTERS_RE.sub("", text))
    run.bold = bold
    run.font.size = Pt(size)
    if rtl:
        properties = run._r.get_or_add_rPr()
        # Arabic script takes its own bold and size.
        if bold:
            _flag(properties, "w:bCs")
        size_cs = OxmlElement("w:szCs")
        size_cs.set(qn("w:val"), str(int(size * 2)))
        properties.append(size_cs)
        _flag(properties, "w:rtl")
        paragraph._p.get_or_add_pPr().insert(0, OxmlElement("w:bidi"))


def _word_table(document: Any, report: Report, table: Table, rtl: bool) -> None:
    _write(document.add_paragraph(), table.title, rtl, size=12, bold=True)
    if not table.rows:
        _write(document.add_paragraph(), table.empty, rtl, size=10)
        return
    lines = [
        [shown(row.get(c.key), c, report.language) for c in table.columns] for row in table.rows
    ]
    if _has_total(table):
        lines.append(_total_texts(table, report.language))
    grid = document.add_table(rows=1 + len(lines), cols=len(table.columns))
    grid.style = "Table Grid"
    if rtl:
        grid._tbl.tblPr.insert(1, OxmlElement("w:bidiVisual"))
    size = 8 if len(table.columns) > 9 else 9
    last = len(lines) if _has_total(table) else None
    for number_, texts in enumerate([[c.label for c in table.columns], *lines]):
        # python-docx finds cells slowly one by one: take the row's cells once.
        for cell, text, column in zip(grid.rows[number_].cells, texts, table.columns, strict=True):
            paragraph = cell.paragraphs[0]
            _write(paragraph, text, rtl, size=size, bold=number_ in (0, last))
            if column.kind == "number" and number_ > 0:
                # "End" of the line: right in French and English, left in Arabic.
                paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    header = grid.rows[0]._tr.get_or_add_trPr()
    _flag(header, "w:tblHeader")


def to_docx(report: Report, logo: bytes | None) -> bytes:
    rtl = report.language == "ar"
    document = Document()
    section = document.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = Cm(29.7), Cm(21)
    section.left_margin = section.right_margin = Cm(1.5)
    section.top_margin = section.bottom_margin = Cm(1.5)
    if logo is not None:
        holder = document.add_paragraph()
        holder.add_run().add_picture(BytesIO(logo), height=Cm(1.5))
        if rtl:
            holder._p.get_or_add_pPr().insert(0, OxmlElement("w:bidi"))
    _write(document.add_paragraph(), report.farm_name, rtl, size=16, bold=True)
    _write(document.add_paragraph(), report.title, rtl, size=13, bold=True)
    _write(document.add_paragraph(), f"{report.period} · {report.scope}", rtl, size=10)
    for table in report.tables:
        _word_table(document, report, table, rtl)
        document.add_paragraph()
    for note in report.notes:
        _write(document.add_paragraph(), note, rtl, size=9)
    out = BytesIO()
    document.save(out)
    return out.getvalue()
