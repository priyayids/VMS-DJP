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
from app.documents import storage
from app.integration.models import ApiKey
from app.masters.models import Floor, SeksiStaff, VisitPurpose
from app.ocr.router import Returning, ReturningIn, returning_by_number
from app.rbac.deps import require
from app.users.models import AppUser
from app.visitors.id_types import clean_number, id_type_name
from app.visitors.models import Company, Visitor, VisitorDocument
from app.visits import desk, device_form
from app.visits.models import Attendance, VisitDevice, VisitRequest
from app.visits.service import FACE_PHOTO_BYTES, ID_CARD_BYTES, InviteIn, upload_visit

router = APIRouter(tags=["visits"])


class Ref(BaseModel):
    id: int
    name: str


class VisitorBrief(BaseModel):
    id: int
    name: str
    id_type_id: int
    id_type_name: str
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
    presence: Literal["NONE", "IN", "OUT"]  # never checked in / inside now / checked in before and left
    device_count: int  # > 0: the visit has a Data Center device form (PDF)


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
    escort: Ref | None  # old visits: a Master Data entry (the desk preselects it at check-in)
    escort_person: Ref | None  # kiosk since 2026-11: the pendamping from visitor data
    registered_by: Ref | None  # the employee who registered the guest in the admin (entry_mode STAFF)
    api_key: Ref | None  # the other system that sent it (entry_mode API)
    seksi_pkl: Ref | None  # Seksi PERKASA: the Master Data entry, or the user account on old visits
    entry_mode: str | None
    card_captured: bool  # an ID card image was taken for this visit (False: the one on file was reused)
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
    outs = [out for (out,) in db.query(Attendance.checked_out_at).filter_by(visit_request_id=v.id)]
    presence = "IN" if None in outs else "OUT" if outs else "NONE"
    return VisitRow(
        id=v.id,
        ticket_code=v.ticket_code,
        status=v.status,
        start_date=v.start_date,
        end_date=v.end_date,
        visitor=VisitorBrief(
            id=person.id,
            name=person.name,
            id_type_id=person.id_type_id,
            id_type_name=id_type_name(db, person.id_type_id),
            id_number_masked=mask_id(person.id_number),
        ),
        company=_ref(db, Company, v.company_id),
        purpose=_ref(db, VisitPurpose, v.purpose_id),
        floor=_ref(db, Floor, v.floor_id),
        created_at=v.created_at,
        decided_at=v.decided_at,
        presence=presence,
        device_count=db.query(VisitDevice).filter_by(visit_request_id=v.id).count(),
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
        decided_by=_ref(db, AppUser, v.decided_by_user_id),
        escort=_ref(db, SeksiStaff, v.legacy_escort_staff_id),
        escort_person=_ref(db, Visitor, v.escort_visitor_id),
        seksi_pkl=_ref(db, SeksiStaff, v.seksi_staff_id) or _ref(db, AppUser, v.legacy_seksi_user_id),
        registered_by=_ref(db, AppUser, v.registered_by_user_id),
        api_key=_ref(db, ApiKey, v.api_key_id),
        entry_mode=v.entry_mode,
        card_captured=db.query(VisitorDocument.id).filter_by(visit_request_id=v.id, document_type="ID_CARD").first()
        is not None,
        devices=[DeviceOut(type=d.device_type, brand=d.device_brand, purpose=d.purpose) for d in devices],
        attendance=[
            AttendanceOut(
                id=a.id,
                checked_in_at=a.checked_in_at,
                checked_out_at=a.checked_out_at,
                escort=_ref(db, SeksiStaff, a.seksi_staff_id),
            )
            for a in entries
        ],
        open_attendance_id=next((a.id for a in entries if a.checked_out_at is None), None),
    )


@router.get("/visits", dependencies=[Depends(current_staff)])
def list_visits(
    status: Literal["PENDING", "APPROVED", "REJECTED", "CANCELLED"] | None = None,
    date: date | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    presence: Literal["NONE", "IN", "OUT"] | None = None,  # same meaning as VisitRow.presence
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
    if date_from:  # a visit shows when its dates overlap the range
        stmt = stmt.where(VisitRequest.end_date >= date_from)
    if date_to:
        stmt = stmt.where(VisitRequest.start_date <= date_to)
    if presence:
        ever = select(Attendance.id).where(Attendance.visit_request_id == VisitRequest.id)
        inside = ever.where(Attendance.checked_out_at.is_(None)).exists()
        stmt = stmt.where({"NONE": ~ever.exists(), "IN": inside, "OUT": ever.exists() & ~inside}[presence])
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


class InviteOut(BaseModel):
    id: int
    ticket_code: str


@router.post("/visits/invite", status_code=201)
def invite(body: InviteIn, staff: Staff = Depends(require("visit.invite")), db: Session = Depends(get_db)) -> InviteOut:
    """An employee registers their guest (ID card and face photo uploaded as files). PENDING, like a kiosk visit."""
    card = storage.decode_jpeg(body.id_card, ID_CARD_BYTES)
    face = storage.decode_jpeg(body.face_photo, FACE_PHOTO_BYTES) if body.face_photo else None
    visit = upload_visit(db, body, card, face, staff=staff)
    db.commit()
    return InviteOut(id=visit.id, ticket_code=visit.ticket_code)


@router.post("/visits/invite/lookup")
def invite_lookup(
    body: ReturningIn, staff: Staff = Depends(require("visit.invite")), db: Session = Depends(get_db)
) -> Returning | None:
    """A returning guest's stored details from their ID number, as on the kiosk; audited."""
    code, number = clean_number(db, body.id_type_id, body.id_number)
    found = returning_by_number(db, staff, code, number, via="staff")
    db.commit()  # the audit row
    return found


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
            escort=_ref(db, SeksiStaff, a.seksi_staff_id),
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
        escort=escort.name if (escort := detail.escort_person or detail.escort) else None,
        seksi=detail.seksi_pkl.name if detail.seksi_pkl else None,
        status=detail.status,
    )
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="formulir-{detail.ticket_code}.pdf"'},
    )
