"""Canonical forms for values typed by people, so the same thing is stored and found one way."""

import re

_LEGAL_FORMS = {"PT", "CV", "UD", "PD"}


def normalize_company(name: str) -> str:
    """'PT.PNI', 'PT PNI', 'pt. pni ' -> 'PNI'. Used as the dedup key; the display name is kept as typed."""
    words = re.sub(r"[^\w\s]", " ", name.upper()).split()
    while len(words) > 1 and words[0] in _LEGAL_FORMS:
        words = words[1:]
    return " ".join(words)


_DIGIT_IDS = {"KTP", "SIM", "NIP"}


def normalize_id_number(id_type: str, raw: str) -> str:
    """Digits only for numeric IDs; uppercase without spaces for passports and others."""
    if id_type in _DIGIT_IDS:
        return re.sub(r"\D", "", raw)
    return re.sub(r"\s", "", raw).upper()


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    return "0" + digits[2:] if digits.startswith("62") else digits


def mask_id(value: str | None) -> str:
    if not value:
        return "–"
    if len(value) <= 4:
        return "••••"
    keep = 4 if len(value) > 8 else 2  # short IDs (passports) would be fully visible with 4+4
    return f"{value[:keep]} •••• {value[-keep:]}"


def normalize_ticket(raw: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", raw.upper())
