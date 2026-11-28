"""Reads the building-floor VMS database (MariaDB, `vms_kpdjpnew`). Read only, on three levels: the account must be
SELECT-only (the real guarantee), every session is set READ ONLY, and this module holds the only query.
Their schema and our mock: deploy/dev/building-db/."""

import re
import urllib.request
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text

from app.core.config import get_settings

# Badges are handed back and reused: only today's visit that has not checked out belongs to the visitor at the kiosk.
# shortcut: "not checked out" = the zero date (their column is NOT NULL); check against one real active row.
_ACTIVE_VISIT = """
SELECT visitor_identitynumber, visitor_fullname, visitor_phone, visitor_company, visitor_imgktp, visitor_imgreal
FROM sets_transvisitor
WHERE visitor_numbadge = :badge AND visitor_date = :today AND visitor_checkOut = '0000-00-00 00:00:00'
{filters}
ORDER BY visitorID DESC LIMIT 1
"""
_MEDIA_PATH = re.compile(r"^/?[A-Za-z0-9_/.-]{1,250}$")  # their stored paths, e.g. /media/webcam/<uuid>.jpeg
MAX_IMAGE_BYTES = 3 * 1024 * 1024


@dataclass
class BuildingVisit:
    id_number: str
    name: str
    phone: str
    company: str
    id_card_path: str
    face_path: str


def enabled() -> bool:
    return bool(get_settings().building_db_url)


@lru_cache
def _engine() -> Engine:
    return create_engine(
        get_settings().building_db_url or "",
        pool_pre_ping=True,
        pool_recycle=600,
        hide_parameters=True,  # their visitors' data stays out of our logs too
        connect_args={"init_command": "SET SESSION TRANSACTION READ ONLY", "connect_timeout": 3, "read_timeout": 5},
    )


def active_visit(number: str, today: date) -> BuildingVisit | None:
    """Today's open visit on badge <prefix><number> in the DJP section; None when there is none."""
    s = get_settings()
    params: dict[str, str | date] = {"badge": f"{s.building_badge_prefix}{number}", "today": today}
    filters = ""
    if s.building_area_id:
        filters += " AND visitor_areaID = :area"
        params["area"] = s.building_area_id
    if s.building_instansi_id:
        filters += " AND visitor_instancID = :instansi"
        params["instansi"] = s.building_instansi_id
    with _engine().connect() as c:
        row = c.execute(text(_ACTIVE_VISIT.format(filters=filters)), params).first()
    if row is None:
        return None
    return BuildingVisit(*(str(v or "").strip() for v in row))


def fetch_image(path: str) -> bytes | None:
    """The file behind one of their stored image paths, from VMS_BUILDING_MEDIA_URL; None when it cannot be had.
    Only a plain path is accepted, so a value in their database cannot point us at another host."""
    base = get_settings().building_media_url
    if not base or not _MEDIA_PATH.fullmatch(path) or ".." in path:
        return None
    try:
        with urllib.request.urlopen(f"{base.rstrip('/')}/{path.lstrip('/')}", timeout=5) as r:
            data = r.read(MAX_IMAGE_BYTES + 1)
    except (OSError, ValueError):  # URLError, HTTPError, timeouts; ValueError: a URL http.client cannot encode
        return None
    return data if len(data) <= MAX_IMAGE_BYTES else None


