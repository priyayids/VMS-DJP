import io
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.audit.models import AuditEvent
from app.audit.service import record
from app.auth.deps import load_staff
from app.core import clock
from app.core.db import get_engine
from app.main import create_app
from app.ops import health
from app.ops.models import HealthCheck, ServerError
from app.ops.reports import maintenance_report, period, security_report
from tests.conftest import make_user

WIB = ZoneInfo("Asia/Jakarta")


def _sheets(content: bytes) -> dict[str, list[list]]:
    wb = load_workbook(io.BytesIO(content))
    return {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}


def _check(at: datetime, free_gb: int = 40) -> HealthCheck:
    return HealthCheck(checked_at=at, app_version="0.4.0", schema_revision="0015", database_bytes=300 * 1024**2,
                       disk_total_bytes=100 * 1024**3, disk_free_bytes=free_gb * 1024**3, kiosks_active=1)  # fmt: skip


def test_health_check_once_per_hour_and_purges_old_rows(db):
    db.add(_check(clock.now() - timedelta(days=400)))
    db.flush()
    assert health.check_now(db) is True
    assert health.check_now(db) is False  # this hour is recorded
    rows = list(db.scalars(select(HealthCheck)))
    assert len(rows) == 1 and rows[0].checked_at.minute == 0 and rows[0].database_bytes > 0


def test_server_error_is_stored_without_query_string():
    app = create_app()

    @app.get("/api/v1/boom")
    def boom():
        raise RuntimeError("first line\nSQL parameters with an ID number")

    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.get("/api/v1/boom", params={"q": "3171010808970008"}, headers={"X-Request-ID": "trace-1"})
        assert r.status_code == 500
        with Session(get_engine()) as s:
            e = s.scalars(select(ServerError).where(ServerError.request_id == "trace-1")).one()
            assert (e.path, e.status_code, e.error_type) == ("/api/v1/boom", 500, "RuntimeError")
            assert e.message == "first line"  # later lines (SQL parameters) are never stored
    finally:
        with Session(get_engine()) as s:
            s.execute(delete(ServerError).where(ServerError.request_id == "trace-1"))
            s.commit()


def test_period_rejects_bad_months():
    start, end, label = period("2026-12")
    assert (start.isoformat(), end.isoformat(), label) == (
        "2026-12-01T00:00:00+07:00",
        "2027-01-01T00:00:00+07:00",
        "Desember 2026",
    )
    with pytest.raises(ValueError):
        period("2026-13")


def test_maintenance_report_availability_downtime_and_errors(db):
    day = datetime(2026, 10, 5, tzinfo=WIB)
    hours = [day + timedelta(hours=h) for h in range(24) if h not in (3, 4, 5)]  # 03:00-06:00 down
    db.add_all([_check(h, free_gb=40 if h.hour != 12 else 25) for h in hours])
    db.add(ServerError(occurred_at=day + timedelta(hours=7), request_id="r1", method="POST", path="/api/v1/kiosk/x",
                       status_code=503, error_type="HTTP 503", message=None))  # fmt: skip
    db.flush()
    sheets = _sheets(maintenance_report(db, "2026-10"))
    summary = dict(sheets["Ringkasan"][1:])
    # monitored from the first check to the end of October: 27 days x 24 h, 3 missing on the 5th, then nothing
    assert summary["Jam tidak tersedia"] == summary["Jam terpantau"] - 21
    assert summary["Error server (5xx)"] == 1 and summary["Ruang disk tersisa terendah (GB)"] == 25
    assert sheets["Gangguan layanan"][1][:3] == [datetime(2026, 10, 5, 3), datetime(2026, 10, 5, 6), 3]
    assert sheets["Pemeriksaan harian"][1][:2] == ["05-10-2026", 21]
    assert sheets["Pemeliharaan korektif"][1][1:6] == ["r1", "POST", "/api/v1/kiosk/x", 503, "HTTP 503"]


def test_security_report_groups_failed_logins_and_lists_sensitive_actions(db):
    admin = make_user(db)
    staff = load_staff(db, admin)
    at = datetime(2026, 10, 9, 10, tzinfo=WIB)
    for _ in range(3):
        db.add(AuditEvent(occurred_at=at, actor_name="ghost", action="LOGIN_FAILED", entity_type="user", ip="10.0.0.9",
                          detail={"username": "admin"}))  # fmt: skip
    db.add(AuditEvent(occurred_at=at, actor_name=admin.name, actor_user_id=admin.id, action="EXPORT",
                      entity_type="report", ip="10.0.0.2", detail={"rows": 4}))  # fmt: skip
    db.add(AuditEvent(occurred_at=at, actor_name="kiosk", action="KIOSK_RETURNING_LOOKUP", entity_type="visitor"))
    record(db, action="LOGIN", entity_type="user", entity_id=admin.id, staff=staff)  # today: outside October
    db.flush()
    sheets = _sheets(security_report(db, "2026-10"))
    summary = dict(sheets["Ringkasan"][1:])
    assert summary["Login gagal"] == 3 and summary["Login berhasil"] == 0 and summary["Ekspor data"] == 1
    assert summary["Pencarian pengunjung lama oleh kiosk"] == 1
    assert sheets["Login gagal"][1][:3] == ["admin", "10.0.0.9", 3]
    assert [r[2] for r in sheets["Aktivitas sensitif"][1:]] == ["Ekspor data"]  # kiosk lookups are only counted
    assert admin.username in [r[0] for r in sheets["Akun pengguna"][1:]]


def test_report_commands_write_files(db, tmp_path, monkeypatch):
    from app import cli

    out = tmp_path / "pm.xlsx"
    assert cli.main(["maintenance-report", "--month", "2026-10", "--out", str(out)]) == 0
    assert "Ringkasan" in _sheets(out.read_bytes())
    assert cli.main(["security-report", "--month", "2026-1", "--out", str(out)]) == 1
