import io
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from openpyxl import Workbook
from openpyxl.cell import Cell, WriteOnlyCell
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from pydantic import BaseModel
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.audit.service import record
from app.auth.deps import Staff, current_staff
from app.core import clock
from app.core.config import get_settings
from app.core.db import get_db
from app.core.normalize import mask_id, normalize_ticket
from app.core.paging import Page, Paging, paging
from app.masters.models import Floor, SeksiStaff, VisitPurpose
from app.rbac.deps import require
from app.visitors.models import Company, Visitor
from app.visits.models import Attendance, VisitDevice, VisitRequest
from app.visits.router import VisitRow, visit_row

router = APIRouter(tags=["reports"])
Status = Literal["PENDING", "APPROVED", "REJECTED", "CANCELLED"]
EXPORT_LIMIT = 50_000
LEFT = Alignment(horizontal="left")


class Dashboard(BaseModel):
    pending: int
    inside: int
    visitors_today: int
    month_visits: int
    last7: list[dict[str, str | int]]
    pending_list: list[VisitRow]


@router.get("/dashboard", dependencies=[Depends(current_staff)])
def dashboard(db: Session = Depends(get_db)) -> Dashboard:
    today, tz = clock.today(), ZoneInfo(get_settings().timezone)
    first_day = today - timedelta(days=6)
    since = min(clock.start_of_day(first_day), clock.start_of_day(today.replace(day=1)))
    checkins = [
        t.astimezone(tz).date() for (t,) in db.query(Attendance.checked_in_at).filter(Attendance.checked_in_at >= since)
    ]
    pending = db.query(VisitRequest).filter_by(status="PENDING").order_by(VisitRequest.created_at).limit(8).all()
    return Dashboard(
        pending=db.query(VisitRequest).filter_by(status="PENDING").count(),
        inside=db.query(Attendance).filter(Attendance.checked_out_at.is_(None)).count(),
        # Distinct visits across the three tabs of Kunjungan Hari Ini: expected, inside now, checked out today.
        visitors_today=db.query(VisitRequest)
        .filter(
            or_(
                and_(
                    VisitRequest.status == "APPROVED", VisitRequest.start_date <= today, VisitRequest.end_date >= today
                ),
                select(Attendance.id)
                .where(
                    Attendance.visit_request_id == VisitRequest.id,
                    or_(Attendance.checked_out_at.is_(None), Attendance.checked_out_at >= clock.start_of_day(today)),
                )
                .exists(),
            )
        )
        .count(),
        month_visits=sum(1 for d in checkins if (d.year, d.month) == (today.year, today.month)),
        last7=[
            {"date": (d := first_day + timedelta(days=i)).isoformat(), "count": checkins.count(d)} for i in range(7)
        ],
        pending_list=[visit_row(db, v) for v in pending],
    )


class ReportRow(BaseModel):
    """One check-in (entry) of a visit, like the legacy report; a visit that never checked in is one row without
    times. A visitor who enters twice, or on each day of a multi-day visit, gets a row per entry (entry_no/entry_count).
    """

    id: str  # visit id + attendance id: unique per row
    visit_id: int
    ticket_code: str
    start_date: date
    end_date: date
    status: str
    visitor_name: str
    visitor_id_masked: str
    company: str | None
    purpose: str | None
    details: str | None
    floor: str | None
    escort: str | None  # the escort of this entry
    check_in: datetime | None
    check_out: datetime | None
    entry_no: int  # 0 = never checked in
    entry_count: int
    device_count: int


class ReportPage(Page[ReportRow]):
    """One page of rows; the summary covers every row matching the filters, not just this page."""

    visits: int
    people: int
    avg_minutes: int  # entries with both a check-in and a check-out


