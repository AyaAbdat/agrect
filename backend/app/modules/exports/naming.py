"""File names (D-138): FarmName_Report_Scope_DateRange.ext

Dates are year first, there is no language code. English files have English names; French and
Arabic files have French names (Arabic is only inside the file).
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date

_REPORT = {
    "pivot_costs": ("PivotCosts", "CoutsPivot"),
    "irrigation_log": ("IrrigationFertigation", "IrrigationFertigation"),
    "attendance": ("Attendance", "Presences"),
    "stock": ("InputStock", "StockIntrants"),
}
_ALL = {
    "pivots": ("AllPivots", "TousPivots"),
    "blocks": ("AllBlocks", "TousBlocs"),
    "people": ("AllStaff", "ToutPersonnel"),
}
_MANY = {
    "pivots": ("Pivots", "Pivots"),
    "blocks": ("Blocks", "Blocs"),
    "people": ("People", "Personnes"),
}
_FARM = ("Farm", "Ferme")
_PART_MAX = 40


def joined(text: str) -> str:
    """Words joined with capitals, no accents, signs or spaces: "Ferme d'été 2" -> FermeDEte2."""
    plain = "".join(
        char
        for char in unicodedata.normalize("NFKD", text)
        if not (unicodedata.combining(char) and ord(char) < 0x0370)
    )
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFC", plain))
    return "".join(word[0].upper() + word[1:] for word in words)[:_PART_MAX]


def scope_part(kind: str, names: list[str] | None, language: str) -> str:
    """One name, a count of several, or "all" when nothing was chosen (None)."""
    index = 0 if language == "en" else 1
    if names is None:
        return _ALL[kind][index]
    if len(names) == 1 and joined(names[0]):
        return joined(names[0])
    return f"{len(names)}{_MANY[kind][index]}"


def file_stem(
    farm_name: str, template: str, scope: str, start: date, end: date, language: str
) -> str:
    index = 0 if language == "en" else 1
    between = "to" if language == "en" else "au"
    farm = joined(farm_name) or _FARM[index]
    days = f"{start.isoformat()}_{between}_{end.isoformat()}"
    return f"{farm}_{_REPORT[template][index]}_{scope}_{days}"


def safe_name(typed: str | None, stem: str, extension: str) -> str:
    """The typed name without path or control signs, or the standard one; always `.extension`."""
    text = "".join(char for char in typed or "" if char.isprintable())
    text = re.sub(r'[\\/:*?"<>|]+', "-", text)
    text = re.sub(r"\.(pdf|xlsx|docx)$", "", text.strip(), flags=re.IGNORECASE).strip(" .")
    return f"{text[:180] or stem}.{extension}"
