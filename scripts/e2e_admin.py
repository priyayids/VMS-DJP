"""End-to-end test of every admin flow, in a real browser against the real API. Synthetic data only, in its own
database (vms_e2e_admin). Covers: login, dashboard, approvals (approve, reject, approve & check-in, NIK reveal, device
form PDF, live list), today's visits (lookup, check-in, check-out, blocked states), visitors (edit, review fix),
report + Excel export, activity log, users & roles (create, custom role, reset, delete, reuse username), master data,
own account (password, photo) and per-role menus.

    cd frontend && npm run build
    cd backend && uv run --with playwright python ../scripts/e2e_admin.py
"""

import io
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
MEDIA = tempfile.mkdtemp(prefix="vms-e2e-admin-media-")
SHOTS = os.environ.get("E2E_SHOTS", tempfile.gettempdir())
os.environ.setdefault("VMS_JWT_SECRET", secrets.token_hex(32))
os.environ["VMS_MEDIA_DIR"] = MEDIA  # pending ID images written here must be the ones the API reads

from e2e_smoke import step, wait_http  # noqa: E402
from openpyxl import load_workbook  # noqa: E402
from playwright.sync_api import Page, expect, sync_playwright  # noqa: E402
from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.cli import create_kiosk, create_user, seed_defaults  # noqa: E402
from app.kiosk.models import KioskDevice  # noqa: E402
from app.masters.models import EscortStaff, Floor, VisitPurpose  # noqa: E402
from app.visitors.models import Visitor, id_type_id  # noqa: E402
from tests.conftest import make_pending, migrate, recreate_database  # noqa: E402

DB = "vms_e2e_admin"
UI = "http://127.0.0.1:4173"
API = "http://127.0.0.1:8000/api/v1"
PW = "e2e-password-123"
TODAY = datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat()  # the server's business day
NIK = {
    "budi": "3175041102870002",
    "sari": "3175045503900003",
    "rudi": "3175041201850004",
    "tono": "3175040707920005",
    "eko": "3175042808880006",
}


class Ctx:
    owner = ""
    kiosk = ""
    ids: dict[str, int] = {}
    tickets: dict[str, str] = {}


def setup_db() -> None:
    Ctx.owner = recreate_database(DB)
    migrate(Ctx.owner)
    with Session(create_engine(Ctx.owner)) as db:
        seed_defaults(db)
        create_user(db, "admin", "Admin E2E", "SUPER_ADMIN", PW)
        pkl = create_user(db, "pkl", "Dewi Contoh", "SEKSI_PKL", PW)
        create_user(db, "satpam", "Joko Contoh", "SECURITY", PW)
        p, f, e = VisitPurpose(name="Monitoring"), Floor(name="Lantai 2 - DC DJP"), EscortStaff(name="Andika Contoh")
        db.add_all([p, f, e])
        # Imported from the old system with an 18-digit "KTP" number: the review case.
        ktp = id_type_id(db, "KTP")
        db.add(Visitor(id_type_id=ktp, id_number="198507122010011003", name="WATI CONTOH", needs_review=True))
        person = Visitor(id_type_id=ktp, id_number="3175012001900003", name="ANDIKA PRAYOGA")  # a kiosk pendamping
        db.add(person)
        Ctx.kiosk = create_kiosk(db, "Kiosk E2E")
        db.commit()
        Ctx.ids = {"purpose": p.id, "floor": f.id, "escort": e.id, "pkl": pkl.id, "person": person.id}


def http(method: str, path: str, body=None, headers=None):
    req = urllib.request.Request(
        API + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"content-type": "application/json", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path} → {e.code}: {e.read().decode()[:500]}") from None