def _report_query(from_: date | None, to: date | None, status: str | None, q: str | None) -> Select:
    entry = aliased(Attendance)
    earlier = aliased(Attendance)
    entry_escort, visit_escort = aliased(SeksiStaff), aliased(SeksiStaff)
    escort_person = aliased(Visitor)  # the kiosk's pendamping (visitor data), for visits without a desk escort
    devices = select(func.count()).select_from(VisitDevice).where(VisitDevice.visit_request_id == VisitRequest.id)
    # Counted over all of the visit's entries, so a date filter never renumbers them (2/3 stays 2/3).
    entry_no = select(func.count()).where(
        earlier.visit_request_id == VisitRequest.id, earlier.checked_in_at <= entry.checked_in_at
    )
    entry_count = select(func.count()).where(earlier.visit_request_id == VisitRequest.id)
    tz = get_settings().timezone
    day = func.coalesce(func.date(func.timezone(tz, entry.checked_in_at)), VisitRequest.start_date)
    stmt = (
        select(
            VisitRequest,
            Visitor.name,
            Visitor.id_number,
            Company.name,
            VisitPurpose.name,
            Floor.name,
            func.coalesce(entry_escort.name, visit_escort.name, escort_person.name),
            entry.id.label("attendance_id"),
            entry.checked_in_at.label("check_in"),
            entry.checked_out_at.label("check_out"),
            entry_no.scalar_subquery(),
            entry_count.scalar_subquery(),
            devices.scalar_subquery(),
        )
        .join(Visitor, Visitor.id == VisitRequest.visitor_id)
        .outerjoin(entry, entry.visit_request_id == VisitRequest.id)
        .outerjoin(Company, Company.id == VisitRequest.company_id)
        .outerjoin(VisitPurpose, VisitPurpose.id == VisitRequest.purpose_id)
        .outerjoin(Floor, Floor.id == VisitRequest.floor_id)
        .outerjoin(entry_escort, entry_escort.id == entry.seksi_staff_id)
        .outerjoin(visit_escort, visit_escort.id == VisitRequest.legacy_escort_staff_id)
        .outerjoin(escort_person, escort_person.id == VisitRequest.escort_visitor_id)
    )
    if from_:
        stmt = stmt.where(day >= from_)  # the day of the entry; the visit date when it never checked in
    if to:
        stmt = stmt.where(day <= to)
    if status:
        stmt = stmt.where(VisitRequest.status == status)
    if q and q.strip():
        term = q.strip()
        stmt = stmt.where(
            or_(
                VisitRequest.ticket_code == normalize_ticket(term),
                Visitor.name.ilike(f"%{term}%"),
                Company.name.ilike(f"%{term}%"),
            )
        )
    newest = func.coalesce(entry.checked_in_at, VisitRequest.created_at)
    return stmt.order_by(newest.desc(), VisitRequest.id.desc(), entry.id.desc())


def _row(r) -> ReportRow:
    v, name, number, company, purpose, floor, escort, attendance_id, check_in, check_out, no, count, devices = r
    return ReportRow(
        id=f"{v.id}-{attendance_id or 0}",
        visit_id=v.id,
        ticket_code=v.ticket_code,
        start_date=v.start_date,
        end_date=v.end_date,
        status=v.status,
        visitor_name=name,
        visitor_id_masked=mask_id(number),
        company=company,
        purpose=purpose,
        details=v.details,
        floor=floor,
        escort=escort,
        check_in=check_in,
        check_out=check_out,
        entry_no=no if check_in else 0,
        entry_count=count or 0,
        device_count=devices or 0,
    )


@router.get("/reports/visits", dependencies=[Depends(require("report.export"))])
def report(
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    status: Status | None = None,
    q: str | None = None,
    page: Paging = Depends(paging),
    db: Session = Depends(get_db),
) -> ReportPage:
    stmt = _report_query(from_, to, status, q)
    s = stmt.subquery()
    total, visits, people, avg = db.execute(
        select(
            func.count(),
            func.count(func.distinct(s.c.id)),
            func.count(func.distinct(s.c.visitor_id)),
            func.avg(func.extract("epoch", s.c.check_out - s.c.check_in)),
        )
    ).one()
    return ReportPage(
        items=[_row(r) for r in db.execute(stmt.limit(page.limit).offset(page.offset))],
        total=total,
        visits=visits,
        people=people,
        avg_minutes=round(avg / 60) if avg else 0,
    )


STATUS_LABEL = {"PENDING": "Menunggu", "APPROVED": "Disetujui", "REJECTED": "Ditolak", "CANCELLED": "Dibatalkan"}
DATETIME = "dd-mm-yyyy hh:mm:ss"  # as the legacy report


