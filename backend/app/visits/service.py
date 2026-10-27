import secrets
from datetime import date

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import Kiosk
from app.core import clock
from app.masters.models import EscortStaff, Floor, MasterItem, VisitPurpose
from app.users.queries import seksi_pkl_options
from app.visitors import validation
from app.visitors.models import Visitor
from app.visitors.router import IdType, resolve_company
from app.visits.models import VisitDevice, VisitRequest

TICKET_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L: tickets are read aloud and typed


def _random_code() -> str:
    return "".join(secrets.choice(TICKET_ALPHABET) for _ in range(8))


def new_ticket(db: Session) -> str:
    for _ in range(5):
        code = _random_code()
        if not db.query(VisitRequest.id).filter_by(ticket_code=code).first():
            return code
    raise RuntimeError("could not generate a unique ticket code")


def _required(v: str) -> str:
    v = " ".join(v.split())
    if not v:
        raise ValueError("required")
    return v


class DeviceIn(BaseModel):
    type: str = Field(max_length=100)
    brand: str = Field(max_length=100)
    purpose: str = Field(max_length=255)

    _req = field_validator("type", "brand", "purpose")(lambda cls, v: _required(v))


class RegisterIn(BaseModel):
    id_type: IdType
    id_number: str
    name: str
    phone: str
    email: str
    company: str = Field(max_length=255)
    purpose_id: int
    floor_id: int
    start_date: date
    end_date: date
    details: str = Field(max_length=1000)
    document_number: str | None = Field(default=None, max_length=100)
    devices: list[DeviceIn] | None = Field(default=None, min_length=1, max_length=20)
    escort_staff_id: int | None = None
    seksi_pkl_user_id: int | None = None
    entry_mode: str = Field(pattern="^(SCAN|CAMERA|MANUAL)$")
    document_token: str | None = None  # step 3: links the OCR'd ID image; ignored for now

    _name = field_validator("name")(lambda cls, v: validation.clean_name(v))
    _phone = field_validator("phone")(lambda cls, v: validation.clean_phone(v))
    _email = field_validator("email")(lambda cls, v: validation.clean_email(v))
    _req = field_validator("company", "details")(lambda cls, v: _required(v))

    @model_validator(mode="after")
    def cross_field_rules(self) -> "RegisterIn":
        self.id_number = validation.clean_id_number(self.id_type, self.id_number)
        if self.start_date < clock.today():
            raise ValueError("start_date is in the past")
        if self.end_date < self.start_date:
            raise ValueError("end_date before start_date")
        if self.devices and not (self.escort_staff_id and self.seksi_pkl_user_id):
            raise ValueError("devices need an escort and a Seksi PKL")
        return self


def _active(db: Session, model: type[MasterItem], item_id: int | None) -> None:
    item = db.get(model, item_id) if item_id is not None else None
    if item is None or not item.active:
        raise HTTPException(422, "invalid_reference")


def register_visit(db: Session, kiosk: Kiosk, body: RegisterIn) -> VisitRequest:
    _active(db, VisitPurpose, body.purpose_id)
    _active(db, Floor, body.floor_id)
    if body.escort_staff_id is not None:
        _active(db, EscortStaff, body.escort_staff_id)
    if body.seksi_pkl_user_id is not None and body.seksi_pkl_user_id not in {u.id for u in seksi_pkl_options(db)}:
        raise HTTPException(422, "invalid_reference")

    company = resolve_company(db, body.company)
    visitor = (
        db.query(Visitor)
        .filter_by(id_type=body.id_type, id_number=body.id_number, deleted_at=None)
        .with_for_update()
        .one_or_none()
    )
    new = {"name": body.name, "phone": body.phone, "email": body.email, "company_id": company.id}
    changed: list[str] = []
    if visitor is None:
        visitor = Visitor(id_type=body.id_type, id_number=body.id_number)
        db.add(visitor)
    else:
        changed = [f for f, v in new.items() if getattr(visitor, f) != v]
        # A different name on a known ID number may be someone else's NIK typed at a public kiosk.
        visitor.needs_review = visitor.needs_review or "name" in changed
    for f, v in new.items():
        setattr(visitor, f, v)
    db.flush()

    visit = VisitRequest(
        ticket_code=new_ticket(db),
        visitor_id=visitor.id,
        company_id=company.id,
        purpose_id=body.purpose_id,
        floor_id=body.floor_id,
        start_date=body.start_date,
        end_date=body.end_date,
        details=body.details,
        document_number=body.document_number or None,
        status="PENDING",
        escort_staff_id=body.escort_staff_id,
        seksi_pkl_user_id=body.seksi_pkl_user_id,
        kiosk_id=kiosk.id,
        entry_mode=body.entry_mode,
    )
    db.add(visit)
    db.flush()
    db.add_all(VisitDevice(visit_request_id=visit.id, **d.model_dump()) for d in body.devices or [])
    record(
        db,
        action="REGISTER",
        entity_type="visit_request",
        entity_id=visit.id,
        kiosk=kiosk,
        detail={"ticket_code": visit.ticket_code, **({"visitor_changed": changed} if changed else {})},
    )
    return visit