def register(who: str, name: str, devices: bool = False) -> str:
    """A kiosk registration through the real API (the kiosk UI path is covered by e2e_smoke)."""
    with Session(create_engine(Ctx.owner)) as db:
        kiosk_id = db.scalars(select(KioskDevice.id)).first()
        token = make_pending(db, kiosk_id)
        ktp = id_type_id(db, "KTP")
        db.commit()
    body = {
        "id_type_id": ktp,
        "id_number": NIK[who],
        "name": name,
        "phone": "0812 3456 7890",
        "email": f"{who}@contoh.test",
        "company": "PT Contoh Sejahtera",
        "purpose_id": Ctx.ids["purpose"],
        "floor_id": Ctx.ids["floor"],
        "start_date": TODAY,
        "end_date": TODAY,
        "details": "Pemeliharaan UPS",
        "entry_mode": "SCAN",
        "document_token": token,
    }
    if devices:
        body |= {
            "devices": [{"type": "Laptop", "brand": "Dell", "purpose": "Konfigurasi"}],
            "escort_visitor_id": Ctx.ids["person"],  # pendamping: from visitor data
            "seksi_staff_id": Ctx.ids["escort"],  # Seksi PERKASA: Master Data
        }
    ticket = http("POST", "/kiosk/visits", body, {"X-Kiosk-Token": Ctx.kiosk})["ticket_code"]
    Ctx.tickets[who] = ticket
    return ticket


# --- helpers ------------------------------------------------------------------------------------------------------


def login(page: Page, user: str, password: str = PW) -> None:
    page.goto(f"{UI}/admin")
    page.locator("input[name=username]").fill(user)
    page.locator("input[name=password]").fill(password)
    page.get_by_role("button", name="Masuk").click()
    expect(page.locator(".a-account-row")).to_be_visible()


def logout(page: Page) -> None:
    page.locator(".a-account-row").click()
    page.get_by_role("menuitem", name="Keluar").click()
    expect(page.get_by_role("heading", name="Masuk")).to_be_visible()


def nav(page: Page, label: str) -> None:
    page.locator("nav").get_by_role("link", name=label).click()


def toast(page: Page, text: str) -> None:
    # The newest toast only: an older one can still be on screen and must not pass for this action's result.
    expect(page.locator(".a-toasts > *").last).to_contain_text(re.compile(text, re.I))


def menu(page: Page) -> list[str]:
    return [t.strip() for t in page.locator("nav a").all_inner_texts()]


def dialog(page: Page):
    return page.get_by_role("dialog").last


def show_ticket_column(page: Page) -> None:
    """Persetujuan hides Tiket by default; the flows find rows by ticket, so turn it on (kept in localStorage)."""
    page.get_by_text("Kolom").click()
    page.get_by_role("checkbox", name="Tiket").check()
    page.get_by_text("Kolom").click()  # close the menu


# --- flows --------------------------------------------------------------------------------------------------------


def login_flow(page: Page) -> None:
    print("login:")
    page.goto(f"{UI}/admin")
    page.locator("input[name=username]").fill("admin")
    page.locator("input[name=password]").fill("wrong-password")
    page.get_by_role("button", name="Masuk").click()
    expect(page.get_by_role("alert")).to_be_visible()
    step("wrong password → error, no session")
    login(page, "admin")
    expect(page).to_have_url(re.compile(r"/admin/dashboard$"))
    step("admin → dashboard")


def dashboard_flow(page: Page) -> None:
    print("dashboard:")
    stat = page.locator(".a-stat", has_text="Menunggu persetujuan")
    expect(stat.locator("b")).to_have_text("4")
    page.locator(".a-list li", has_text="Budi Contoh").click()
    expect(page).to_have_url(re.compile(r"/admin/requests\?id=\d+"))
    expect(dialog(page)).to_contain_text(Ctx.tickets["budi"])
    step("4 pending; a pending item opens its request")


