"""End-to-end smoke: kiosk registration through the scanner path → admin Approve & Check-in → check-out → expired
session. Uses its own database (vms_e2e) with synthetic data only.

    cd backend && uv run --with playwright python ../scripts/e2e_smoke.py
"""

import contextlib
import os
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("VMS_JWT_SECRET", secrets.token_hex(32))

from playwright.sync_api import expect, sync_playwright  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.cli import create_kiosk, create_user, seed_defaults  # noqa: E402
from app.masters.models import DeviceBrand, DeviceType, Floor, SeksiStaff, VisitPurpose  # noqa: E402
from app.visitors.models import Visitor, id_type_id  # noqa: E402
from tests.conftest import migrate, recreate_database  # noqa: E402

UI = "http://127.0.0.1:4173"
PASSWORD = "e2e-password-123"
ESCORT_NIK = "3175012001900003"


def wait_http(url: str, seconds: float = 60) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError(f"{url} did not come up")


def setup_db() -> str:
    owner = recreate_database("vms_e2e")
    migrate(owner)
    engine = create_engine(owner)
    with Session(engine) as db:
        seed_defaults(db)
        create_user(db, "admin", "Admin E2E", "SUPER_ADMIN", PASSWORD)
        create_user(db, "pkl", "Dewi Contoh", "SEKSI_PKL", PASSWORD)
        db.add_all([VisitPurpose(name="Monitoring"), Floor(name="Lantai 2 - DC DJP"), SeksiStaff(name="Andika Contoh")])
        db.add_all([DeviceType(name="Laptop"), DeviceBrand(name="Dell")])
        # the pendamping is picked from visitor data on the kiosk
        ktp = id_type_id(db, "KTP")
        db.add(Visitor(id_type_id=ktp, id_number=ESCORT_NIK, name="ANDIKA PRAYOGA", phone="081200000001"))
        token = create_kiosk(db, "Kiosk E2E")
        db.commit()
    engine.dispose()
    return token


def step(msg: str) -> None:
    print(f"  ✓ {msg}", flush=True)


def start(cmd: list[str], cwd: Path, env: dict | None = None) -> subprocess.Popen:
    """A child in its own process group, so stop() also ends what it spawns (npm leaves vite preview behind)."""
    return subprocess.Popen(
        cmd, cwd=cwd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True
    )


def stop(procs: list[subprocess.Popen]) -> None:
    for p in procs:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(p.pid, signal.SIGTERM)
    for p in procs:
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:  # an open live-update stream can hold uvicorn's graceful shutdown
            with contextlib.suppress(ProcessLookupError):
                os.killpg(p.pid, signal.SIGKILL)


def launch(pw, args: list[str]):
    """Playwright's own Chromium, or the installed Chrome when that is not downloaded (e.g. running as root)."""
    try:
        return pw.chromium.launch(args=args)
    except Exception:
        return pw.chromium.launch(channel="chrome", args=args)


