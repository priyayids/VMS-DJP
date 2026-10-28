from datetime import date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import Staff, current_staff
from app.core import clock
from app.core.db import get_db
from app.core.normalize import mask_id, normalize_ticket
from app.core.paging import Page, Paging, paging
from app.masters.models import EscortStaff, Floor, VisitPurpose
from app.rbac.deps import require
from app.users.models import AppUser
from app.visitors.models import Company, Visitor
from app.visits import desk, device_form
from app.visits.models import Attendance, VisitDevice, VisitRequest

router = APIRouter(tags=["visits"])


class Ref(BaseModel):
    id: int
    name: str


class VisitorBrief(BaseModel):
    id: int
    name: str
    id_type: str
    id_number_masked: str


class VisitRow(BaseModel):
    id: int
    ticket_code: str
    status: str
    start_date: date
    end_date: date
    visitor: VisitorBrief
    company: Ref | None
    purpose: Ref | None
    floor: Ref | None
    created_at: datetime
    decided_at: datetime | None


class DeviceOut(BaseModel):
    type: str
    brand: str
    purpose: str


class AttendanceOut(BaseModel):
    id: int
    checked_in_at: datetime
    checked_out_at: datetime | None
    escort: Ref | None


class VisitDetail(VisitRow):
    details: str
    document_number: str | None
    reject_reason: str | None
    decided_by: Ref | None
    escort: Ref | None
    seksi_pkl: Ref | None
    entry_mode: str | None
    devices: list[DeviceOut]
    attendance: list[AttendanceOut]
    open_attendance_id: int | None


class ReasonIn(BaseModel):
    reason: str = Field(max_length=500)

    @field_validator("reason")
    @classmethod
    def long_enough(cls, v: str) -> str:
        if len(v.strip()) < 3:
            raise ValueError("reason too short")
        return v.strip()


class EscortIn(BaseModel):
    escort_staff_id: int


def _ref(db: Session, model, ref_id: int | None) -> Ref | None:
    obj = db.get(model, ref_id) if ref_id else None
    return Ref(id=obj.id, name=obj.name) if obj else None


def visit_row(db: Session, v: VisitRequest) -> VisitRow:
    person = db.get_one(Visitor, v.visitor_id)
    return VisitRow(
        id=v.id,
        ticket_code=v.ticket_code,
        status=v.status,
        start_date=v.start_date,
        end_date=v.end_date,
        visitor=VisitorBrief(
            id=person.id, name=person.name, id_type=person.id_type, id_number_masked=mask_id(person.id_number)
        ),
        company=_ref(db, Company, v.company_id),
        purpose=_ref(db, VisitPurpose, v.purpose_id),
        floor=_ref(db, Floor, v.floor_id),
        created_at=v.created_at,
        decided_at=v.decided_at,
    )


def visit_detail(db: Session, v: VisitRequest) -> VisitDetail:
    db.flush()
    db.refresh(v)
    entries = db.query(Attendance).filter_by(visit_request_id=v.id).order_by(Attendance.checked_in_at).all()
    devices = db.query(VisitDevice).filter_by(visit_request_id=v.id).order_by(VisitDevice.id)
    return VisitDetail(
        **visit_row(db, v).model_dump(),
        details=v.details,
        document_number=v.document_number,
        reject_reason=v.reject_reason,
        decided_by=_ref(db, AppUser, v.decided_by),
        escort=_ref(db, EscortStaff, v.escort_staff_id),
        seksi_pkl=_ref(db, AppUser, v.seksi_pkl_user_id),
        entry_mode=v.entry_mode,
        devices=[DeviceOut.model_validate(d, from_attributes=True) for d in devices],
        attendance=[
            AttendanceOut(
                id=a.id,
                checked_in_at=a.checked_in_at,
                checked_out_at=a.checked_out_at,
                escort=_ref(db, EscortStaff, a.escort_staff_id),
            )
            for a in entries
        ],
        open_attendance_id=next((a.id for a in entries if a.checked_out_at is None), None),
    )


