"""Invented demo data: staff, masters, a kiosk, and `days` of visit history ending today. Every name, NIK and phone
number is made up. Refuses to run on a database that already holds visitors, so it can never mix into real data."""

import random
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.cli import create_kiosk, create_user, seed_defaults
from app.core import clock
from app.core.config import get_settings
from app.core.normalize import normalize_company
from app.masters.models import DeviceBrand, DeviceType, Floor, SeksiStaff, VisitPurpose
from app.users.models import AppUser
from app.visitors.models import Company, Visitor, id_type_id
from app.visits.models import Attendance, VisitDevice, VisitRequest
from app.visits.service import new_ticket

STAFF = [  # username, name, role
    ("admin", "Administrator Demo", "SUPER_ADMIN"),
    ("pkl.dewi", "Dewi Lestari", "SEKSI_PKL"),
    ("pkl.rizky", "Rizky Pratama", "SEKSI_PKL"),
    ("satpam.joko", "Joko Susilo", "SECURITY"),
    ("satpam.agus", "Agus Setiawan", "SECURITY"),
]
FLOORS = ["Lobi", "Lantai 2", "Lantai 3", "Lantai 5", "Lantai 7", "Lantai 9"]
PURPOSES = ["Rapat", "Konsultasi Perpajakan", "Pengantaran Dokumen", "Perbaikan Perangkat", "Wawancara", "Audit"]
ESCORTS = ["Bambang Hartono", "Siti Rahmawati", "Andi Wijaya", "Maya Kusuma", "Hendra Gunawan"]
DEVICE_TYPES = ["Laptop", "Server", "Switch Jaringan", "Printer", "Hard Disk Eksternal"]
DEVICE_BRANDS = ["Dell", "HP", "Lenovo", "Cisco", "Asus", "Seagate"]
COMPANIES = [
    "PT Sinar Nusantara",
    "PT Cahaya Teknologi",
    "CV Mitra Abadi",
    "PT Data Prima Solusi",
    "PT Bangun Karya Mandiri",
    "PT Arunika Konsultan",
    "Kantor Akuntan Publik Wijaya",
    "PT Global Infra Persada",
    "PT Kurir Cepat Indonesia",
    "PT Samudra Logistik",
    "CV Sentosa Jaya",
    "PT Mega Sistem Integrasi",
    "PT Nusa Pangan Lestari",
    "Universitas Bina Ilmu",
    "PT Pilar Energi",
    "PT Langit Biru Media",
]
FIRST = [
    "Budi",
    "Siti",
    "Ahmad",
    "Rina",
    "Dedi",
    "Ayu",
    "Fajar",
    "Putri",
    "Hadi",
    "Lina",
    "Yoga",
    "Nur",
    "Eko",
    "Wulan",
    "Arif",
    "Intan",
    "Bayu",
    "Citra",
    "Rudi",
    "Sari",
    "Galih",
    "Dian",
    "Irfan",
    "Fitri",
    "Teguh",
    "Mega",
]
LAST = [
    "Santoso",
    "Wibowo",
    "Hidayat",
    "Saputra",
    "Kurniawan",
    "Permata",
    "Nugroho",
    "Rahayu",
    "Halim",
    "Firmansyah",
    "Utami",
    "Setiadi",
    "Purnomo",
    "Anggraini",
    "Siregar",
    "Nasution",
    "Simanjuntak",
    "Wardhana",
]
DETAILS = [
    "Rapat koordinasi",
    "Konsultasi SPT Tahunan",
    "Mengantar berkas",
    "Pemeliharaan server",
    "Presentasi produk",
    "Pemeriksaan dokumen",
    "Wawancara kandidat",
    "Instalasi jaringan",
]


