"""Field rules shared by kiosk registration and visitor edits. Mirrors frontend/src/validation.ts."""

import re

from app.core.normalize import normalize_id_number, normalize_phone

_ID_RULES = {
    "KTP": r"\d{16}",
    "SIM": r"\d{14,16}",
    "NIP": r"\d{18}",
    "PASPOR": r"[A-Z0-9]{6,9}",
    "LAINNYA": r"[A-Z0-9-]{3,30}",
}
# What each rule above means, in words an officer can act on (shown when a stored number fails its rule).
ID_FORMAT = {
    "KTP": "NIK 16 digit angka",
    "SIM": "14–16 digit angka",
    "NIP": "18 digit angka",
    "PASPOR": "6–9 huruf atau angka",
    "LAINNYA": "3–30 huruf, angka, atau tanda hubung",
}
_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]{2,}")


def clean_id_number(id_type: str, raw: str) -> str:
    value = normalize_id_number(id_type, raw)
    if not re.fullmatch(_ID_RULES[id_type], value):
        raise ValueError(f"invalid {id_type} number")
    return value


def clean_phone(raw: str) -> str:
    value = normalize_phone(raw)
    if not re.fullmatch(r"08\d{7,12}", value):
        raise ValueError("invalid phone number")
    return value


def clean_email(raw: str) -> str:
    value = raw.strip()
    if not _EMAIL.fullmatch(value):
        raise ValueError("invalid email")
    return value


def clean_name(raw: str) -> str:
    value = " ".join(raw.split())
    if len(value) < 3:
        raise ValueError("name too short")
    return value