def approvals_flow(page: Page, context) -> None:
    print("approvals (super admin):")
    d = dialog(page)
    d.get_by_role("button", name="Tampilkan").click()
    expect(d).to_contain_text(NIK["budi"])
    step("NIK revealed (audited)")
    # Headless Chromium has no PDF viewer (the tab downloads instead), so check what the button fetched.
    with page.expect_response(lambda r: "device-form.pdf" in r.url) as res, context.expect_page() as tab:
        d.get_by_role("button", name="Formulir PDF").click()
    h = res.value.headers  # the page consumes the body as a blob, so Playwright cannot read it back
    assert res.value.status == 200 and h["content-type"] == "application/pdf" and int(h["content-length"]) > 1000, h
    tab.value.close()
    step("device form PDF: real PDF fetched and opened in a new tab")
    d.get_by_role("button", name="Setujui", exact=True).click()
    toast(page, f"Kunjungan {Ctx.tickets['budi']} disetujui")
    expect(page.get_by_role("tab", name=re.compile(r"^Disetujui"))).to_contain_text("1")
    step("approve only → Disetujui (1)")

    expect(page.get_by_role("columnheader", name="Tiket")).to_have_count(0)
    show_ticket_column(page)
    expect(page.get_by_role("columnheader", name="Tiket")).to_have_count(1)
    step("Tiket column hidden by default, shown via Kolom (remembered)")
    page.locator("tr", has_text=Ctx.tickets["sari"]).click()
    dialog(page).get_by_role("button", name="Tolak").click()
    modal = page.get_by_role("dialog", name=re.compile("Tolak kunjungan"))
    modal.locator("textarea").fill("abc")
    modal.get_by_role("button", name="Tolak kunjungan").click()
    expect(modal).to_contain_text("min. 5 karakter")
    modal.locator("textarea").fill("Dokumen pendukung tidak lengkap")
    modal.get_by_role("button", name="Tolak kunjungan").click()
    toast(page, f"Kunjungan {Ctx.tickets['sari']} ditolak")
    page.get_by_role("tab", name=re.compile(r"^Ditolak")).click()
    expect(page.locator("tr", has_text=Ctx.tickets["sari"])).to_have_count(1)
    step("reject: short reason refused, then rejected with reason")

    page.get_by_role("tab", name=re.compile(r"^Menunggu")).click()
    expect(page.locator("tr", has_text=Ctx.tickets["rudi"])).to_have_count(1)
    ticket = register("eko", "Eko Contoh")  # arrives while the list is open
    expect(page.locator("tr", has_text=ticket)).to_have_count(1, timeout=15_000)
    step("live list: a new kiosk registration appears without reload")
    page.get_by_role("searchbox").or_(page.get_by_placeholder(re.compile("Cari tiket"))).first.fill("Rudi")
    expect(page.locator("tbody tr")).to_have_count(1)
    expect(page.locator("tbody tr").first).to_contain_text(Ctx.tickets["rudi"])
    step("search narrows the list")
    logout(page)


def pkl_flow(page: Page) -> None:
    print("Seksi PERKASA:")
    login(page, "pkl")
    assert "Pengguna & Role" not in menu(page) and "Persetujuan" in menu(page), menu(page)
    nav(page, "Persetujuan")
    page.locator("tr", has_text=Ctx.tickets["rudi"]).click()
    dialog(page).get_by_role("button", name="Setujui & Check-in").click()
    modal = page.get_by_role("dialog", name=re.compile("Setujui & check-in"))
    modal.get_by_role("button", name="Setujui & Check-in").click()
    expect(modal).to_contain_text("Pilih pendamping")
    modal.locator("select").select_option(label="Andika Contoh")
    modal.get_by_role("button", name="Setujui & Check-in").click()
    toast(page, "disetujui & check-in")
    step("approve & check-in: escort required, then done")
    logout(page)


