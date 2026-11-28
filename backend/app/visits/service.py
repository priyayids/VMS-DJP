import secrets
from datetime import date

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import ApiClient, Kiosk, Staff
from app.core import clock
from app.documents import storage
from app.documents.models import PENDING_TTL, PendingDocument
from app.masters.models import Floor, MasterItem, SeksiStaff, VisitPurpose
from app.visitors import validation
from app.visitors.id_types import clean_number
from app.visitors.models import Visitor, VisitorDocument
from app.visitors.router import find_visitor, resolve_company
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


# Kiosk input limits; the kiosk form uses the same numbers (MAX in frontend/src/validation.ts).
class DeviceIn(BaseModel):
    type: str = Field(max_length=50)
    brand: str = Field(max_length=50)
    purpose: str = Field(max_length=100)

    _req = field_validator("type", "brand", "purpose")(lambda cls, v: _required(v))


class VisitIn(BaseModel):
    """What every registration carries, from the kiosk or from an employee."""

    id_type_id: int
    id_number: str = Field(max_length=30)  # then checked per ID type in _save_visit (16 KTP, 18 NIP, ...)
    name: str = Field(max_length=100)
    phone: str | None = Field(default=None, max_length=16)
    email: str | None = Field(default=None, max_length=100)
    keep_contact: bool = False  # returning visitor kept the (masked) stored phone/email shown on the kiosk
    company: str = Field(max_length=100)
    purpose_id: int
    floor_id: int
    start_date: date
    end_date: date
    details: str = Field(max_length=500)
    document_number: str | None = Field(default=None, max_length=50)
    devices: list[DeviceIn] | None = Field(default=None, min_length=1, max_length=20)
    escort_visitor_id: int | None = None  # the pendamping: a person from visitor data
    seksi_staff_id: int | None = None  # Seksi PERKASA: an entry of that Master Data list

    _name = field_validator("name")(lambda cls, v: validation.clean_name(v))
    _phone = field_validator("phone")(lambda cls, v: v and validation.clean_phone(v))
    _email = field_validator("email")(lambda cls, v: v and validation.clean_email(v))
    _req = field_validator("company", "details")(lambda cls, v: _required(v))

    @model_validator(mode="after")
    def cross_field_rules(self) -> "VisitIn":
        if not self.keep_contact and not (self.phone and self.email):
            raise ValueError("phone and email are required")
        if self.start_date < clock.today():
            raise ValueError("start_date is in the past")
        if self.end_date < self.start_date:
            raise ValueError("end_date before start_date")
        if self.devices and not (self.escort_visitor_id and self.seksi_staff_id):
            raise ValueError("devices need an escort and a Seksi PERKASA")
        return self


class RegisterIn(VisitIn):
    entry_mode: str = Field(pattern="^(SCAN|CAMERA|MANUAL|BUILDING)$")
    # The ID image from /kiosk/ocr or /kiosk/building-card. None only for a visitor whose card is already on file:
    # the visit then shows their latest one.
    document_token: str | None = Field(default=None, min_length=10, max_length=100)
    face_photo: str | None = Field(default=None, max_length=1_500_000)  # base64 JPEG from the kiosk camera


def _active(db: Session, model: type[MasterItem], item_id: int | None) -> None:
    item = db.get(model, item_id) if item_id is not None else None
    if item is None or not item.active:
        raise HTTPException(422, "invalid_reference")


FACE_PHOTO_BYTES = 1024 * 1024


def claim_pending(db: Session, kiosk: Kiosk, token: str, type_id: int) -> PendingDocument:
    """Single use, same kiosk, same ID type, younger than the TTL; anything else is one error, to reveal nothing."""
    p = db.query(PendingDocument).filter_by(token=token).with_for_update().one_or_none()
    if (
        p is None
        or p.kiosk_id != kiosk.id
        or p.claimed_at is not None
        or p.id_type_id != type_id
        or p.created_at < clock.now() - PENDING_TTL
    ):
        raise HTTPException(422, "invalid_document")
    return p


def _store(db: Session, doc: VisitorDocument, data: bytes) -> None:
    db.add(doc)
    db.flush()
    doc.storage_key = f"visitors/{doc.visitor_id}/{doc.document_type.lower()}/{doc.id}.jpg"
    storage.write(doc.storage_key, data)  # if the transaction later fails, an orphan file remains: harmless


def register_visit(db: Session, kiosk: Kiosk, body: RegisterIn) -> tuple[VisitRequest, str | None]:
    """Returns the visit and the pending file to delete once the transaction has committed."""
    pending = claim_pending(db, kiosk, body.document_token, body.id_type_id) if body.document_token else None
    face = storage.decode_jpeg(body.face_photo, FACE_PHOTO_BYTES) if body.face_photo else None
    visit, visitor = _save_visit(db, body, body.entry_mode, kiosk=kiosk)
    if pending is None:
        if not db.query(VisitorDocument.id).filter_by(visitor_id=visitor.id, document_type="ID_CARD").first():
            raise HTTPException(422, "invalid_document")  # a new visitor, or one without a card on file
        _store_face(db, visit, visitor, face, source="CAMERA")
        return visit, None
    _store(
        db,
        VisitorDocument(
            visitor_id=visitor.id,
            visit_request_id=visit.id,
            document_type="ID_CARD",
            source=pending.source,
            storage_key=pending.storage_key,
            sha256=pending.sha256,
            mime="image/jpeg",
            width=pending.width,
            height=pending.height,
            ocr=pending.ocr,
            captured_at=pending.created_at,
        ),
        storage.path_for(pending.storage_key).read_bytes(),
    )
    _store_face(db, visit, visitor, face, source="CAMERA")
    pending_key = pending.storage_key
    db.delete(pending)  # single use
    return visit, pending_key


