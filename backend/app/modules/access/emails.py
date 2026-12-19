"""Invite and password-reset email text in French, Arabic and English (D-123).

The API answers with codes, but an email is read outside the app, so its text lives here.
Digits stay Western (0-9) in every language.
"""

from __future__ import annotations

from html import escape

PART_LABELS: dict[str, dict[str, str]] = {
    "blocks_maps": {"fr": "Blocs et cartes", "ar": "القطع والخرائط", "en": "Blocks and maps"},
    "irrigation_fertigation": {
        "fr": "Irrigation et fertigation",
        "ar": "الري والتسميد بالري",
        "en": "Irrigation and fertigation",
    },
    "pivots_gensets": {
        "fr": "Pivots et groupes électrogènes",
        "ar": "المحاور والمولدات",
        "en": "Pivots and gensets",
    },
    "pests_spraying": {
        "fr": "Ravageurs et traitements",
        "ar": "الآفات والرش",
        "en": "Pests and spraying",
    },
    "growth_harvest": {
        "fr": "Croissance et récolte",
        "ar": "النمو والحصاد",
        "en": "Growth and harvest",
    },
    "records_compliance": {
        "fr": "Registres et conformité",
        "ar": "السجلات والمطابقة",
        "en": "Records and compliance",
    },
    "team_tasks": {"fr": "Équipe et tâches", "ar": "الفريق والمهام", "en": "Team and tasks"},
    "farm_settings": {
        "fr": "Paramètres de la ferme",
        "ar": "إعدادات المزرعة",
        "en": "Farm settings",
    },
}

JOB_LABELS: dict[str, dict[str, str]] = {
    "farm_manager": {"fr": "Chef d'exploitation", "ar": "مدير المزرعة", "en": "Farm manager"},
    "agronomist": {"fr": "Agronome", "ar": "مهندس زراعي", "en": "Agronomist"},
    "irrigation_technician": {
        "fr": "Technicien irrigation",
        "ar": "تقني الري",
        "en": "Irrigation technician",
    },
    "irrigation_lead": {
        "fr": "Responsable irrigation",
        "ar": "مسؤول الري",
        "en": "Irrigation lead",
    },
    "pivot_operator": {"fr": "Opérateur pivot", "ar": "مشغل المحور", "en": "Pivot operator"},
    "electrical_technician": {
        "fr": "Électrotechnicien",
        "ar": "تقني كهرباء",
        "en": "Electrical technician",
    },
    "mechanic": {"fr": "Mécanicien", "ar": "ميكانيكي", "en": "Mechanic"},
    "scout": {"fr": "Observateur", "ar": "مراقب", "en": "Scout"},
    "worker": {"fr": "Ouvrier", "ar": "عامل", "en": "Worker"},
    "operator": {"fr": "Opérateur", "ar": "مشغل", "en": "Operator"},
    "owner": {"fr": "Propriétaire", "ar": "المالك", "en": "Owner"},
    "other": {"fr": "Autre", "ar": "آخر", "en": "Other"},
}

_INVITE = {
    "fr": {
        "subject": "{farm} vous invite sur Agrect",
        "hi": "Bonjour {first},",
        "body": "{farm} vous invite à rejoindre son espace sur Agrect comme {job}.",
        "see": "Vous verrez :",
        "mode_view": "Vous pourrez consulter ces parties.",
        "mode_add": "Vous pourrez consulter ces parties et y ajouter des enregistrements.",
        "button": "Accepter l'invitation",
        "expires": "Ce lien est valable 7 jours.",
    },
    "ar": {
        "subject": "{farm} تدعوك إلى Agrect",
        "hi": "مرحبا {first}،",
        "body": "تدعوك {farm} للانضمام إلى مساحتها على Agrect بصفة {job}.",
        "see": "سترى:",
        "mode_view": "يمكنك الاطلاع على هذه الأقسام.",
        "mode_add": "يمكنك الاطلاع على هذه الأقسام وإضافة سجلات فيها.",
        "button": "قبول الدعوة",
        "expires": "هذا الرابط صالح لمدة 7 أيام.",
    },
    "en": {
        "subject": "{farm} invited you to Agrect",
        "hi": "Hi {first},",
        "body": "{farm} invited you to join their farm on Agrect as {job}.",
        "see": "You will see:",
        "mode_view": "You can view these parts.",
        "mode_add": "You can view these parts and add records.",
        "button": "Accept the invite",
        "expires": "This link works for 7 days.",
    },
}

