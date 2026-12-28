"""Words of the exported files and their email, in English, French and Arabic."""

from __future__ import annotations

from datetime import date

_LANGS = ("en", "fr", "ar")

_T: dict[str, tuple[str, str, str]] = {
    "title.pivot_costs": ("Costs per pivot", "Coûts par pivot", "التكاليف لكل محور"),
    "title.irrigation_log": (
        "Irrigation and fertigation log",
        "Registre d'irrigation et de fertigation",
        "سجل الري والتسميد بالري",
    ),
    "title.attendance": ("Attendance", "Présences", "الحضور"),
    "title.stock": ("Input stock", "Stock d'intrants", "مخزون المدخلات"),
    "period": ("From {a} to {b}", "Du {a} au {b}", "من {a} إلى {b}"),
    "scope.blocks_all": ("All blocks", "Tous les blocs", "كل القطع"),
    "scope.pivots_all": ("All pivots", "Tous les pivots", "كل المحاور"),
    "scope.people_all": ("All staff", "Tout le personnel", "كل العاملين"),
    "total": ("Total", "Total", "المجموع"),
    "yes": ("Yes", "Oui", "نعم"),
    "none": ("Nothing in this period", "Rien sur cette période", "لا شيء في هذه الفترة"),
    # Tables.
    "table.costs": ("Costs", "Coûts", "التكاليف"),
    "table.irrigation": ("Irrigation", "Irrigation", "الري"),
    "table.pivot_runs": ("Pivot runs", "Passages de pivot", "دورات المحور"),
    "table.fertigation": ("Fertigation", "Fertigation", "التسميد بالري"),
    "table.people": ("Per person", "Par personne", "لكل شخص"),
    "table.days": ("Per day", "Par jour", "لكل يوم"),
    "table.stock_now": ("Stock now", "Stock actuel", "المخزون الحالي"),
    "table.use": ("Use in the period", "Utilisation sur la période", "الاستخدام في الفترة"),
    # Columns.
    "date": ("Date", "Date", "التاريخ"),
    "start": ("Start", "Début", "البداية"),
    "block": ("Block", "Bloc", "القطعة"),
    "pivot": ("Pivot", "Pivot", "المحور"),
    "area": ("Net area (ha)", "Surface nette (ha)", "المساحة الصافية (هكتار)"),
    "hours_run": ("Run hours", "Heures de marche", "ساعات التشغيل"),
    "mm": ("Water applied (mm)", "Eau apportée (mm)", "الماء المضاف (مم)"),
    "m3": ("Volume (m³)", "Volume (m³)", "الحجم (م³)"),
    "diesel_l": ("Diesel (L)", "Gasoil (L)", "المازوت (ل)"),
    "diesel_l_h": ("Diesel (L/h)", "Gasoil (L/h)", "المازوت (ل/سا)"),
    "cost.inputs": ("Inputs (DZD)", "Intrants (DZD)", "المدخلات (دج)"),
    "cost.sprays": ("Sprays (DZD)", "Traitements (DZD)", "الرش (دج)"),
    "cost.diesel": ("Diesel (DZD)", "Gasoil (DZD)", "المازوت (دج)"),
    "cost.genset": ("Genset (DZD)", "Groupe électrogène (DZD)", "المولد (دج)"),
    "cost.labour": ("Labour (DZD)", "Main-d'œuvre (DZD)", "اليد العاملة (دج)"),
    "cost.equipment": ("Equipment (DZD)", "Matériel (DZD)", "المعدات (دج)"),
    "cost.fuel": ("Machine fuel (DZD)", "Carburant machines (DZD)", "وقود الآلات (دج)"),
    "cost.energy": ("Energy (DZD)", "Énergie (DZD)", "الطاقة (دج)"),
    "cost.water": ("Water (DZD)", "Eau (DZD)", "الماء (دج)"),
    "cost.total": ("Total (DZD)", "Total (DZD)", "المجموع (دج)"),
    "cost.per_ha": ("DZD per ha", "DZD par ha", "دج لكل هكتار"),
    "cost.per_mm": ("DZD per mm", "DZD par mm", "دج لكل مم"),
    "unpriced": ("Items without a price", "Éléments sans prix", "عناصر بلا سعر"),
    "duration_min": ("Duration (min)", "Durée (min)", "المدة (د)"),
    "source": ("Source", "Source", "المصدر"),
    "done_by": ("Done by", "Fait par", "أنجزه"),
    "kind": ("Type", "Type", "النوع"),
    "speed": ("Speed (%)", "Vitesse (%)", "السرعة (%)"),
    "hours_source": ("Hours: source", "Heures : source", "الساعات: المصدر"),
    "products": ("Products", "Produits", "المنتجات"),
    "n": ("N (kg/ha)", "N (kg/ha)", "N (كغ/هكتار)"),
    "p2o5": ("P2O5 (kg/ha)", "P2O5 (kg/ha)", "P2O5 (كغ/هكتار)"),
    "k2o": ("K2O (kg/ha)", "K2O (kg/ha)", "K2O (كغ/هكتار)"),
    "person": ("Person", "Personne", "الشخص"),
    "present": ("Present (days)", "Présent (jours)", "حاضر (أيام)"),
    "half_day": ("Half days", "Demi-journées", "أنصاف أيام"),
    "leave": ("Leave (days)", "Congé (jours)", "إجازة (أيام)"),
    "absent": ("Absent (days)", "Absent (jours)", "غائب (أيام)"),
    "late": ("Late (days)", "Retards (jours)", "تأخر (أيام)"),
    "early": ("Left early (days)", "Départs avancés (jours)", "مغادرة مبكرة (أيام)"),
    "hours": ("Hours", "Heures", "الساعات"),
    "no_hours": ("Days without hours", "Jours sans heures", "أيام بلا ساعات"),
    "labour_cost": ("Labour cost (DZD)", "Coût main-d'œuvre (DZD)", "تكلفة اليد العاملة (دج)"),
    "no_wage": ("Days without a wage", "Jours sans salaire", "أيام بلا أجر"),
    "status": ("Status", "Statut", "الحالة"),
    "arrival": ("Arrival", "Arrivée", "الوصول"),
    "departure": ("Departure", "Départ", "المغادرة"),
    "is_late": ("Late", "En retard", "متأخر"),
    "left_early": ("Left early", "Parti en avance", "غادر مبكرًا"),
    "note": ("Note", "Note", "ملاحظة"),
    "product": ("Product", "Produit", "المنتج"),
    "unit": ("Unit", "Unité", "الوحدة"),
    "amount": ("Amount", "Quantité", "الكمية"),
    "unit_price": ("Unit price (DZD)", "Prix unitaire (DZD)", "سعر الوحدة (دج)"),
    "value": ("Value (DZD)", "Valeur (DZD)", "القيمة (دج)"),
    "used": ("Amount used", "Quantité utilisée", "الكمية المستخدمة"),
    "per_week": ("Per week", "Par semaine", "في الأسبوع"),
    "use_cost": ("Cost (DZD)", "Coût (DZD)", "التكلفة (دج)"),
    "uses_unpriced": ("Uses without a price", "Utilisations sans prix", "استخدامات بلا سعر"),
    # Values.
    "status.present": ("Present", "Présent", "حاضر"),
    "status.half_day": ("Half day", "Demi-journée", "نصف يوم"),
    "status.leave": ("Leave", "Congé", "إجازة"),
    "status.absent": ("Absent", "Absent", "غائب"),
    "kind.irrigation": ("Irrigation", "Irrigation", "ري"),
    "kind.fertigation": ("Fertigation", "Fertigation", "تسميد بالري"),
    "kind.pivot_fertigation": (
        "Pivot fertigation",
        "Fertigation au pivot",
        "تسميد بالري المحوري",
    ),
    "label.entered": ("Entered", "Saisi", "مُدخل"),
    "label.measured": ("Measured", "Mesuré", "مقاس"),
    "label.calculated": ("Calculated", "Calculé", "محسوب"),
    "label.calibrated": ("Calibrated", "Calibré", "معاير"),
    "label.estimated": ("Estimated", "Estimé", "تقديري"),
    "label.not_enough_data": ("Not enough data", "Données insuffisantes", "بيانات غير كافية"),
    "unit.kg": ("kg", "kg", "كغ"),
    "unit.g": ("g", "g", "غ"),
    "unit.l": ("L", "L", "ل"),
    "unit.ml": ("ml", "ml", "مل"),
    "unit.unit": ("unit", "unité", "وحدة"),
    # Notes under the tables.
    "note.calculated": (
        "Calculated by AGRECT from the records of the farm. An empty figure means not enough data.",
        "Calculé par AGRECT à partir des saisies de la ferme. Un chiffre vide signifie données "
        "insuffisantes.",
        "محسوب من AGRECT انطلاقًا من سجلات المزرعة. الرقم الفارغ يعني بيانات غير كافية.",
    ),
    "note.partial": (
        "Items without a price are not counted: the costs of those rows are partial.",
        "Les éléments sans prix ne sont pas comptés : les coûts de ces lignes sont partiels.",
        "العناصر بلا سعر غير محسوبة: تكاليف هذه الأسطر جزئية.",
    ),
    "note.genset_estimated": (
        "The genset cost is estimated for: {names}. Some runs on a shared genset have no start "
        "time.",
        "Le coût du groupe électrogène est estimé pour : {names}. Des tours sur un groupe partagé "
        "n'ont pas d'heure de début.",
        "تكلفة المولد مقدّرة بالنسبة إلى: {names}. بعض دورات المولد المشترك بلا وقت بدء.",
    ),
    "note.genset": (
        "The genset cost could not be split for: {names}. It is not in their total.",
        "Le coût du groupe électrogène n'a pas pu être réparti pour : {names}. Il n'est pas dans "
        "leur total.",
        "تعذر تقسيم تكلفة المولد على: {names}. وهي غير مدرجة في مجموعها.",
    ),
    "note.no_labour": (
        "Labour is not counted (cost settings).",
        "La main-d'œuvre n'est pas comptée (réglages des coûts).",
        "اليد العاملة غير محسوبة (إعدادات التكاليف).",
    ),
    "note.no_equipment": (
        "Equipment is not counted (cost settings).",
        "Le matériel n'est pas compté (réglages des coûts).",
        "المعدات غير محسوبة (إعدادات التكاليف).",
    ),
    "note.no_pivots": (
        "Pivot runs are left out: your access does not include pivots.",
        "Les passages de pivot ne sont pas inclus : votre accès ne comprend pas les pivots.",
        "دورات المحور غير مدرجة: صلاحياتك لا تشمل المحاور.",
    ),
    "note.use": (
        "Use is what was logged in operations and pivot fertigation. Stock counts and "
        "adjustments are not use.",
        "L'utilisation est ce qui a été saisi dans les opérations et la fertigation au pivot. "
        "Les comptages et ajustements de stock n'en font pas partie.",
        "الاستخدام هو ما سُجل في العمليات والتسميد بالري المحوري. جرد المخزون وتعديلاته ليسا "
        "استخدامًا.",
    ),
    "note.stock_day": (
        "Stock and prices on {day}.",
        "Stock et prix au {day}.",
        "المخزون والأسعار بتاريخ {day}.",
    ),
    # Email.
    "mail.attached": (
        "{who} sent you this file from {farm}. It is attached to this message.",
        "{who} vous envoie ce fichier de {farm}. Il est joint à ce message.",
        "أرسل إليك {who} هذا الملف من {farm}. وهو مرفق بهذه الرسالة.",
    ),
    "mail.link": (
        "{who} sent you this file from {farm}. Download it here until {day} {time}:",
        "{who} vous envoie ce fichier de {farm}. Téléchargez-le ici jusqu'au {day} à {time} :",
        "أرسل إليك {who} هذا الملف من {farm}. حمّله من هنا حتى {day} الساعة {time}:",
    ),
}


def tx(language: str, key: str, **values: object) -> str:
    """The text in this language, with its values filled in; dates are year first."""
    text = _T[key][_LANGS.index(language)]
    # After Arabic letters a date would be shown reversed (11-02-2026 for 2026-02-11): the
    # left-to-right mark keeps it in order on screen, in Word and in Excel.
    mark = "\u200e" if language == "ar" else ""
    shown = {
        name: f"{mark}{value.isoformat()}" if isinstance(value, date) else value
        for name, value in values.items()
    }
    return text.format(**shown) if shown else text


def label(language: str, group: str, value: str) -> str:
    """The word for a stored value; an unknown one is shown as stored."""
    key = f"{group}.{value}"
    return tx(language, key) if key in _T else value
