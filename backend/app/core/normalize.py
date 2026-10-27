"""Canonical forms for values typed by people, so the same thing is stored and found one way."""

import re

_LEGAL_FORMS = {"PT", "CV", "UD", "PD"}


def normalize_company(name: str) -> str:
    """'PT.PNI', 'PT PNI', 'pt. pni ' -> 'PNI'. Used as the dedup key; the display name is kept as typed."""
    words = re.sub(r"[^\w\s]", " ", name.upper()).split()
    while len(words) > 1 and words[0] in _LEGAL_FORMS:
        words = words[1:]
    return " ".join(words)
