import io
from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Response
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font
from pydantic import BaseModel
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import Staff, current_staff
from app.core import clock
from app.core.config import get_settings
from app.core.db import get_db
from app.core.normalize import mask_id, normalize_ticket
from app.core.paging import Page, Paging, paging
from app.masters.models import EscortStaff, Floor, VisitPurpose
from app.rbac.deps import require
from app.visitors.models import Company, Visitor
from app.visits.models import Attendance, VisitDevice, VisitRequest
from app.visits.router import VisitRow, visit_row

router = APIRouter(tags=["reports"])
Status = Literal["PENDING", "APPROVED", "REJECTED", "CANCELLED"]
EXPORT_LIMIT = 50_000


class Dashboard(BaseModel):
    pending: int
    inside: int
    expected_today: int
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
        expected_today=db.query(VisitRequest)
        .filter(VisitRequest.status == "APPROVED", VisitRequest.start_date <= today, VisitRequest.end_date >= today)
        .count(),
        month_visits=sum(1 for d in checkins if (d.year, d.month) == (today.year, today.month)),
        last7=[
            {"date": (d := first_day + timedelta(days=i)).isoformat(), "count": checkins.count(d)} for i in range(7)
        ],
        pending_list=[visit_row(db, v) for v in pending],
    )


class ReportRow(BaseModel):
    id: int
    ticket_code: str
    start_date: date
    end_date: date
    status: str
    visitor_name: str
    visitor_id_masked: str
    company: str | None
    purpose: str | None
    floor: str | None
    escort: str | None
    first_check_in: datetime | None
    last_check_out: datetime | None
    device_count: int


def _report_query(from_: date | None, to: date | None, status: str | None, q: str | None) -> Select:
    first_in = select(func.min(Attendance.checked_in_at)).where(Attendance.visit_request_id == VisitRequest.id)
    last_out = select(func.max(Attendance.checked_out_at)).where(Attendance.visit_request_id == VisitRequest.id)
    devices = select(func.count()).select_from(VisitDevice).where(VisitDevice.visit_request_id == VisitRequest.id)
    stmt = (
        select(
            VisitRequest,
            Visitor.name,
            Visitor.id_number,
            Company.name,
            VisitPurpose.name,
            Floor.name,
            EscortStaff.name,
            first_in.scalar_subquery(),
            last_out.scalar_subquery(),
            devices.scalar_subquery(),
        )
        .join(Visitor, Visitor.id == VisitRequest.visitor_id)
        .outerjoin(Company, Company.id == VisitRequest.company_id)
        .outerjoin(VisitPurpose, VisitPurpose.id == VisitRequest.purpose_id)
        .outerjoin(Floor, Floor.id == VisitRequest.floor_id)
        .outerjoin(EscortStaff, EscortStaff.id == VisitRequest.escort_staff_id)
    )
    if from_:
        stmt = stmt.where(VisitRequest.start_date >= from_)
    if to:
        stmt = stmt.where(VisitRequest.start_date <= to)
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
    return stmt.order_by(VisitRequest.start_date.desc(), VisitRequest.id.desc())


def _row(r) -> ReportRow:
    v, name, number, company, purpose, floor, escort, first_in, last_out, devices = r
    return ReportRow(
        id=v.id,
        ticket_code=v.ticket_code,
        start_date=v.start_date,
        end_date=v.end_date,
        status=v.status,
        visitor_name=name,
        visitor_id_masked=mask_id(number),
        company=company,
        purpose=purpose,
        floor=floor,
        escort=escort,
        first_check_in=first_in,
        last_check_out=last_out,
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
) -> Page[ReportRow]:
    stmt = _report_query(from_, to, status, q)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    return Page(items=[_row(r) for r in db.execute(stmt.limit(page.limit).offset(page.offset))], total=total)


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
    staff: Staff = Depends(require("report.export")),
    db: Session = Depends(get_db),
) -> Response:
    tz = ZoneInfo(get_settings().timezone)
    local = lambda t: t.astimezone(tz).replace(tzinfo=None) if t else None  # noqa: E731  Excel has no time zones
    rows = [_row(r) for r in db.execute(_report_query(from_, to, status, q).limit(EXPORT_LIMIT))]
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Kunjungan")
    ws.freeze_panes = "A2"
    for col, width in zip("ABCDEFGHIJKLM", (14, 12, 12, 11, 28, 22, 28, 22, 20, 20, 18, 18, 10), strict=True):
        ws.column_dimensions[col].width = width
    header = ["Tiket", "Mulai", "Selesai", "Status", "Nama", "No. Identitas", "Instansi", "Keperluan", "Lantai",
              "Pendamping", "Check-in pertama", "Check-out terakhir", "Jumlah perangkat"]  # fmt: skip
    bold = []
    for title in header:
        cell = WriteOnlyCell(ws, title)
        cell.font = Font(bold=True)
        bold.append(cell)
    ws.append(bold)
    for r in rows:
        ws.append(
            [
                _cell(c)
                for c in (
                    r.ticket_code,
                    r.start_date,
                    r.end_date,
                    r.status,
                    r.visitor_name,
                    r.visitor_id_masked,
                    r.company or "",
                    r.purpose or "",
                    r.floor or "",
                    r.escort or "",
                    local(r.first_check_in),
                    local(r.last_check_out),
                    r.device_count,
                )
            ]
        )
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
