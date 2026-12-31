"""End-to-end check of an installed server over HTTPS, as a kiosk and the desk use it. REHEARSAL SERVERS ONLY: it
registers invented visitors and adds a floor and a purpose. Expects the mock building database (deploy/dev/building-db).

    cd backend && VMS_CHECK_PASSWORD=... VMS_CHECK_KIOSK=kiosk_... \
        uv run python ../scripts/check_rehearsal.py https://10.254.10.20 root.crt [--images]

root.crt: the server's CA (https://<server>/vms-root.crt). --images: Kartu Visitor must also deliver both photos.
"""

import base64
import json
import os
import ssl
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path += [str(ROOT / "scripts"), str(ROOT / "agent")]
from fake_agent import LINES, jpeg  # noqa: E402  # the synthetic KTP the smoke test scans

BASE = sys.argv[1].rstrip("/")
TLS = ssl.create_default_context(cafile=sys.argv[2])
IMAGES = "--images" in sys.argv
KIOSK = {"X-Kiosk-Token": os.environ["VMS_CHECK_KIOSK"]}
TODAY = datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat()


def call(method: str, path: str, body=None, headers=None, expect: int | tuple = (200, 201)):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(BASE + path, data, headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60, context=TLS) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    if status not in (expect if isinstance(expect, tuple) else (expect,)):
        raise SystemExit(f"FAIL  {method} {path}: HTTP {status} {raw[:300]!r}")
    return json.loads(raw) if raw[:1] in (b"{", b"[") else raw


def ok(what: str) -> None:
    print(f"OK    {what}", flush=True)


def check(passed, what: str) -> None:
    if not passed:
        raise SystemExit(f"FAIL  {what}")
    ok(what)


version = call("GET", "/api/version")
ok(f"HTTPS with the server's CA; API {version['version']}, schema {version['schema_revision']}")
check(b"<div id=" in call("GET", "/admin"), "web app served")
call("GET", "/api/v1/kiosk/options", headers={"X-Kiosk-Token": "wrong"}, expect=401)
login = call("POST", "/api/v1/auth/login", {"username": os.environ.get("VMS_CHECK_USER", "admin"),
                                            "password": os.environ["VMS_CHECK_PASSWORD"]})  # fmt: skip
STAFF = {"Authorization": f"Bearer {login['access_token']}"}
ok("admin login; a wrong kiosk token is refused")

options = call("GET", "/api/v1/kiosk/options", headers=KIOSK)
for kind, key, name in (("floors", "floors", "Lantai Uji"), ("purposes", "purposes", "Uji Coba"),
                        ("escort-staff", "seksi_pkl", "Petugas Uji")):  # fmt: skip
    if not options[key]:
        call("POST", f"/api/v1/masters/{kind}", {"name": name}, STAFF)
options = call("GET", "/api/v1/kiosk/options", headers=KIOSK)
ktp = next(t["id"] for t in options["id_types"] if t["code"] == "KTP")
check(options["building_badge_prefix"] == "VST-", "kiosk offers Kartu Visitor, prefix VST-")
visit = {"purpose_id": options["purposes"][0]["id"], "floor_id": options["floors"][0]["id"], "start_date": TODAY,
         "end_date": TODAY, "details": "Uji coba instalasi", "email": "uji@example.com"}  # fmt: skip


def desk(ticket: str, what: str) -> None:
    v = call("GET", f"/api/v1/visits/by-ticket/{ticket}", headers=STAFF)
    done = call("POST", f"/api/v1/visits/{v['id']}/approve-checkin",
                {"escort_staff_id": options["seksi_pkl"][0]["id"]}, STAFF)  # fmt: skip
    check(done["status"] == "APPROVED", f"{what}: ticket {ticket} approved and checked in")
    call("POST", f"/api/v1/attendance/{done['open_attendance_id']}/checkout", {}, STAFF)
    ok(f"{what}: checked out")


# 1. A scanned card: OCR on the server
photo = base64.b64encode(jpeg(LINES)).decode()
scan = call("POST", "/api/v1/kiosk/ocr", {"id_type_id": ktp, "source": "SCANNER",
            "images": [base64.b64encode(jpeg([])).decode(), photo]}, KIOSK)  # fmt: skip
check(scan["fields"].get("id_number") == "3175041102870002", "OCR reads the NIK on the card's data side")
t = call("POST", "/api/v1/kiosk/visits", {**visit, "id_type_id": ktp, "id_number": "3175041102870002",
         "name": "BUDI CONTOH", "phone": "081200000099", "company": "PT Uji", "entry_mode": "SCAN",
         "document_token": scan["document_token"], "face_photo": photo}, KIOSK)["ticket_code"]  # fmt: skip
desk(t, "Scanned KTP")

# 2. Kartu Visitor: lookups that must find someone, and those that must not (docs/building-db.md)
for number, name in (("0009", "Joko Susilo"), ("0005", "John Doe")):
    card = call("POST", "/api/v1/kiosk/building-card", {"number": number}, KIOSK)
    check(card["lobby_name"] == name, f"Visitor code {number}: the person holding it now")
for number, why in (("0010", "checked out"), ("0011", "yesterday"), ("0014", "other building")):
    call("POST", "/api/v1/kiosk/building-card", {"number": number}, KIOSK, expect=404)
    ok(f"Visitor code {number}: not found ({why})")
card = call("POST", "/api/v1/kiosk/building-card", {"number": "1"}, KIOSK)
check(card["lobby_name"] == "Budi Santoso", "Visitor code 1: found")
if card["returning"] and card["returning"]["has_id_card"]:
    ok("Visitor code 1: known from an earlier run, our own photos are used")
elif IMAGES:
    check(card["document_token"] and card["face_photo"], "Visitor code 1: ID card and face photo fetched from their server")
if card["document_token"] or card["returning"]:
    t = call("POST", "/api/v1/kiosk/visits", {**visit, "id_type_id": card["id_type_id"], "id_number": card["id_number"],
             "name": card["name"], "phone": "081200000001", "company": card["company"], "entry_mode": "BUILDING",
             "document_token": card["document_token"]}, KIOSK)["ticket_code"]  # fmt: skip
    desk(t, "Kartu Visitor")
    known = call("POST", "/api/v1/kiosk/building-card", {"number": "0001"}, KIOSK)
    check(known["returning"] and not known["document_token"], "Visitor code 0001 again: our data wins, no second download")

# 3. What the desk opens afterwards
xlsx = call("GET", f"/api/v1/reports/visits.xlsx?from={TODAY}&to={TODAY}", headers=STAFF)
check(xlsx[:2] == b"PK", "visit report downloads as Excel")
check(call("GET", "/api/v1/audit", headers=STAFF)["items"], "activity log has the entries")
print("\nAll checks passed.")