class InviteIn(VisitIn):
    """An employee registers their guest from the admin: the same fields as the kiosk, with the ID card and face
    photo uploaded as files instead of scanned. Still PENDING: Seksi PERKASA decides as for any kiosk visit."""

    id_card: str = Field(min_length=100, max_length=4_200_000)  # base64 image, ≈3 MiB
    face_photo: str | None = Field(default=None, max_length=1_500_000)  # base64 image


ID_CARD_BYTES = 3 * 1024 * 1024
Image = tuple[bytes, int, int]  # re-encoded JPEG, width, height (storage.decode_*)


def upload_visit(
    db: Session,
    body: VisitIn,
    card: Image,
    face: Image | None,
    *,
    staff: Staff | None = None,
    api: ApiClient | None = None,
) -> VisitRequest:
    """A visit whose ID card (and face photo) arrive as uploaded images, already checked and re-encoded: Daftarkan
    Tamu (staff, base64 in the form) or the integration API (api, files from POST /uploads)."""
    visit, visitor = _save_visit(db, body, "API" if api else "STAFF", staff=staff, api=api)
    jpeg, card_w, card_h = card
    _store(
        db,
        VisitorDocument(
            visitor_id=visitor.id,
            visit_request_id=visit.id,
            document_type="ID_CARD",
            source="UPLOAD",
            storage_key=f"pending/card-{visit.id}",
            sha256=storage.sha256(jpeg),
            mime="image/jpeg",
            width=card_w,
            height=card_h,
        ),
        jpeg,
    )
    _store_face(db, visit, visitor, face, source="UPLOAD")
    return visit


def _store_face(db: Session, visit: VisitRequest, visitor: Visitor, face: Image | None, source: str):
    if not face:
        return
    jpeg, width, height = face
    _store(
        db,
        VisitorDocument(
            visitor_id=visitor.id,
            visit_request_id=visit.id,
            document_type="FACE_PHOTO",
            source=source,
            storage_key=f"pending/face-{visit.id}",
            sha256=storage.sha256(jpeg),
            mime="image/jpeg",
            width=width,
            height=height,
        ),
        jpeg,
    )


def _save_visit(
    db: Session,
    body: VisitIn,
    entry_mode: str,
    kiosk: Kiosk | None = None,
    staff: Staff | None = None,
    api: ApiClient | None = None,
) -> tuple[VisitRequest, Visitor]:
    """The visitor (new, or updated by ID number) and their PENDING visit with its devices; shared by the kiosk and
    the employee registration."""
    _active(db, VisitPurpose, body.purpose_id)
    _active(db, Floor, body.floor_id)
    if body.seksi_staff_id is not None:
        _active(db, SeksiStaff, body.seksi_staff_id)  # Master Data "Seksi PERKASA"
    if body.escort_visitor_id is not None:
        person = db.get(Visitor, body.escort_visitor_id)
        if person is None or person.deleted_at is not None:
            raise HTTPException(422, "invalid_reference")

    company = resolve_company(db, body.company)
    code, body.id_number = clean_number(db, body.id_type_id, body.id_number)
    visitor = find_visitor(db, code, body.id_number, lock=True)
    if body.keep_contact:
        if visitor is None or not (visitor.phone and visitor.email):
            raise HTTPException(422, "contact_required")
        body.phone, body.email = visitor.phone, visitor.email
    new = {"name": body.name, "phone": body.phone, "email": body.email, "company_id": company.id}
    changed: list[str] = []
    if visitor is None:
        visitor = Visitor(id_type_id=body.id_type_id, id_number=body.id_number)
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
        escort_visitor_id=body.escort_visitor_id,
        seksi_staff_id=body.seksi_staff_id,
        kiosk_id=kiosk.id if kiosk else None,
        api_key_id=api.id if api else None,
        registered_by_user_id=staff.id if staff else None,
        entry_mode=entry_mode,
    )
    db.add(visit)
    db.flush()
    db.add_all(
        VisitDevice(visit_request_id=visit.id, device_type=d.type, device_brand=d.brand, purpose=d.purpose)
        for d in body.devices or []
    )
    record(
        db,
        action="REGISTER",
        entity_type="visit_request",
        entity_id=visit.id,
        kiosk=kiosk,
        staff=staff,
        api=api,
        detail={"ticket_code": visit.ticket_code, **({"visitor_changed": changed} if changed else {})},
    )
    return visit, visitor
