"""Field rules shared by kiosk registration and visitor edits. Mirrors frontend/src/validation.ts."""

import re

from app.core.normalize import normalize_id_number, normalize_phone

_ID_RULES = {
    "KTP": r"\d{16}",
    "SIM": r"\d{14,16}",
    "NIP": r"\d{5,18}",
    "PASPOR": r"[A-Z0-9]{5,9}",
    "LAINNYA": r"[A-Z0-9-]{5,30}",
}
# What each rule above means, in words an officer can act on (shown when a stored number fails its rule).
ID_FORMAT = {
    "KTP": "NIK 16 digit angka",
    "SIM": "14–16 digit angka",
    "NIP": "5–18 digit angka",
    "PASPOR": "5–9 huruf atau angka",
    "LAINNYA": "5–30 huruf, angka, atau tanda hubung",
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


# What a client needs to build an ID number field for each type without knowing the code: allowed characters
# (as normalize_id_number cleans them) and the longest number the rule above accepts.
ID_CHARSET = {"KTP": "digits", "SIM": "digits", "NIP": "digits", "PASPOR": "alnum", "LAINNYA": "alnum_dash"}
ID_MIN_LENGTH = {"KTP": 16, "SIM": 14, "NIP": 5, "PASPOR": 5, "LAINNYA": 5}
ID_MAX_LENGTH = {"KTP": 16, "SIM": 16, "NIP": 18, "PASPOR": 9, "LAINNYA": 30}