def desk_flow(page: Page) -> None:
    print("Security desk:")
    login(page, "satpam")
    expect(page).to_have_url(re.compile(r"/admin/visits$"))
    m = menu(page)
    assert "Persetujuan" not in m and "Laporan" not in m and "Kunjungan Hari Ini" in m, m
    step(f"desk role lands on today's visits; menu: {', '.join(m)}")

    def lookup(code: str) -> None:
        page.keyboard.press("Escape")  # close the previous visit's modal, as the officer would
        page.locator("#ticket").fill(code)
        page.locator("#ticket").press("Enter")

    lookup("ZZZZ9999")
    expect(page.get_by_text("Tidak ditemukan", exact=True)).to_be_visible()
    lookup(Ctx.tickets["tono"])
    expect(page.get_by_text("Belum disetujui")).to_be_visible()
    lookup(Ctx.tickets["sari"].lower())
    expect(page.get_by_text("Kunjungan ditolak")).to_be_visible()
    expect(page.get_by_text("Dokumen pendukung tidak lengkap")).to_be_visible()
    step("not found / pending / rejected (with reason) are blocked")

    lookup(Ctx.tickets["budi"])
    visit = page.get_by_role("dialog", name=f"Tiket {Ctx.tickets['budi']}")
    expect(visit.locator(".a-visit-note.device")).to_contain_text("Laptop Dell")
    expect(visit).to_contain_text(re.compile("andika prayoga", re.I))  # the kiosk's pendamping, from visitor data
    desk = visit.get_by_label("Pendamping (Seksi PERKASA)")  # the desk picks from Master Data "Seksi PERKASA"
    expect(desk).to_have_value("")
    desk.select_option(label="Andika Contoh")
    visit.get_by_role("button", name="Check-in").click()
    toast(page, "check-in")
    page.get_by_role("tab", name=re.compile(r"^Check-in")).click()
    expect(page.locator("tbody tr")).to_have_count(2)  # Budi (desk) and Rudi (approve & check-in)
    step("device check and kiosk pendamping shown, desk picks from Seksi PERKASA, check-in; 2 guests inside")

    lookup(Ctx.tickets["rudi"])
    page.get_by_role("button", name="Check-out").click()
    toast(page, "check-out")
    page.get_by_role("tab", name=re.compile(r"^Check-out")).click()
    expect(page.locator("tr", has_text=Ctx.tickets["rudi"])).to_have_count(1)
    step("check-out → Check-out tab")

    lookup(Ctx.tickets["rudi"])  # back the same day
    visit = page.get_by_role("dialog", name=f"Tiket {Ctx.tickets['rudi']}")
    expect(visit).to_contain_text("masuk ke-2 hari ini")
    visit.get_by_label("Pendamping (Seksi PERKASA)").select_option(index=1)
    visit.get_by_role("button", name="Check-in ulang").click()
    toast(page, "check-in ulang")
    lookup(Ctx.tickets["rudi"])
    page.get_by_role("button", name="Check-out").click()  # leaves again: later flows expect Rudi out
    toast(page, "check-out")
    step("re-entry the same day → Check-in ulang (entry 2), then check-out again")
    logout(page)


def visitors_flow(page: Page) -> None:
    print("visitors:")
    login(page, "admin")
    nav(page, "Pengunjung")
    page.get_by_placeholder(re.compile("Cari nama")).fill("Budi")
    page.locator("tbody tr", has_text="Budi").first.click()
    d = dialog(page)
    d.get_by_role("button", name="Tampilkan").click()
    expect(d).to_contain_text(NIK["budi"])
    d.get_by_role("button", name="Ubah data").click()
    form = dialog(page)
    form.get_by_label("No. HP").fill("0812 9999 8888")
    form.get_by_label("Instansi / perusahaan").fill("PT Contoh Baru")
    form.get_by_role("button", name="Simpan").click()
    toast(page, "Perubahan disimpan")
    expect(page.locator("tbody tr", has_text="Budi")).to_contain_text("PT Contoh Baru")
    step("reveal NIK, edit phone + company")

    page.get_by_placeholder(re.compile("Cari nama")).fill("Wati")
    row = page.locator("tbody tr", has_text="Wati")
    expect(row).to_contain_text("Perlu ditinjau")
    row.click()
    expect(dialog(page)).to_contain_text("18 digit")
    dialog(page).get_by_role("button", name="Ubah data").click()
    form = dialog(page)
    form.get_by_label("Nomor identitas baru").fill("123")
    form.get_by_role("button", name="Simpan").click()
    expect(page.locator(".a-toasts > *").last).to_have_class(re.compile(r"\berr\b"))
    expect(form).to_be_visible()  # an invalid number is refused, the form stays open
    form.get_by_label("Nomor identitas baru").fill("3175046512850007")
    form.get_by_role("button", name="Simpan").click()
    toast(page, "Perubahan disimpan")
    expect(page.locator("tbody tr", has_text="Wati")).not_to_contain_text("Perlu ditinjau")
    step("review flag: invalid number refused, valid number clears the flag")


