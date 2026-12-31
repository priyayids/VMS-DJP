import base64
import contextlib
import logging
import re
import secrets
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import ApiClient, Kiosk, Staff, current_kiosk
from app.building import source as building
from app.core import clock, ratelimit
from app.core.db import get_db
from app.core.normalize import normalize_id_number
from app.documents import storage
from app.documents.models import PendingDocument
from app.ocr.engine import read_lines
from app.ocr.parse import Parsed, parse, pick_data_side
from app.visitors import validation
from app.visitors.id_types import clean_number, code_of, id_type_id
from app.visitors.models import Company, Visitor, VisitorDocument
from app.visitors.router import PersonHit, find_visitor, person_hit
from app.visits.models import VisitDevice, VisitRequest

router = APIRouter(prefix="/kiosk", tags=["kiosk"])
log = logging.getLogger(__name__)
MAX_IMAGE_BYTES = 3 * 1024 * 1024
LOOKUPS_PER_MINUTE = 30
BADGE_LOOKUPS_PER_DAY = 200  # per kiosk; far above a kiosk's real day, far below walking every badge each day


class OcrIn(BaseModel):
    id_type_id: int
    source: Literal["SCANNER", "CAMERA"]
    images: list[Annotated[str, Field(max_length=4_200_000)]] = Field(min_length=1, max_length=2)  # ≈3 MiB each
    ocr: bool = True  # False: manual entry, the photo is kept as the ID image without reading it


class LastVisit(BaseModel):
    purpose_id: int | None
    floor_id: int | None
    details: str
    devices: list[dict[str, str]]
    escort: PersonHit | None = None  # the pendamping from visitor data: prefills the kiosk picker
    seksi_staff_id: int | None  # Master Data "Seksi PERKASA"


def _escort_person(db: Session, visitor_id: int | None) -> PersonHit | None:
    person = db.get(Visitor, visitor_id) if visitor_id else None
    if person is None or person.deleted_at is not None:
        return None
    company = db.get(Company, person.company_id) if person.company_id else None
    return person_hit(person, company.name if company else None)


class Returning(BaseModel):
    name: str
    phone: str | None
    email: str | None
    company: str | None
    last_visit: LastVisit | None
    face_photo: str | None = None  # data URL of the latest face photo, shown pre-filled on the photo step
    has_id_card: bool = False  # an ID card image is on file: manual entry may skip photographing the card
    id_card_photo: str | None = None  # data URL of that latest card image, shown with a retake on the photo step


class OcrOut(BaseModel):
    fields: dict[str, str]
    confidence: dict[str, float]
    warnings: list[str]
    template: str | None = None  # card format read (docs/ocr-card-templates.md); None when nothing was read
    document_token: str
    card_photo: str  # data URL of the kept card side, shown on the photo step
    returning: Returning | None = None


UNSURE_NUMBER = {
    "nik_dob_mismatch",
    "nik_invalid",
    "nik_uncertain",
    "nip_invalid",
    "mrz_check_failed",
    "id_number_not_found",
}


def returning_for(db: Session, kiosk: Kiosk, id_type: str, parsed: Parsed) -> Returning | None:
    """Prefill for a returning visitor, only when the card's number read cleanly."""
    number = parsed.fields.get("id_number")
    if not number or UNSURE_NUMBER & set(parsed.warnings) or parsed.confidence.get("id_number", 0) < 0.9:
        return None
    return returning_by_number(db, kiosk, id_type, normalize_id_number(id_type, number), via="scan")