def seed_demo(db: Session, password: str, rng: random.Random | None = None, days: int = 180) -> str:
    """Fills an empty database with demo data; returns the demo kiosk token."""
    if db.query(Visitor.id).first() is not None:
        raise SystemExit("refusing: the database already has visitors (seed-demo is for an empty demo database only)")
    rng = rng or random.Random(7)
    tz = ZoneInfo(get_settings().timezone)
    seed_defaults(db)

    users = {
        u: db.query(AppUser).filter_by(username=u, active=True).one_or_none() or create_user(db, u, n, r, password)
        for u, n, r in STAFF
    }
    pkl = [users["pkl.dewi"], users["pkl.rizky"]]
    desk = [users["satpam.joko"], users["satpam.agus"]]
    for model, names in [
        (Floor, FLOORS),
        (VisitPurpose, PURPOSES),
        (SeksiStaff, ESCORTS),
        (DeviceType, DEVICE_TYPES),
        (DeviceBrand, DEVICE_BRANDS),
    ]:
        db.add_all(model(name=n, sort_order=i) for i, n in enumerate(names))
    db.flush()
    floors, purposes, escorts = (db.query(m).all() for m in (Floor, VisitPurpose, SeksiStaff))
    token = create_kiosk(db, "Kiosk Lobi (demo)")

    companies = [Company(name=n, normalized_name=normalize_company(n)) for n in COMPANIES]
    db.add_all(companies)
    db.flush()

    visitors: list[Visitor] = []
    used: set[str] = set()
    while len(visitors) < 60 + days:  # longer history, more distinct people
        birth = f"{rng.randint(1, 28):02d}{rng.randint(1, 12):02d}{rng.randint(70, 99)}"
        nik = f"3175{rng.randint(10, 99)}{birth}{rng.randint(1, 9999):04d}"
        if nik in used:
            continue
        used.add(nik)
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        visitors.append(
            Visitor(
                id_type_id=id_type_id(db, "KTP"),
                id_number=nik,
                name=name,
                phone=f"08{rng.randint(11, 99)}{rng.randint(10_000_000, 99_999_999)}",
                email=f"{name.lower().replace(' ', '.')}@contoh.id" if rng.random() < 0.6 else None,
                company_id=rng.choice(companies).id if rng.random() < 0.85 else None,
            )
        )
    db.add_all(visitors)
    db.flush()
    regulars = visitors[: 15 + days // 6]  # like production: a few regulars make up much of the traffic

    today = clock.today()
    now = clock.now()
    for back in range(days, -1, -1):
        day = today - timedelta(days=back)
        weekend = day.weekday() >= 5 and back
        n = rng.randint(0, 2) if weekend else rng.randint(6, 14) if back else 12  # weekends are quiet
        for _ in range(n):
            _visit(
                db,
                rng,
                tz,
                day,
                now,
                back == 0,
                rng.choice(regulars if rng.random() < 0.5 else visitors),
                floors,
                purposes,
                escorts,
                pkl,
                desk,
            )
    db.flush()
    return token


def _visit(
    db, rng, tz, day: date, now: datetime, is_today: bool, visitor, floors, purposes, escorts, pkl, desk
) -> None:
    arrive = datetime.combine(day, datetime.min.time(), tz) + timedelta(
        hours=rng.randint(8, 15), minutes=rng.randint(0, 59)
    )
    if is_today and arrive > now:
        # Today's arrivals happened between opening (07:00) and now; before opening they are all "just now".
        opening = datetime.combine(day, datetime.min.time(), tz) + timedelta(hours=7)
        span = max(int((now - opening).total_seconds() // 60), 1)
        arrive = now - timedelta(minutes=rng.randint(0, min(span, 240)))
    devices = rng.random() < 0.15
    roll = rng.random()
    # Today: some still waiting, some inside; earlier days: decided and checked out (a few rejected).
    status = ("PENDING" if roll < 0.25 else "APPROVED") if is_today else ("REJECTED" if roll < 0.05 else "APPROVED")
    approver = rng.choice(pkl)
    decided = arrive + timedelta(minutes=rng.randint(2, 15))
    v = VisitRequest(
        ticket_code=new_ticket(db),
        visitor_id=visitor.id,
        company_id=visitor.company_id,
        purpose_id=rng.choice(purposes).id,
        floor_id=rng.choice(floors).id,
        start_date=day,
        end_date=day,
        details=rng.choice(DETAILS),
        status=status,
        entry_mode=rng.choice(["SCAN", "SCAN", "SCAN", "MANUAL"]),
        legacy_escort_staff_id=rng.choice(escorts).id if devices else None,
        seksi_staff_id=rng.choice(escorts).id if devices else None,  # Master Data "Seksi PERKASA"
        created_at=arrive,
        updated_at=arrive,
    )
    if status != "PENDING":
        v.decided_by_user_id, v.decided_at = approver.id, decided
        if status == "REJECTED":
            v.reject_reason = "Tidak ada janji temu dengan pegawai yang dituju."
    db.add(v)
    db.flush()
    if devices:
        db.add(
            VisitDevice(
                visit_request_id=v.id,
                device_type=rng.choice(DEVICE_TYPES),
                device_brand=rng.choice(DEVICE_BRANDS),
                purpose="Pemeliharaan / presentasi",
            )
        )
    if status != "APPROVED" or (is_today and rng.random() < 0.15):
        return  # approved but not arrived yet
    checked_in = decided + timedelta(minutes=rng.randint(1, 10))
    out = checked_in + timedelta(minutes=rng.randint(30, 240))
    still_inside = is_today and (out > now or rng.random() < 0.5)
    db.add(
        Attendance(
            visit_request_id=v.id,
            checked_in_at=min(checked_in, now),
            checked_in_by_user_id=rng.choice(desk).id,
            checked_out_at=None if still_inside else out,
            checked_out_by_user_id=None if still_inside else rng.choice(desk).id,
            seksi_staff_id=v.legacy_escort_staff_id,
            created_at=checked_in,
            updated_at=checked_in,
        )
    )