def report_flow(page: Page) -> None:
    print("report:")
    nav(page, "Laporan")
    total = page.locator(".a-stats-inline div", has_text="Kunjungan").locator("b")
    expect(total).to_have_text("5")
    status = page.get_by_role("combobox", name="Status")  # the column picker also has a "Status" checkbox
    status.select_option(label="Ditolak")
    expect(total).to_have_text("1")
    status.select_option(label="Semua")
    expect(total).to_have_text("5")
    with page.expect_download() as dl:
        page.get_by_role("button", name="Export to Excel").click()
    path = dl.value.path()
    ws = load_workbook(io.BytesIO(Path(path).read_bytes())).active
    assert ws is not None
    rows = [r for r in ws.iter_rows(values_only=True) if any(r)]
    text = json.dumps(rows, default=str)
    headers = [h.text_content() for h in page.locator(".a-report thead th").all()]
    assert list(rows[0]) == headers, (rows[0], headers)  # Excel columns = the visible table columns, same order
    assert "Instansi" in headers and "Check-in" in headers, headers
    assert "contoh" in text.lower(), "export has no visitors"
    assert NIK["budi"] not in text, "export must mask ID numbers"
    expect(page.get_by_role("alertdialog")).to_contain_text("Ekspor berhasil")
    page.get_by_role("alertdialog").get_by_role("button").first.click()
    step(f"filters (5 → 1 rejected), Excel = visible columns ({len(rows)} rows incl. header), NIK masked")


def log_flow(page: Page) -> None:
    print("activity log:")
    nav(page, "Log Aktivitas")
    body = page.locator("tbody")
    for text in [
        "Menyetujui kunjungan",
        "Menolak kunjungan",
        "Melihat nomor identitas lengkap",
        "Mengunduh laporan kunjungan",
        "Mengubah data pengunjung",
        "masuk gedung",
        "keluar gedung",
    ]:
        expect(body).to_contain_text(text)
    page.get_by_label("Filter aktivitas").select_option(value="REJECT")
    expect(page.locator("tbody tr")).to_have_count(1)
    expect(body).to_contain_text("Dokumen pendukung tidak lengkap")
    step("every action above is logged; filter by activity")


def users_flow(page: Page) -> None:
    print("users & roles:")
    nav(page, "Pengguna & Role")
    page.get_by_role("button", name="Tambah pengguna").click()
    form = dialog(page)
    form.get_by_label("Nama lengkap").fill("Agus Contoh")
    form.get_by_label("Username").fill("agus")
    form.get_by_label("Kata sandi awal").fill("agus-password-1")
    form.get_by_role("button", name="Simpan").click()
    toast(page, "Pengguna agus dibuat")
    step("user created (default role Security)")

    page.get_by_role("tab", name="Role & Permission").click()
    page.get_by_role("button", name="New Role").click()
    modal = page.get_by_role("dialog", name="New Role")
    modal.get_by_label("Kode").fill("AUDITOR")
    modal.get_by_label("Nama").fill("Auditor")
    modal.get_by_role("button", name="Buat").click()
    toast(page, "Role Auditor dibuat")
    page.get_by_label("Auditor: audit.view").check()
    page.locator("button:not([disabled])", has_text="Simpan").click()
    toast(page, "Permission Auditor disimpan")
    step("custom role Auditor with audit.view only")

    page.get_by_role("tab", name="Pengguna").click()
    page.locator("tbody tr", has_text="@agus").click()
    dialog(page).get_by_label("Role").select_option(label="Auditor")
    dialog(page).get_by_role("button", name="Simpan").click()
    toast(page, "Perubahan disimpan")
    page.locator("tbody tr", has_text="@admin").click()
    expect(dialog(page).get_by_label("Role")).to_be_disabled()
    dialog(page).get_by_role("button", name="Batal").click()
    step("role assigned; own role cannot be changed")
    logout(page)

    login(page, "agus", "agus-password-1")
    m = menu(page)
    assert "Log Aktivitas" in m and "Persetujuan" not in m and "Pengguna & Role" not in m, m
    step(f"Auditor menu follows permissions: {', '.join(m)}")
    logout(page)

    login(page, "admin")
    nav(page, "Pengguna & Role")
    page.locator("tbody tr", has_text="@agus").click()
    dialog(page).get_by_role("button", name="Atur ulang kata sandi").click()
    modal = page.get_by_role("dialog", name="Kata sandi baru")
    modal.get_by_label("Kata sandi baru").fill("agus-password-2")
    modal.get_by_role("button", name="Simpan").click()
    toast(page, "Kata sandi diganti")
    page.get_by_role("button", name="Hapus akun Agus Contoh").click()
    page.get_by_role("dialog", name="Hapus akun Agus Contoh?").get_by_role("button", name="Hapus").click()
    toast(page, "Akun Agus Contoh dihapus")
    expect(page.locator("tbody tr", has_text="@agus")).to_have_count(0)
    logout(page)
    page.locator("input[name=username]").fill("agus")
    page.locator("input[name=password]").fill("agus-password-2")
    page.get_by_role("button", name="Masuk").click()
    expect(page.get_by_role("alert")).to_be_visible()
    step("password reset, account deleted → hidden, login refused")

    login(page, "admin")
    nav(page, "Pengguna & Role")
    page.get_by_role("button", name="Tambah pengguna").click()
    form = dialog(page)
    form.get_by_label("Nama lengkap").fill("Agus Kembali")
    form.get_by_label("Username").fill("agus")
    form.get_by_label("Kata sandi awal").fill("agus-password-3")
    form.get_by_role("button", name="Simpan").click()
    toast(page, "Pengguna agus dibuat")
    expect(page.locator("tbody tr", has_text="@agus")).to_have_count(1)
    expect(page.locator("tbody tr", has_text="@agus")).to_contain_text("Agus Kembali")
    logout(page)
    login(page, "agus", "agus-password-3")
    logout(page)
    step("same username added again → a new account, signs in")