def main() -> int:
    kiosk_token = setup_db()
    media = tempfile.mkdtemp(prefix="vms-e2e-media-")
    env = {
        **os.environ,
        "VMS_DATABASE_URL": "postgresql+psycopg://vms_app:vms_app@127.0.0.1:55432/vms_e2e",
        "VMS_MIGRATION_DATABASE_URL": "postgresql+psycopg://vms:vms@127.0.0.1:55432/vms_e2e",
        "VMS_MEDIA_DIR": media,
    }
    procs = [
        start(
            [sys.executable, "-m", "uvicorn", "app.main:create_app", "--factory", "--port", "8000"],
            ROOT / "backend",
            env,
        ),
        start([str(ROOT / "agent/.venv/bin/python"), str(ROOT / "scripts/fake_agent.py"), UI], ROOT / "agent"),
        start(
            ["npm", "run", "preview", "--", "--port", "4173", "--strictPort", "--host", "127.0.0.1"], ROOT / "frontend"
        ),
    ]
    try:
        wait_http("http://127.0.0.1:8000/api/version")
        wait_http("http://127.0.0.1:8765/status")
        wait_http(UI)
        with sync_playwright() as pw:
            browser = launch(
                pw, ["--no-sandbox", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"]
            )
            ticket = kiosk_flow(browser, kiosk_token)
            admin_flow(browser, ticket)
            browser.close()
        print("E2E SMOKE PASSED")
        return 0
    finally:
        stop(procs)


def kiosk_flow(browser, token: str) -> str:
    print("kiosk:")
    page = browser.new_page(viewport={"width": 1080, "height": 1920})
    page.goto(f"{UI}/?kiosk_token={token}")
    expect(page).to_have_url(re.compile(r"/$"))  # token removed from the address bar
    page.locator(".cta").click()
    page.get_by_role("button", name=re.compile(r"^KTP")).click()
    step("enrolled kiosk, chose KTP")
    name = page.locator(".card input").nth(1)  # the ID number is first since the manual-lookup change
    # agent scan → server OCR picked the data side; OCR may drop the space between words (visitor checks the field)
    expect(name).to_have_value(re.compile(r"^BUDI ?CONTOH$"), timeout=60_000)
    expect(page.locator(".card input").nth(0)).to_have_value("3175041102870002")
    step("scanner path: OCR filled name + NIK")
    page.locator(".card input").nth(2).fill("081234567890")
    page.locator(".card input").nth(3).fill("budi@contoh.test")
    page.locator(".card input").nth(4).fill("PT Contoh Sejahtera")
    page.get_by_role("button", name="Lanjut").click()
    page.get_by_role("button", name=re.compile("Ambil foto")).click()
    page.wait_for_timeout(3500)
    page.get_by_role("button", name="Lanjut").click()
    step("face photo taken (fake camera)")
    page.get_by_role("combobox", name=re.compile("Keperluan")).click()
    page.get_by_role("option", name="Monitoring", exact=True).click()
    page.get_by_role("button", name="Lantai 2 - DC DJP").click()
    page.locator("textarea").fill("Pemeliharaan UPS")
    page.get_by_role("button", name="Lanjut").click()
    page.get_by_role("button", name=re.compile(r"^Ya")).click()
    jenis = page.get_by_role("combobox", name=re.compile("Jenis barang"))
    jenis.fill("lap")
    page.get_by_role("option", name="Laptop").click()  # a suggestion from Master Data, drawn on the kiosk canvas
    expect(jenis).to_have_value("Laptop")
    page.get_by_role("combobox", name=re.compile("Merk")).fill("Dell Latitude")  # free text is fine too
    page.locator(".device textarea").fill("Konfigurasi switch")
    staff = page.get_by_role("combobox", name=re.compile("Staf pendamping"))
    staff.fill("an")
    expect(page.get_by_text("Ketik minimal 3 huruf")).to_be_visible()
    staff.fill("andika")
    page.get_by_role("option", name=re.compile("ANDIKA PRAYOGA")).click()
    picked = page.locator(".person-picked")
    expect(picked).to_contain_text("ANDIKA PRAYOGA")
    expect(picked).to_contain_text("••••")
    assert ESCORT_NIK not in picked.inner_text(), "the kiosk must never show a full NIK"
    page.get_by_role("combobox", name=re.compile("Seksi PERKASA")).click()
    page.get_by_role("option", name="Andika Contoh").click()  # from Master Data "Seksi PERKASA"
    page.get_by_role("button", name="Lanjut").click()
    expect(page.get_by_text("ANDIKA PRAYOGA")).to_be_visible()  # on the summary
    step("device: type from suggestions; pendamping found by search in visitor data (masked)")
    submit = page.get_by_role("button", name="Kirim pendaftaran")
    submit.dblclick()  # a double tap must still register once
    ticket = page.locator(".tk b").inner_text(timeout=30_000).strip()
    assert re.fullmatch(r"[A-Z0-9]{8}", ticket), ticket
    step(f"registered, ticket {ticket}")
    page.close()
    return ticket


def admin_flow(browser, ticket: str) -> None:
    print("admin:")
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(f"{UI}/admin")
    page.locator("input[name=username]").fill("pkl")
    page.locator("input[name=password]").fill(PASSWORD)
    page.get_by_role("button", name="Masuk").click()
    page.locator("nav").get_by_role("link", name="Persetujuan").click()
    page.get_by_text("Kolom").click()  # Tiket is hidden by default; rows are found by ticket below
    page.get_by_role("checkbox", name="Tiket").check()
    page.get_by_text("Kolom").click()
    rows = page.locator("tr", has_text=ticket)
    expect(rows).to_have_count(1)  # the double tap created exactly one visit
    rows.click()
    page.get_by_role("button", name="Setujui & Check-in").first.click()
    escort = page.locator("[role=dialog] select").last  # "Pendamping (Seksi PERKASA)": the desk picks
    expect(escort).to_have_value("")
    escort.select_option(label="Andika Contoh")
    page.get_by_role("dialog").last.get_by_role("button", name="Setujui & Check-in").click()
    expect(page.get_by_text("disetujui & check-in")).to_be_visible()
    step("Seksi PERKASA: Approve & Check-in")
    page.locator("nav").get_by_role("link", name="Kunjungan Hari Ini").click()
    page.locator("#ticket").fill(ticket.lower())
    page.locator("#ticket").press("Enter")
    page.get_by_role("button", name="Check-out").click()
    expect(page.get_by_text(re.compile(r"check-out · "))).to_be_visible()  # the toast, not the Check-out tab
    step("check-out")
    page.evaluate("sessionStorage.setItem('djp-vms-staff-token', 'expired.or.revoked')")
    page.reload()
    expect(page.get_by_role("heading", name="Masuk")).to_be_visible()
    step("invalid session → back to login")
    page.close()


if __name__ == "__main__":
    sys.exit(main())
