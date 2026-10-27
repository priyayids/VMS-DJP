"""Pure mappings from legacy values to the new model. No database access here."""

import json
import re
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

WIB = ZoneInfo("Asia/Jakarta")  # legacy datetimes were stored naive, in server-local WIB

_ID_TYPES = {"KTP": "KTP", "SIM": "SIM", "NIP": "NIP", "PASSPORT": "PASPOR", "PASPOR": "PASPOR"}
_STATUSES = {"Approved": "APPROVED", "Rejected": "REJECTED", "New": "PENDING"}
_IMAGE = re.compile(r"^(?:/api)?/images/visitor/([\w.-]+)/(picture|ktp)/([\w.-]+\.\w+)$")


def id_type(raw: str | None) -> str:
    return _ID_TYPES.get((raw or "").strip().upper(), "LAINNYA")


def wib(naive: datetime | None) -> datetime | None:
    return naive.replace(tzinfo=WIB) if naive else None


def wib_date(naive: datetime | None) -> date | None:
    return naive.date() if naive else None


def person_key(name: str) -> str:
    return " ".join(re.sub(r"[`'’.]", "", name).lower().split())


def match_person(name: str | None, candidates: dict[str, int]) -> int | None:
    """Exact normalized name, else a unique match where single letters stand for initials (M = Mohammad)."""
    if not name:
        return None
    key = person_key(name)
    if key in candidates:
        return candidates[key]
    words = key.split()
    hits = [
        pid
        for cand, pid in candidates.items()
        if len(cw := cand.split()) == len(words)
        and all(w == c or (len(w) == 1 and c.startswith(w)) for w, c in zip(words, cw, strict=True))
    ]
    return hits[0] if len(hits) == 1 else None


def image_ref(path: str | None) -> tuple[str, str, str] | str | None:
    """(folder, picture|ktp, file) for images present in the legacy backup; a reason code otherwise."""
    if not path:
        return None
    m = _IMAGE.match(path.strip())
    if m and ".." not in path:
        return m.group(1), m.group(2), m.group(3)
    return "unavailable_legacy_path"


def status(raw: str | None) -> str:
    return _STATUSES.get((raw or "").strip(), "PENDING")


def devices(value: Any) -> list[dict[str, str]]:
    rows = json.loads(value) if isinstance(value, str) else value or []
    out = []
    for r in rows:
        fields = [str(r.get(k) or "").strip() for k in ("deviceType", "deviceBrand", "devicePurpose")]
        if any(fields):
            out.append(dict(zip(("type", "brand", "purpose"), (f or "-" for f in fields), strict=True)))
    return out


def master_ref(raw: str | None, by_uuid: dict[str, int], by_id: dict[int, int]) -> int | None:
    if not raw:
        return None
    raw = raw.strip()
    if raw.lower() in by_uuid:  # keys are lowercased (importer.ref_key), as MySQL compared them
        return by_uuid[raw.lower()]
    return by_id.get(int(raw)) if raw.isdigit() else None