def returning_by_number(
    db: Session, by: Kiosk | Staff | ApiClient, id_type: str, number: str, via: str
) -> Returning | None:
    """The stored details of the visitor with this ID number. Shown in full, for a typed number as for a scanned one
    (owner's decisions 2026-10-28 and 2026-11-15: speed for regulars over the public screen); every hit is audited."""
    # Each lookup can reveal a person's contact data: cap them per kiosk / API key / staff account, hits and misses
    # alike, so ID numbers cannot be run through in bulk.
    kind = "staff" if isinstance(by, Staff) else "api" if isinstance(by, ApiClient) else "device"
    ratelimit.hit(f"lookup:{kind}:{by.id}", LOOKUPS_PER_MINUTE, 60)
    v = find_visitor(db, id_type, number)
    if v is None:
        return None
    record(
        db,
        action="KIOSK_RETURNING_LOOKUP",
        entity_type="visitor",
        entity_id=v.id,
        kiosk=by if isinstance(by, Kiosk) else None,
        staff=by if isinstance(by, Staff) else None,
        api=by if isinstance(by, ApiClient) else None,
        detail={"via": via},
    )
    last = db.query(VisitRequest).filter_by(visitor_id=v.id).order_by(VisitRequest.created_at.desc()).first()
    company = db.get(Company, v.company_id) if v.company_id else None
    face = (
        db.query(VisitorDocument)
        .filter_by(visitor_id=v.id, document_type="FACE_PHOTO")
        .order_by(VisitorDocument.captured_at.desc(), VisitorDocument.id.desc())
        .first()
    )
    face_file = storage.path_for(face.storage_key) if face else None
    # A row is not enough: some legacy images were missing from the backup, and those visitors must photograph again.
    cards = (
        db.query(VisitorDocument)
        .filter_by(visitor_id=v.id, document_type="ID_CARD")
        .order_by(VisitorDocument.captured_at.desc(), VisitorDocument.id.desc())
    )
    card = next((d for d in cards if storage.path_for(d.storage_key).is_file()), None)
    return Returning(
        name=v.name,
        phone=v.phone,
        email=v.email,
        company=company.name if company else None,
        has_id_card=card is not None,
        id_card_photo=_data_url(storage.path_for(card.storage_key).read_bytes(), card.mime) if card else None,
        face_photo=f"data:{face.mime};base64,{base64.b64encode(face_file.read_bytes()).decode()}"
        if face and face_file and face_file.is_file()  # legacy images can be missing from the backup
        else None,
        last_visit=LastVisit(
            purpose_id=last.purpose_id,
            floor_id=last.floor_id,
            details=last.details,
            devices=[
                {"type": d.device_type, "brand": d.device_brand, "purpose": d.purpose}
                for d in db.query(VisitDevice).filter_by(visit_request_id=last.id).order_by(VisitDevice.id)
            ],
            escort=_escort_person(db, last.escort_visitor_id),
            seksi_staff_id=last.seksi_staff_id,
        )
        if last
        else None,
    )


class ReturningIn(BaseModel):
    id_type_id: int
    id_number: str = Field(max_length=30)


@router.post("/returning")
def kiosk_returning(
    body: ReturningIn, kiosk: Kiosk = Depends(current_kiosk), db: Session = Depends(get_db)
) -> Returning | None:
    """Manual entry: the visitor typed their ID number, so look it up as a scanned card would. POST, so the number
    never lands in a URL or access log. Only a well-formed number is looked up."""
    code, number = clean_number(db, body.id_type_id, body.id_number)
    found = returning_by_number(db, kiosk, code, number, via="manual")
    db.commit()  # the audit row
    return found


@router.post("/ocr")
def kiosk_ocr(body: OcrIn, kiosk: Kiosk = Depends(current_kiosk), db: Session = Depends(get_db)) -> OcrOut:
    code = code_of(db, body.id_type_id)
    images = [storage.decode_jpeg(b, MAX_IMAGE_BYTES) for b in body.images]
    db.commit()  # ends the transaction holding the kiosk row (last_seen_at): OCR takes seconds
    parsed, side = Parsed(), 0
    if body.ocr:
        faces = [read_lines(img) for img, _, _ in images]
        found = pick_data_side(faces, code)
        if found is None:
            parsed.warnings.append("no_data_side")
        else:
            side, parsed = found, parse(code, faces[found])
    ocr_result: dict[str, Any] = {
        "fields": parsed.fields,
        "confidence": parsed.confidence,
        "warnings": parsed.warnings,
        "template": parsed.template or None,
    }
    # only the data side is kept; the other face is discarded here
    token = _pending(db, kiosk, body.id_type_id, body.source, images[side], ocr_result)
    returning = returning_for(db, kiosk, code, parsed)
    db.commit()
    return OcrOut(**ocr_result, document_token=token, card_photo=_data_url(images[side][0]), returning=returning)


def _data_url(data: bytes, mime: str = "image/jpeg") -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


def _pending(
    db: Session, kiosk: Kiosk, type_id: int, source: str, image: tuple[bytes, int, int], ocr: dict[str, Any] | None
) -> str:
    """Keeps a checked ID image until the visit claims it; returns its single-use token."""
    jpeg, width, height = image
    token = secrets.token_urlsafe(32)
    key = f"pending/{token}.jpg"
    storage.write(key, jpeg)
    db.add(
        PendingDocument(
            token=token,
            kiosk_id=kiosk.id,
            id_type_id=type_id,
            source=source,
            sha256=storage.sha256(jpeg),
            storage_key=key,
            width=width,
            height=height,
            ocr=ocr,
        )
    )
    return token


class BuildingCardIn(BaseModel):
    number: str = Field(pattern=r"^[0-9]{1,4}$")  # visitor code ("0072"), 1-4 digits, leading zeros optional