def master_flow(page: Page) -> None:
    print("master data:")
    login(page, "admin")
    nav(page, "Master Data")
    page.get_by_role("button", name="Tambah").click()
    page.get_by_placeholder("Nama").fill("monitoring")
    page.get_by_role("button", name="Simpan").click()
    toast(page, "sudah ada")
    page.get_by_placeholder("Nama").fill("Audit Internal")
    page.get_by_role("button", name="Simpan").click()
    toast(page, "Tersimpan")
    page.locator("tr", has_text="Audit Internal").get_by_role("button", name="Ubah").click()
    page.get_by_placeholder("Nama").fill("Audit Internal DJP")
    page.get_by_role("button", name="Simpan").click()
    expect(page.locator("tr", has_text="Audit Internal DJP")).to_have_count(1)
    names = [p["name"] for p in http("GET", "/kiosk/options", headers={"X-Kiosk-Token": Ctx.kiosk})["purposes"]]
    assert "Audit Internal DJP" in names, names
    page.get_by_role("button", name="Hapus Audit Internal DJP").click()
    page.get_by_role("dialog", name="Hapus Audit Internal DJP?").get_by_role("button", name="Hapus").click()
    toast(page, "Audit Internal DJP dihapus")
    expect(page.locator("tr", has_text="Audit Internal DJP")).to_have_count(0)
    names = [p["name"] for p in http("GET", "/kiosk/options", headers={"X-Kiosk-Token": Ctx.kiosk})["purposes"]]
    assert "Audit Internal DJP" not in names, names
    step("duplicate refused; add, rename, delete → gone from admin and the kiosk")


def account_flow(page: Page) -> None:
    print("own account:")
    page.locator(".a-account-row").click()
    page.get_by_role("menuitem", name="Profil saya").click()
    modal = page.get_by_role("dialog", name="Profil saya")
    modal.locator("input[type=file]").set_input_files(str(ROOT / "frontend/public/logo-djp.png"))
    toast(page, "Foto profil diperbarui")
    modal.get_by_role("button", name="Hapus").click()
    toast(page, "Foto profil dihapus")
    modal.get_by_role("button", name="Tutup").last.click()
    step("profile photo upload + remove")

    page.locator(".a-account-row").click()
    page.get_by_role("menuitem", name="Ubah kata sandi").click()
    modal = page.get_by_role("dialog", name="Ubah kata sandi")
    modal.get_by_label("Kata sandi saat ini").fill("not-my-password")
    modal.get_by_label(re.compile(r"^Kata sandi baru")).fill("admin-password-2")
    modal.get_by_label("Ulangi kata sandi baru").fill("admin-password-2")
    modal.get_by_role("button", name="Simpan").click()
    expect(modal.get_by_role("alert")).to_be_visible()
    modal.get_by_label("Kata sandi saat ini").fill(PW)
    modal.get_by_role("button", name="Simpan").click()
    toast(page, "Kata sandi diubah")
    logout(page)
    login(page, "admin", "admin-password-2")
    step("password change: wrong current refused; new password works")