def _local(t: datetime | None) -> datetime | None:
    return t.astimezone(ZoneInfo(get_settings().timezone)).replace(tzinfo=None) if t else None  # Excel has no zones


# key: header, Excel width, value, number format. Same keys, headers and order as the Laporan table (Report.tsx);
# the export writes exactly the columns visible there.
COLUMNS: dict[str, tuple[str, int, Callable[[ReportRow], object], str | None]] = {
    "ticket": ("Tiket", 12, lambda r: r.ticket_code, None),
    "in": ("Check-in", 20, lambda r: _local(r.check_in), DATETIME),
    "out": ("Check-out", 20, lambda r: _local(r.check_out), DATETIME),
    "entry": ("Masuk ke-", 10, lambda r: f"{r.entry_no}/{r.entry_count}" if r.entry_no else None, None),
    "duration": (
        "Durasi (menit)",
        14,
        lambda r: round((r.check_out - r.check_in).total_seconds() / 60) if r.check_in and r.check_out else None,
        None,
    ),
    "id_number": ("No. identitas", 22, lambda r: r.visitor_id_masked, None),  # always masked
    "name": ("Nama", 28, lambda r: r.visitor_name, None),
    "company": ("Instansi", 28, lambda r: r.company, None),
    "escort": ("Pendamping", 22, lambda r: r.escort, None),
    "purpose": ("Keperluan", 28, lambda r: r.purpose, None),
    "details": ("Detail", 36, lambda r: r.details, None),
    "floor": ("Lantai", 20, lambda r: r.floor, None),
    "devices": ("Jumlah perangkat", 10, lambda r: r.device_count, None),
    "status": ("Status", 12, lambda r: STATUS_LABEL.get(r.status, r.status), None),
}
DEFAULT_COLUMNS = ["in", "out", "entry", "id_number", "name", "company", "escort", "purpose", "details"]  # legacy


def _cell(value: object) -> object:
    """Spreadsheet formula injection: names and companies are typed on a public kiosk."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


@router.get("/reports/visits.xlsx")
def report_xlsx(
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    status: Status | None = None,
    q: str | None = None,
    cols: str | None = Query(None, description="visible column keys in order, comma-separated; default: legacy set"),
    staff: Staff = Depends(require("report.export")),
    db: Session = Depends(get_db),
) -> Response:
    keys = [k for k in (cols or "").split(",") if k] or DEFAULT_COLUMNS
    if unknown := [k for k in keys if k not in COLUMNS]:
        raise HTTPException(422, f"unknown_columns: {','.join(unknown)}")
    rows = [_row(r) for r in db.execute(_report_query(from_, to, status, q).limit(EXPORT_LIMIT))]
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Kunjungan")
    ws.freeze_panes = "B2"  # header row and the No. column stay in view
    widths = [6] + [COLUMNS[k][1] for k in keys]
    for i, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width

    def cell(value: object, fmt: str | None = None, bold: bool = False) -> Cell:
        c = WriteOnlyCell(ws, _cell(value))  # pyright: ignore[reportArgumentType]  # values are str/int/datetime/None
        c.alignment = LEFT  # every column left-aligned, as the legacy report and the Laporan table
        if fmt:
            c.number_format = fmt
        if bold:
            c.font = Font(bold=True)
        return c

    ws.append([cell("No.", bold=True)] + [cell(COLUMNS[k][0], bold=True) for k in keys])
    for n, r in enumerate(rows, start=1):
        ws.append([cell(n)] + [cell(COLUMNS[k][2](r), COLUMNS[k][3]) for k in keys])
    record(
        db,
        action="EXPORT",
        entity_type="report",
        entity_id=None,
        staff=staff,
        detail={
            "from": str(from_) if from_ else None,
            "to": str(to) if to else None,
            "status": status,
            "q": q,
            "rows": len(rows),
            "columns": keys,  # audit: which fields left the system
        },
    )
    db.commit()
    name = f"laporan-kunjungan-{from_ or 'awal'}-{to or clock.today()}.xlsx"
    out = io.BytesIO()
    wb.save(out)  # ID numbers stay masked in every export
    return Response(
        out.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