class BuildingCardOut(BaseModel):
    name: str  # shown for "is this you?"; the owner's decision 2026-11-28: the full name
    id_type_id: int
    id_number: str
    phone: str | None
    company: str | None
    lobby_name: str  # the name the building lobby registered: what the visitor confirms
    document_token: str | None  # their ID card image, ready for the visit; None: the kiosk photographs the card
    face_photo: str | None  # data URL of their webcam photo, for a visitor new to us
    card_photo: str | None  # data URL of the ID card image behind document_token
    returning: Returning | None  # known to us by this ID number: our data wins over theirs


def _guess_id_type(db: Session, number: str) -> str | None:
    """Their table has no identity type. A visitor we already hold under this number keeps their type (no duplicate
    for a passport holder registered here before); otherwise the number's shape decides: NIK, NIP, SIM, passport,
    then "Lainnya". None: not a number we can store."""
    if not re.fullmatch(r"[0-9]{16}", number):
        known = db.scalar(select(Visitor.id_type_id).where(Visitor.id_number == number, Visitor.deleted_at.is_(None)))
        if known is not None:
            return code_of(db, known)
    shapes = (
        ("KTP", r"[0-9]{16}"),
        ("NIP", r"[0-9]{18}"),
        ("SIM", r"[0-9]{14,15}"),  # a 16-digit SIM (since 2024) is the NIK: KTP above finds the same visitor
        ("PASPOR", r"[A-Z][A-Z0-9]{4,8}"),  # passports start with a letter; plain digits are not guessed as one
        ("LAINNYA", r"[A-Z0-9-]{5,30}"),
    )
    return next((code for code, shape in shapes if re.fullmatch(shape, number)), None)


@router.post("/building-card")
def kiosk_building_card(
    body: BuildingCardIn, kiosk: Kiosk = Depends(current_kiosk), db: Session = Depends(get_db)
) -> BuildingCardOut:
    """Kartu Visitor: the visitor typed the visitor code the building lobby gave them today. Looks up their
    open visit in the building-floor VMS (read only), then our own data by the ID number found there."""
    if not building.enabled():
        raise HTTPException(404, "building_disabled")
    # Visitor codes are small and sequential: cap the tries per kiosk, hits and misses alike, per minute and per day.
    ratelimit.hit(f"badge:device:{kiosk.id}", LOOKUPS_PER_MINUTE, 60)
    ratelimit.hit(f"badge-day:device:{kiosk.id}", BADGE_LOOKUPS_PER_DAY, 86_400)
    visitor_code = body.number.zfill(4)
    try:
        found = building.active_visit(visitor_code, clock.today())
    except SQLAlchemyError:
        log.exception("building-floor VMS database unreachable")
        raise HTTPException(503, "building_unavailable") from None
    number = re.sub(r"[^A-Z0-9-]", "", (found.id_number if found else "").upper())
    code = _guess_id_type(db, number) if number else None
    if found is None or code is None:
        # Misses are logged too: a run of them from one kiosk is someone trying visitor codes.
        record(db, action="KIOSK_BUILDING_LOOKUP", entity_type="building_badge", entity_id=None, kiosk=kiosk,
               detail={"code": visitor_code, "found": False})  # fmt: skip
        db.commit()
        raise HTTPException(404, "badge_not_found")
    type_id = id_type_id(db, code)
    # A number breaking its type's rule is one we already hold that way (legacy data): it is kept as stored.
    with contextlib.suppress(ValueError):
        number = validation.clean_id_number(code, number)
    returning = returning_by_number(db, kiosk, code, number, via="building")
    record(
        db,
        action="KIOSK_BUILDING_LOOKUP",
        entity_type="building_badge",
        entity_id=None,
        kiosk=kiosk,
        detail={"code": visitor_code, "found": True, "known": returning is not None},
    )
    token = face = card_photo = None
    if not (returning and returning.has_id_card):
        card = _building_image(found.id_card_path)
        token = _pending(db, kiosk, type_id, "BUILDING", card, None) if card else None
        card_photo = _data_url(card[0]) if card else None
    if not (returning and returning.face_photo):
        photo = _building_image(found.face_path)
        face = _data_url(photo[0]) if photo else None
    db.commit()
    return BuildingCardOut(
        lobby_name=found.name,
        name=returning.name if returning else found.name,
        id_type_id=type_id,
        id_number=number,
        phone=found.phone or None,
        company=found.company or None,
        document_token=token,
        face_photo=face,
        card_photo=card_photo,
        returning=returning,
    )


def _building_image(path: str) -> tuple[bytes, int, int] | None:
    """One of their images, checked and re-encoded like any upload; None when it is missing or not an image."""
    raw = building.fetch_image(path) if path else None
    if raw is None:
        return None
    try:
        return storage.decode_image(raw, building.MAX_IMAGE_BYTES)
    except HTTPException:
        return None
