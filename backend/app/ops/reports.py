"""Monthly maintenance (PM/CM) and security reports as Excel files, produced by `vms-admin` (docs/operations.md).

Read only: a report changes nothing. Personal data: the security report holds usernames and IP addresses, so the
file is handled like a backup.
"""

import io
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from openpyxl import Workbook
from openpyxl.cell import Cell, WriteOnlyCell
from openpyxl.styles import Font
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.audit.describe import activity_label
from app.audit.models import AuditEvent
from app.audit.router import with_summaries
from app.core import clock
from app.core.config import get_settings
from app.integration.models import ApiKey
from app.kiosk.models import KioskDevice
from app.ops.models import HealthCheck, ServerError
from app.rbac.models import Role
from app.reports.router import DATETIME, LEFT, _cell, _local
from app.users.models import AppUser
from app.visits.models import Attendance, VisitRequest

MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober",
          "November", "Desember"]  # fmt: skip
MB, GB = 1024**2, 1024**3
HOUR = timedelta(hours=1)
# Staff actions a security review reads one by one; kiosk lookups are counted in the summary instead.
SENSITIVE = {"EXPORT", "DELETE", "VIEW_ID", "VIEW_ID_IMAGE", "KIOSK_CREATE", "KIOSK_DELETE", "KIOSK_UPDATE",
             "API_KEY_CREATE", "API_KEY_DELETE", "API_KEY_UPDATE"}  # fmt: skip
ROW_LIMIT = 50_000


@dataclass
class Sheet:
    title: str
    headers: Sequence[str]
    widths: Sequence[int]
    rows: Iterable[Sequence[object]]