# Connection test for setup (`vms-admin check-building`): read only like the rest, and it shows only codes, counts and
# badge numbers, never a visitor's name or ID number. The values it lists are what the VMS_BUILDING_* settings need.
_DIAGNOSTICS = {
    "grants": "SHOW GRANTS FOR CURRENT_USER()",
    "today": "SELECT visitor_areaID, visitor_instancID, COUNT(*) FROM sets_transvisitor WHERE visitor_date = :today "
    "GROUP BY visitor_areaID, visitor_instancID ORDER BY COUNT(*) DESC LIMIT 10",
    "badges": "SELECT DISTINCT visitor_numbadge FROM sets_transvisitor WHERE visitor_date = :today "
    "ORDER BY visitor_numbadge LIMIT 8",
    "checkout": "SELECT CAST(visitor_checkOut AS CHAR), COUNT(*) FROM sets_transvisitor WHERE visitor_date = :today "
    "GROUP BY visitor_checkOut ORDER BY COUNT(*) DESC LIMIT 3",
    "image": "SELECT visitor_imgreal FROM sets_transvisitor WHERE visitor_date = :today AND visitor_imgreal <> '' "
    "ORDER BY visitorID DESC LIMIT 1",
}
_WRITE = re.compile(r"\b(INSERT|UPDATE|DELETE|ALTER|DROP|CREATE|ALL PRIVILEGES)\b", re.I)


def diagnose(today: date) -> list[tuple[bool | None, str, str]]:
    """Steps as (passed, what, detail); None = information only. Stops at the first failed connection step."""
    import socket

    from sqlalchemy.engine import make_url

    s = get_settings()
    if not s.building_db_url:
        return [(False, "VMS_BUILDING_DB_URL", "not set: Kartu Visitor is off")]
    url = make_url(s.building_db_url)
    steps: list[tuple[bool | None, str, str]] = [
        (None, "Database", f"{url.drivername}://{url.username}@{url.host}:{url.port or 3306}/{url.database}"),
        (None, "Filters", f"area={s.building_area_id or '(none)'} instansi={s.building_instansi_id or '(none)'} "
         f"badge prefix={s.building_badge_prefix!r}"),
    ]  # fmt: skip
    try:
        socket.create_connection((url.host or "", url.port or 3306), timeout=3).close()
        steps.append((True, "Network", "port reachable"))
    except OSError as e:
        return [*steps, (False, "Network", f"cannot reach {url.host}:{url.port or 3306} ({e})")]
    try:
        with _engine().connect() as c:
            c.execute(text("SELECT 1"))
            steps.append((True, "Login", "connected, session is READ ONLY"))
            grants = [str(r[0]).split(" TO ")[0] for r in c.execute(text(_DIAGNOSTICS["grants"]))]
            writes = sorted({w.upper() for g in grants for w in _WRITE.findall(g)})
            rights = "SELECT only"
            if writes:
                rights = f"can also {', '.join(writes)}: ask the vendor for a SELECT-only account"
            steps.append((not writes, "Account rights", rights))
            rows = c.execute(text(_DIAGNOSTICS["today"]), {"today": today}).all()
            steps.append((bool(rows), "Visits today", ", ".join(f"area {a} / instansi {i}: {n}" for a, i, n in rows)
                          or "none yet today (check again during office hours)"))  # fmt: skip
            badges = [str(r[0]) for r in c.execute(text(_DIAGNOSTICS["badges"]), {"today": today})]
            steps.append((None, "Badge numbers today", ", ".join(badges) or "-"))
            marks = c.execute(text(_DIAGNOSTICS["checkout"]), {"today": today}).all()
            steps.append((None, "visitor_checkOut values", ", ".join(f"{v} ({n})" for v, n in marks) or "-"))
            image = c.execute(text(_DIAGNOSTICS["image"]), {"today": today}).scalar()
    except Exception as e:  # driver errors carry the server's message (wrong password, unknown database, ...)
        return [*steps, (False, "Database", str(e).splitlines()[0][:200])]
    if not s.building_media_url:
        steps.append((None, "Images", "VMS_BUILDING_MEDIA_URL not set: the kiosk photographs the card instead"))
    elif not image:
        steps.append((None, "Images", "no image path today to test with"))
    else:
        ok = fetch_image(str(image)) is not None
        detail = f"{s.building_media_url} serves their paths"
        if not ok:
            detail = f"could not fetch {image} from {s.building_media_url}: ask about a file share or SFTP"
        steps.append((ok, "Images", detail))
    return steps