def invite_flow(page: Page) -> None:
    print("employee guest registration:")
    logout(page)
    login(page, "satpam")
    assert "Daftarkan Tamu" not in menu(page), menu(page)
    logout(page)
    login(page, "admin", "admin-password-2")
    nav(page, "Daftarkan Tamu")
    png = io.BytesIO()
    Image.new("RGB", (1200, 760), (40, 90, 160)).save(png, "PNG")
    files = page.locator("input[type=file]")
    files.nth(0).set_input_files({"name": "ktp.png", "mimeType": "image/png", "buffer": png.getvalue()})
    files.nth(1).set_input_files({"name": "wajah.png", "mimeType": "image/png", "buffer": png.getvalue()})
    expect(page.locator(".a-upload img")).to_have_count(2)
    page.get_by_label("Nomor identitas").fill("3175011508850004")
    page.get_by_label("Nama lengkap").fill("Lina Undangan")
    page.get_by_label("Instansi / perusahaan").fill("PT Contoh Undangan")
    page.get_by_label("No. HP").fill("+62 812-3456-7000")
    expect(page.get_by_label("No. HP")).to_have_value("081234567000")
    page.get_by_label("Email").fill("lina@contoh.test")
    page.get_by_role("combobox", name=re.compile(r"^Keperluan")).select_option(label="Monitoring")
    page.get_by_role("combobox", name=re.compile(r"^Lantai tujuan")).select_option(label="Lantai 2 - DC DJP")
    page.get_by_label("Detail keperluan").fill("Rapat koordinasi jaringan")
    page.get_by_label("Tamu membawa perangkat").check()
    page.get_by_placeholder("Jenis barang").fill("Laptop")
    page.get_by_placeholder("Merk / tipe").fill("Dell Latitude")
    page.get_by_placeholder("Keperluan").fill("Presentasi")
    page.get_by_placeholder("Cari pendamping…").fill("ANDIKA")
    page.locator(".a-suggest button", has_text="ANDIKA PRAYOGA").click()
    page.get_by_role("combobox", name=re.compile(r"^Seksi PERKASA")).select_option(label="Andika Contoh")
    page.screenshot(path=f"{SHOTS}/invite-form.png", full_page=True)
    page.get_by_role("button", name="Daftarkan tamu").click()
    d = page.get_by_role("alertdialog").or_(page.get_by_role("dialog")).last
    expect(d).to_contain_text("Tamu terdaftar")
    ticket = re.search(r"Nomor tiket (\S+)\.", d.inner_text()).group(1)
    d.get_by_role("button", name="OK").click()
    expect(page.get_by_label("Nama lengkap")).to_have_value("")
    step(f"permission-gated menu; form with uploaded files, device and pendamping → ticket {ticket}, form cleared")
    nav(page, "Persetujuan")
    page.locator("tr", has_text=ticket).click()
    expect(dialog(page)).to_contain_text("Didaftarkan oleh Admin E2E")
    expect(dialog(page)).to_contain_text("Andika Prayoga")  # pendamping, shown in title case
    step("the visit waits in Persetujuan, marked as registered by the employee")