def period(month: str) -> tuple[datetime, datetime, str]:
    """ "2026-11" -> start and end (WIB midnights) and "November 2026"."""
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise ValueError("month must look like 2026-11")
    first = date.fromisoformat(f"{month}-01")
    nxt = date(first.year + first.month // 12, first.month % 12 + 1, 1)
    return clock.start_of_day(first), clock.start_of_day(nxt), f"{MONTHS[first.month - 1]} {first.year}"


def _xlsx(sheets: list[Sheet]) -> bytes:
    wb = Workbook(write_only=True)
    for s in sheets:
        ws = wb.create_sheet(s.title)
        ws.freeze_panes = "A2"
        for i, width in enumerate(s.widths):
            ws.column_dimensions[chr(65 + i)].width = width

        def cell(value: object, bold: bool = False, ws=ws) -> Cell:
            if isinstance(value, datetime):
                value = _local(value)
            c = WriteOnlyCell(ws, _cell(value))  # pyright: ignore[reportArgumentType]
            c.alignment = LEFT
            if isinstance(value, datetime):
                c.number_format = DATETIME
            if bold:
                c.font = Font(bold=True)
            return c

        ws.append([cell(h, bold=True) for h in s.headers])
        for row in s.rows:
            ws.append([cell(v) for v in row])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _hours(start: datetime, end: datetime) -> list[datetime]:
    out, t = [], start
    while t + HOUR <= end:
        out.append(t)
        t += HOUR
    return out


def _downtime(missing: list[datetime]) -> list[tuple[datetime, datetime, int]]:
    """Consecutive missing hours as (from, until, hours)."""
    spans: list[tuple[datetime, datetime, int]] = []
    for h in missing:
        if spans and spans[-1][1] == h:
            a, _, n = spans[-1]
            spans[-1] = (a, h + HOUR, n + 1)
        else:
            spans.append((h, h + HOUR, 1))
    return spans


def _backups(start: datetime, end: datetime) -> list[tuple[str, datetime, float]]:
    root = get_settings().backup_dir
    if not root or not root.is_dir():
        return []
    tz = start.tzinfo
    found = []
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        m = re.match(r"(\d{4}-\d{2}-\d{2})_(\d{2})(\d{2})", d.name)  # vms.ps1 names: 2026-11-01_0200_monthly
        made = (
            datetime.fromisoformat(f"{m[1]}T{m[2]}:{m[3]}").replace(tzinfo=tz)
            if m
            else datetime.fromtimestamp(d.stat().st_mtime, tz)
        )
        if start <= made < end:
            size = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
            found.append((d.name, made, round(size / MB, 1)))
    return found


def maintenance_report(db: Session, month: str) -> bytes:
    start, end, label = period(month)
    now = clock.now()
    until = min(end, now)
    checks = list(
        db.scalars(select(HealthCheck).where(HealthCheck.checked_at >= start, HealthCheck.checked_at < end)
                   .order_by(HealthCheck.checked_at))
    )  # fmt: skip
    first_ever = db.scalar(select(func.min(HealthCheck.checked_at)))
    watched_from = max(start, first_ever) if first_ever else None
    slots = _hours(watched_from, until) if watched_from else []
    seen = {c.checked_at for c in checks}
    missing = [h for h in slots if h not in seen]
    errors = list(
        db.scalars(select(ServerError).where(ServerError.occurred_at >= start, ServerError.occurred_at < end)
                   .order_by(ServerError.occurred_at).limit(ROW_LIMIT))
    )  # fmt: skip
    backups = _backups(start, end)
    kiosks = list(db.scalars(select(KioskDevice).order_by(KioskDevice.name)))
    visits = db.scalar(select(func.count()).where(VisitRequest.created_at >= start, VisitRequest.created_at < end))
    checkins = db.scalar(select(func.count()).where(Attendance.checked_in_at >= start, Attendance.checked_in_at < end))
    low = min(checks, key=lambda c: c.disk_free_bytes, default=None)
    last = checks[-1] if checks else None
    summary: list[tuple[str, object]] = [
        ("Periode", label),
        ("Dibuat", now),
        ("Versi aplikasi", last.app_version if last else get_settings().version_file.read_text().strip()),
        ("Revisi skema database", last.schema_revision if last else None),
        ("Pemantauan sejak", watched_from),
        ("Ketersediaan layanan", f"{100 * (len(slots) - len(missing)) / len(slots):.2f}%" if slots else "belum ada"),
        ("Jam terpantau", len(slots)),
        ("Jam tidak tersedia", len(missing)),
        ("Error server (5xx)", len(errors)),
        ("Backup dalam periode", len(backups)),
        ("Ukuran database awal (MB)", round(checks[0].database_bytes / MB, 1) if checks else None),
        ("Ukuran database akhir (MB)", round(checks[-1].database_bytes / MB, 1) if checks else None),
        ("Ruang disk tersisa terendah (GB)", round(low.disk_free_bytes / GB, 1) if low else None),
        ("Ruang disk tersisa terendah (%)", f"{100 * low.disk_free_bytes / low.disk_total_bytes:.1f}%" if low else ""),
        ("Kiosk terdaftar / aktif", f"{len(kiosks)} / {sum(k.active for k in kiosks)}"),
        ("Kunjungan terdaftar", visits),
        ("Check-in", checkins),
    ]  # fmt: skip
    daily: dict[date, list[HealthCheck]] = {}
    for c in checks:
        daily.setdefault(_local(c.checked_at).date(), []).append(c)  # pyright: ignore[reportOptionalMemberAccess]
    return _xlsx(
        [
            Sheet("Ringkasan", ["Item", "Nilai"], [36, 40], summary),
            Sheet("Gangguan layanan", ["Mulai", "Selesai", "Durasi (jam)", "Penyebab", "Tindakan"],
                  [20, 20, 14, 50, 50], _downtime(missing)),
            Sheet("Pemeriksaan harian",
                  ["Tanggal", "Pemeriksaan (dari 24)", "Database (MB)", "Disk tersisa (GB)", "Kiosk aktif (maks)"],
                  [14, 22, 16, 18, 18],
                  [(d.strftime("%d-%m-%Y"), len(cs), round(max(c.database_bytes for c in cs) / MB, 1),
                    round(min(c.disk_free_bytes for c in cs) / GB, 1), max(c.kiosks_active for c in cs))
                   for d, cs in daily.items()]),
            Sheet("Backup", ["Folder", "Waktu", "Ukuran (MB)"], [34, 20, 14], backups),
            Sheet("Kiosk", ["Nama", "Aktif", "Terakhir terhubung"], [30, 10, 20],
                  [(k.name, "Ya" if k.active else "Tidak", k.last_seen_at) for k in kiosks]),
            Sheet("Pemeliharaan korektif",
                  ["Waktu", "Request ID", "Metode", "Path", "Status", "Jenis error", "Pesan", "Penyebab", "Tindakan",
                   "Status penyelesaian"],
                  [20, 34, 9, 40, 8, 24, 60, 40, 40, 20],
                  [(e.occurred_at, e.request_id, e.method, e.path, e.status_code, e.error_type, e.message)
                   for e in errors]),
        ]
    )  # fmt: skip


def security_report(db: Session, month: str) -> bytes:
    start, end, label = period(month)
    in_period = (AuditEvent.occurred_at >= start, AuditEvent.occurred_at < end)
    counts = dict(
        db.execute(select(AuditEvent.action, func.count()).where(*in_period).group_by(AuditEvent.action)).all()
    )
    failed: dict[tuple[str, str], list[datetime]] = {}
    for detail, ip, at in db.execute(
        select(AuditEvent.detail, AuditEvent.ip, AuditEvent.occurred_at)
        .where(*in_period, AuditEvent.action == "LOGIN_FAILED").order_by(AuditEvent.occurred_at)
    ):  # fmt: skip
        failed.setdefault((str((detail or {}).get("username", "")), ip or ""), []).append(at)
    account_changes = (AuditEvent.entity_type.in_(("user", "role"))) & AuditEvent.action.in_(
        ("CREATE", "UPDATE", "DELETE")
    )
    events = list(
        db.scalars(select(AuditEvent).where(*in_period, or_(AuditEvent.action.in_(SENSITIVE), account_changes))
                   .order_by(AuditEvent.occurred_at).limit(ROW_LIMIT))
    )  # fmt: skip
    users = db.execute(select(AppUser, Role.name).join(Role, Role.id == AppUser.role_id).order_by(AppUser.username))
    failed_by_user: dict[str, int] = {}
    for (username, _), times in failed.items():
        failed_by_user[username.lower()] = failed_by_user.get(username.lower(), 0) + len(times)
    access = [("Kiosk", k.name, k.active, None, k.last_seen_at, k.created_at)
              for k in db.scalars(select(KioskDevice).order_by(KioskDevice.name))]  # fmt: skip
    access += [("API key", a.name, a.active, a.allowed_ips or "semua", a.last_seen_at, a.created_at)
               for a in db.scalars(select(ApiKey).order_by(ApiKey.name))]  # fmt: skip
    summary: list[tuple[str, object]] = [
        ("Periode", label),
        ("Dibuat", clock.now()),
        ("Login berhasil", counts.get("LOGIN", 0)),
        ("Login gagal", counts.get("LOGIN_FAILED", 0)),
        ("Username berbeda pada login gagal", len({u for u, _ in failed})),
        ("Alamat IP berbeda pada login gagal", len({ip for _, ip in failed})),
        ("Ekspor data", counts.get("EXPORT", 0)),
        ("Melihat nomor identitas lengkap", counts.get("VIEW_ID", 0)),
        ("Melihat foto kartu identitas", counts.get("VIEW_ID_IMAGE", 0)),
        ("Penghapusan data", counts.get("DELETE", 0)),
        ("Perubahan akun dan role", db.scalar(select(func.count()).where(*in_period, account_changes))),
        ("Perubahan kiosk token dan API key",
         sum(counts.get(a, 0) for a in SENSITIVE if a.startswith(("KIOSK_", "API_KEY_")))),
        ("Pencarian pengunjung lama oleh kiosk", counts.get("KIOSK_RETURNING_LOOKUP", 0)),
        ("Pencarian Kartu Visitor gedung oleh kiosk", counts.get("KIOSK_BUILDING_LOOKUP", 0)),
    ]  # fmt: skip
    yes = {True: "Ya", False: "Tidak", None: None}
    return _xlsx(
        [
            Sheet("Ringkasan", ["Item", "Nilai"], [44, 30], summary),
            Sheet("Login gagal", ["Username", "IP", "Jumlah", "Pertama", "Terakhir"], [28, 18, 10, 20, 20],
                  sorted(((u, ip, len(t), t[0], t[-1]) for (u, ip), t in failed.items()),
                         key=lambda r: r[2], reverse=True)),
            Sheet("Aktivitas sensitif", ["Waktu", "Pengguna", "Aktivitas", "Keterangan", "IP"], [20, 26, 30, 80, 16],
                  [(e.occurred_at, e.actor_name, activity_label(e.action), s.summary, e.ip)
                   for e, s in zip(events, with_summaries(db, events), strict=True)]),
            Sheet("Akun pengguna",
                  ["Username", "Nama", "Role", "Aktif", "Login terakhir", "Kata sandi diganti",
                   "Login gagal (periode)"],
                  [22, 30, 24, 8, 20, 20, 20],
                  [(u.username, u.name, role, yes[u.active], u.last_login_at, u.password_changed_at,
                    failed_by_user.get(u.username.lower(), 0)) for u, role in users]),
            Sheet("Kiosk dan API key", ["Jenis", "Nama", "Aktif", "IP diizinkan", "Terakhir terhubung", "Dibuat"],
                  [10, 30, 8, 30, 20, 20], [(a, n, yes[act], ip, seen, made) for a, n, act, ip, seen, made in access]),
        ]
    )  # fmt: skip