_RESET = {
    "fr": {
        "subject": "Réinitialiser votre mot de passe Agrect",
        "body": "Un nouveau mot de passe a été demandé pour votre compte Agrect.",
        "button": "Choisir un nouveau mot de passe",
        "expires": "Ce lien est valable 24 heures. Ignorez ce message si vous n'êtes pas concerné.",
    },
    "ar": {
        "subject": "إعادة تعيين كلمة مرور Agrect",
        "body": "طُلبت كلمة مرور جديدة لحسابك على Agrect.",
        "button": "اختيار كلمة مرور جديدة",
        "expires": "هذا الرابط صالح لمدة 24 ساعة. تجاهل هذه الرسالة إن لم تكن معنيا.",
    },
    "en": {
        "subject": "Reset your Agrect password",
        "body": "A new password was requested for your Agrect account.",
        "button": "Choose a new password",
        "expires": "This link works for 24 hours. Ignore this email if it was not you.",
    },
}


def _lang(language: str) -> str:
    return language if language in ("fr", "ar", "en") else "fr"


def _wrap(lang: str, inner: str) -> str:
    direction = "rtl" if lang == "ar" else "ltr"
    return (
        f'<div dir="{direction}" style="font-family:Arial,sans-serif;font-size:15px;'
        f'color:#1F2937;max-width:520px">{inner}</div>'
    )


def _button(url: str, label: str) -> str:
    return (
        f'<p><a href="{escape(url)}" style="display:inline-block;background:#1B4332;color:#fff;'
        f'padding:12px 20px;border-radius:8px;text-decoration:none">{escape(label)}</a></p>'
    )


def invite_email(
    *,
    language: str,
    farm: str,
    first_name: str,
    job: str,
    parts: list[str],
    can_add: bool,
    url: str,
) -> tuple[str, str, str]:
    """(subject, text, html)."""
    lang = _lang(language)
    t = _INVITE[lang]
    job_label = JOB_LABELS.get(job, JOB_LABELS["other"])[lang]
    labels = [PART_LABELS[p][lang] for p in parts if p in PART_LABELS]
    subject = t["subject"].format(farm=farm)
    mode = t["mode_add"] if can_add else t["mode_view"]
    lines = [
        t["hi"].format(first=first_name),
        "",
        t["body"].format(farm=farm, job=job_label),
        "",
        t["see"],
        *[f"- {label}" for label in labels],
        "",
        mode,
        "",
        f"{t['button']}: {url}",
        t["expires"],
    ]
    html = _wrap(
        lang,
        f"<p>{escape(t['hi'].format(first=first_name))}</p>"
        f"<p>{escape(t['body'].format(farm=farm, job=job_label))}</p>"
        f"<p>{escape(t['see'])}</p><ul>"
        + "".join(f"<li>{escape(label)}</li>" for label in labels)
        + f"</ul><p>{escape(mode)}</p>"
        + _button(url, t["button"])
        + f'<p style="color:#6B7280">{escape(t["expires"])}</p>',
    )
    return subject, "\n".join(lines), html


def reset_email(*, language: str, url: str) -> tuple[str, str, str]:
    lang = _lang(language)
    t = _RESET[lang]
    text = f"{t['body']}\n\n{t['button']}: {url}\n{t['expires']}"
    html = _wrap(
        lang,
        f"<p>{escape(t['body'])}</p>"
        + _button(url, t["button"])
        + f'<p style="color:#6B7280">{escape(t["expires"])}</p>',
    )
    return t["subject"], text, html


_WELCOME = {
    "fr": {
        "subject": "Votre ferme {farm} est prête sur Agrect",
        "hi": "Bonjour {name},",
        "body": (
            "Votre espace Agrect pour {farm} est prêt. Choisissez votre mot de passe pour entrer."
        ),
        "button": "Choisir mon mot de passe",
        "expires": "Ce lien est valable 7 jours.",
    },
    "ar": {
        "subject": "مزرعتك {farm} جاهزة على Agrect",
        "hi": "مرحبا {name}،",
        "body": "مساحتك على Agrect لمزرعة {farm} جاهزة. اختر كلمة مرورك للدخول.",
        "button": "اختيار كلمة المرور",
        "expires": "هذا الرابط صالح لمدة 7 أيام.",
    },
    "en": {
        "subject": "Your farm {farm} is ready on Agrect",
        "hi": "Hi {name},",
        "body": "Your Agrect space for {farm} is ready. Choose your password to sign in.",
        "button": "Choose my password",
        "expires": "This link works for 7 days.",
    },
}


def welcome_email(*, language: str, farm: str, name: str, url: str) -> tuple[str, str, str]:
    lang = _lang(language)
    t = _WELCOME[lang]
    hi = t["hi"].format(name=name)
    body = t["body"].format(farm=farm)
    text = f"{hi}\n\n{body}\n\n{t['button']}: {url}\n{t['expires']}"
    html = _wrap(
        lang,
        f"<p>{escape(hi)}</p><p>{escape(body)}</p>"
        + _button(url, t["button"])
        + f'<p style="color:#6B7280">{escape(t["expires"])}</p>',
    )
    return t["subject"].format(farm=farm), text, html
