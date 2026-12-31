"""Kartu Visitor: runs the kiosk's lookup step by step for one building visit (visitorID N, read only on their
database) and says which condition fails. With --apply it also sets VMS_BUILDING_AREA_ID in .env to that visit's
area when they differ (backup .env.before-building-<stamp>). Appends to the report file given with --report.
Run by check-visit.cmd on the VMS server, in the program folder (its .env)."""
import argparse
import datetime as dt
import shutil
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.building import source as building
from app.core import clock
from app.core.config import get_settings
from app.core.db import get_engine
from app.ocr.router import _guess_id_type

ap = argparse.ArgumentParser()
ap.add_argument("visitor_id", type=int, nargs="?", default=1606)
ap.add_argument("--apply", action="store_true")
ap.add_argument("--report", type=Path)
ap.add_argument("--title", default="Check")
a = ap.parse_args()
out: list[str] = []


def say(line: str = "") -> None:
    print(line)
    out.append(line)


def finish(code: int) -> None:
    if a.report:
        with a.report.open("a", encoding="utf-8") as f:
            f.write("\n".join(out) + "\n\n")
    raise SystemExit(code)


s = get_settings()
today = clock.today()
say(f"## {a.title} ({dt.datetime.now():%Y-%m-%d %H:%M:%S})")
say(f"Settings (.env): area={s.building_area_id or '(none)'} instansi={s.building_instansi_id or '(none)'} "
    f"prefix={s.building_badge_prefix!r} database set={bool(s.building_db_url)}")
say(f"Today on this server: {today}")
if not s.building_db_url:
    say("FAIL: VMS_BUILDING_DB_URL is not in .env: the kiosk answers 404 building_disabled. Set it with menu 12.")
    finish(1)

with building._engine().connect() as c:
    r = c.execute(text(
        "SELECT visitorID, visitor_code, visitor_date, CAST(visitor_checkOut AS CHAR), visitor_areaID, "
        "visitor_instancID, visitor_fullname, visitor_identitynumber FROM sets_transvisitor WHERE visitorID = :v"),
        {"v": a.visitor_id}).first()
if r is None:
    say(f"FAIL: no row with visitorID {a.visitor_id} in sets_transvisitor")
    finish(1)
_, code, vdate, checkout, area, instansi, name, idnum = r
code, area, instansi, name = (str(x or "").strip() for x in (code, area, instansi, name))
masked = (name[:1] + "*" * (len(name) - 1)) if name else "(empty)"  # the report leaves the site: no names
say(f"visitorID {a.visitor_id}: name={masked} visitor_code={code!r} date={vdate} checkout={checkout!r} "
    f"area={area!r} instansi={instansi!r} id number length={len(str(idnum or '').strip())}")

if a.apply and area and area != (s.building_area_id or ""):
    env = Path(".env")
    stamp = f"{dt.datetime.now():%Y%m%d-%H%M%S}"
    shutil.copy2(env, f".env.before-building-{stamp}")
    raw = env.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    lines = [ln for ln in raw.splitlines() if not ln.strip().startswith("VMS_BUILDING_AREA_ID=")]
    lines.append(f"VMS_BUILDING_AREA_ID={area}")
    env.write_bytes((nl.join(lines) + nl).encode("utf-8"))
    say(f"APPLIED: VMS_BUILDING_AREA_ID {s.building_area_id or '(none)'} -> {area} "
        f"(backup .env.before-building-{stamp}); the API is restarted next")
    get_settings.cache_clear()
    s = get_settings()
elif a.apply:
    say(f"Area setting already matches this visit ({area or 'visit has no area'}): .env unchanged")

checks = [
    ("visitor_code is 4 digits (the kiosk pads the typed digits to 4)", code.isdigit() and len(code) == 4),
    (f"visit date is today ({today})", str(vdate) == str(today)),
    ("not checked out (0000-00-00 00:00:00)", checkout == "0000-00-00 00:00:00"),
    (f"area matches .env ({s.building_area_id or 'no filter'})", not s.building_area_id or area == s.building_area_id),
    (f"instansi matches .env ({s.building_instansi_id or 'no filter'})",
     not s.building_instansi_id or instansi == s.building_instansi_id),
]
for label, ok in checks:
    say(f"  {'OK  ' if ok else 'FAIL'} {label}")

typed = code.lstrip("0") or "0"
found = building.active_visit(typed, today)
if not found:
    say(f"Kiosk lookup for typed '{typed}': NOT FOUND (kiosk answers 404 badge_not_found)")
    finish(1)
number = "".join(ch for ch in found.id_number.upper() if ch.isalnum() or ch == "-")
with Session(get_engine()) as db:
    kind = _guess_id_type(db, number) if number else None
say(f"Kiosk lookup for typed '{typed}': found; ID number {len(number)} chars -> type {kind or 'NONE'}")
if not kind:
    say("FAIL: the building's ID number has no shape we can store (KTP 16, NIP 18, SIM 14-15 digits, passport...):"
        " the kiosk answers 404 badge_not_found")
    finish(1)
say(f"OK: typing {typed} on the kiosk (Kartu Visitor) finds this visit")
finish(0)