def access_status(path: str, headers: dict) -> int:
    req = urllib.request.Request(API.replace("/api/v1", "") + path, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code

def api_keys_flow(page: Page) -> None:
    print("access keys:")
    page.keyboard.press("Escape")  # the previous flow leaves a visit detail open
    expect(page.get_by_role("dialog")).to_have_count(0)
    nav(page, "Pengguna & Role")
    page.get_by_role("tab", name="Access Keys").click()
    # kiosk token: created in the admin, works on the kiosk API, deleted → refused
    page.get_by_role("button", name="New kiosk token").click()
    page.get_by_label("Nama kiosk").fill("Kiosk Lobby E2E")
    dialog(page).get_by_role("button", name="Simpan").click()
    token = dialog(page).locator(".a-secret code").first.inner_text()
    assert token.startswith("kiosk_") and "kiosk_token=" in dialog(page).locator(".a-secret code").nth(1).inner_text()
    dialog(page).get_by_role("button", name="Sudah saya simpan").click()
    assert access_status("/api/v1/kiosk/options", {"X-Kiosk-Token": token}) == 200
    page.get_by_role("button", name="Hapus kiosk token Kiosk Lobby E2E").click()
    dialog(page).get_by_role("button", name="Hapus").click()
    toast(page, "kiosk token Kiosk Lobby E2E dihapus")
    expect(page.locator("tr", has_text="Kiosk Lobby E2E")).to_have_count(0)
    assert access_status("/api/v1/kiosk/options", {"X-Kiosk-Token": token}) == 401
    step("kiosk token: create (shown once with setup link, works), delete → gone and refused at once")
    # API key: the same, on the integration API
    page.get_by_role("button", name="New API key").click()
    page.get_by_label("Nama sistem").fill("VMS Gedung E2E")
    dialog(page).get_by_role("button", name="Simpan").click()
    secret = dialog(page).locator(".a-secret code").inner_text()
    assert secret.startswith("vmsapi_"), secret
    page.screenshot(path=f"{SHOTS}/api-key-created.png")
    dialog(page).get_by_role("button", name="Sudah saya simpan").click()
    assert access_status("/api/integration/v1/options", {"X-Api-Key": secret}) == 200
    page.screenshot(path=f"{SHOTS}/access-keys-tab.png")
    page.get_by_role("button", name="Hapus API key VMS Gedung E2E").click()
    dialog(page).get_by_role("button", name="Hapus").click()
    toast(page, "API key VMS Gedung E2E dihapus")
    expect(page.locator("tr", has_text="VMS Gedung E2E")).to_have_count(0)
    assert access_status("/api/integration/v1/options", {"X-Api-Key": secret}) == 401
    step("API key: create (shown once, works), delete → gone and refused at once")

def main() -> int:
    setup_db()
    env = {
        **os.environ,
        "VMS_DATABASE_URL": f"postgresql+psycopg://vms_app:vms_app@127.0.0.1:55432/{DB}",
        "VMS_MIGRATION_DATABASE_URL": f"postgresql+psycopg://vms:vms@127.0.0.1:55432/{DB}",
    }
    procs = [
        subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:create_app", "--factory", "--port", "8000"],
            cwd=ROOT / "backend",
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ),
        subprocess.Popen(
            ["npm", "run", "preview", "--", "--port", "4173", "--strictPort", "--host", "127.0.0.1"],
            cwd=ROOT / "frontend",
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ),
    ]
    try:
        wait_http("http://127.0.0.1:8000/api/version")
        wait_http(UI)
        register("budi", "Budi Contoh", devices=True)
        register("sari", "Sari Contoh")
        register("rudi", "Rudi Contoh")
        register("tono", "Tono Contoh")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=["--no-sandbox"])
            context = browser.new_context(
                viewport={"width": 1440, "height": 900}, timezone_id="Asia/Jakarta", accept_downloads=True
            )
            context.set_default_timeout(10_000)
            page = context.new_page()
            login_flow(page)
            dashboard_flow(page)
            approvals_flow(page, context)
            pkl_flow(page)
            desk_flow(page)
            visitors_flow(page)
            report_flow(page)
            log_flow(page)
            users_flow(page)
            master_flow(page)
            account_flow(page)
            invite_flow(page)
            api_keys_flow(page)
            browser.close()
        print("E2E ADMIN PASSED")
        return 0
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:  # an open live-update stream can hold uvicorn's graceful shutdown
                p.kill()


if __name__ == "__main__":
    sys.exit(main())