@router.get("/visits", dependencies=[Depends(current_staff)])
def list_visits(
    status: Literal["PENDING", "APPROVED", "REJECTED", "CANCELLED"] | None = None,
    date: date | None = None,
    q: str | None = None,
    page: Paging = Depends(paging),
    db: Session = Depends(get_db),
) -> Page[VisitRow]:
    stmt = (
        select(VisitRequest)
        .join(Visitor, Visitor.id == VisitRequest.visitor_id)
        .outerjoin(Company, Company.id == VisitRequest.company_id)
    )
    if status:
        stmt = stmt.where(VisitRequest.status == status)
    if date:
        stmt = stmt.where(VisitRequest.start_date <= date, VisitRequest.end_date >= date)
    if q and q.strip():
        term = q.strip()
        stmt = stmt.where(
            or_(
                VisitRequest.ticket_code == normalize_ticket(term),
                Visitor.name.ilike(f"%{term}%"),
                Company.name.ilike(f"%{term}%"),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    # The approval queue is worked oldest first; everything else newest first.
    order = VisitRequest.created_at.asc() if status == "PENDING" else VisitRequest.created_at.desc()
    rows = db.scalars(stmt.order_by(order, VisitRequest.id).limit(page.limit).offset(page.offset))
    return Page(items=[visit_row(db, v) for v in rows], total=total)


@router.get("/visits/by-ticket/{code}", dependencies=[Depends(current_staff)])
def by_ticket(code: str, db: Session = Depends(get_db)) -> VisitDetail:
    visit = db.query(VisitRequest).filter_by(ticket_code=normalize_ticket(code)).one_or_none()
    if visit is None:
        raise HTTPException(404, "ticket_not_found")
    return visit_detail(db, visit)


@router.get("/visits/{visit_id}", dependencies=[Depends(current_staff)])
def get_visit(visit_id: int, db: Session = Depends(get_db)) -> VisitDetail:
    visit = db.get(VisitRequest, visit_id)
    if visit is None:
        raise HTTPException(404, "not_found")
    return visit_detail(db, visit)


def _done(db: Session, visit: VisitRequest) -> VisitDetail:
    db.commit()
    return visit_detail(db, visit)


@router.post("/visits/{visit_id}/approve")
def approve(
    visit_id: int, staff: Staff = Depends(require("visit.approve")), db: Session = Depends(get_db)
) -> VisitDetail:
    return _done(db, desk.approve(db, staff, visit_id))


@router.post("/visits/{visit_id}/reject")
def reject(
    visit_id: int, body: ReasonIn, staff: Staff = Depends(require("visit.approve")), db: Session = Depends(get_db)
) -> VisitDetail:
    return _done(db, desk.reject(db, staff, visit_id, body.reason))


@router.post("/visits/{visit_id}/approve-checkin")
def approve_checkin(
    visit_id: int,
    body: EscortIn,
    staff: Staff = Depends(require("visit.approve", "visit.checkin")),
    db: Session = Depends(get_db),
) -> VisitDetail:
    return _done(db, desk.approve_and_check_in(db, staff, visit_id, body.escort_staff_id))


@router.post("/visits/{visit_id}/checkin")
def checkin(
    visit_id: int, body: EscortIn, staff: Staff = Depends(require("visit.checkin")), db: Session = Depends(get_db)
) -> VisitDetail:
    return _done(db, desk.check_in(db, staff, visit_id, body.escort_staff_id))


@router.post("/attendance/{attendance_id}/checkout")
def checkout(
    attendance_id: int, staff: Staff = Depends(require("visit.checkout")), db: Session = Depends(get_db)
) -> VisitDetail:
    return _done(db, desk.check_out(db, staff, attendance_id))


class AttendanceRow(BaseModel):
    id: int
    visit_id: int
    ticket_code: str
    visitor_name: str
    company: str | None
    checked_in_at: datetime
    checked_out_at: datetime | None
    escort: Ref | None


@router.get("/attendance", dependencies=[Depends(current_staff)])
def list_attendance(state: Literal["inside", "left_today"], db: Session = Depends(get_db)) -> list[AttendanceRow]:
    stmt = (
        select(Attendance, VisitRequest, Visitor, Company)
        .join(VisitRequest, VisitRequest.id == Attendance.visit_request_id)
        .join(Visitor, Visitor.id == VisitRequest.visitor_id)
        .outerjoin(Company, Company.id == VisitRequest.company_id)
    )
    if state == "inside":
        stmt = stmt.where(Attendance.checked_out_at.is_(None)).order_by(Attendance.checked_in_at)
    else:
        start = clock.start_of_day(clock.today())
        stmt = stmt.where(Attendance.checked_out_at >= start, Attendance.checked_out_at < start + timedelta(days=1))
        stmt = stmt.order_by(Attendance.checked_out_at.desc())
    return [
        AttendanceRow(
            id=a.id,
            visit_id=v.id,
            ticket_code=v.ticket_code,
            visitor_name=p.name,
            company=c.name if c else None,
            checked_in_at=a.checked_in_at,
            checked_out_at=a.checked_out_at,
            escort=_ref(db, EscortStaff, a.escort_staff_id),
        )
        for a, v, p, c in db.execute(stmt)
    ]


@router.get("/visits/{visit_id}/device-form.pdf")
def device_form_pdf(visit_id: int, staff: Staff = Depends(current_staff), db: Session = Depends(get_db)) -> Response:
    detail = get_visit(visit_id, db)
    if not detail.devices:
        raise HTTPException(404, "no_devices")
    visit = db.get(VisitRequest, visit_id)
    visitor = db.get(Visitor, visit.visitor_id) if visit else None
    if visitor is None:
        raise HTTPException(404, "not_found")
    # A signed declaration needs the full NIK; staff without the reveal permission get it masked, as everywhere else.
    if "visitor.view_id" in staff.permissions:
        id_number = visitor.id_number or "-"
        record(
            db,
            action="VIEW_ID",
            entity_type="visitor",
            entity_id=visitor.id,
            staff=staff,
            detail={"via": "device_form"},
        )
        db.commit()
    else:
        id_number = mask_id(visitor.id_number).replace("•", "*").replace("–", "-")
    pdf = device_form.render(
        name=detail.visitor.name,
        id_number=id_number,
        company=detail.company.name if detail.company else None,
        day=detail.start_date,
        devices=[(d.type, d.brand, d.purpose) for d in detail.devices],
        escort=detail.escort.name if detail.escort else None,
        seksi=detail.seksi_pkl.name if detail.seksi_pkl else None,
        status=detail.status,
    )
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="formulir-{detail.ticket_code}.pdf"'},
    )
