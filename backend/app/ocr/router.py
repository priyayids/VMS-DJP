import base64
import secrets
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import ApiClient, Kiosk, Staff, current_kiosk
from app.core import ratelimit
from app.core.db import get_db
from app.core.normalize import normalize_id_number
from app.documents import storage
from app.documents.models import PendingDocument
from app.ocr.engine import read_lines
from app.ocr.parse import Parsed, parse, pick_data_side
from app.visitors.id_types import clean_number, code_of
from app.visitors.models import Company, Visitor, VisitorDocument
from app.visitors.router import PersonHit, find_visitor, person_hit
from app.visits.models import VisitDevice, VisitRequest

router = APIRouter(prefix="/kiosk", tags=["kiosk"])
MAX_IMAGE_BYTES = 3 * 1024 * 1024
LOOKUPS_PER_MINUTE = 30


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


class OcrOut(BaseModel):
    fields: dict[str, str]
    confidence: dict[str, float]
    warnings: list[str]
    template: str | None = None  # card format read (docs/ocr-card-templates.md); None when nothing was read
    document_token: str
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
        .filter_by(visitor_id=v.id, kind="FACE_PHOTO")
        .order_by(VisitorDocument.captured_at.desc(), VisitorDocument.id.desc())
        .first()
    )
    face_file = storage.path_for(face.storage_key) if face else None
    return Returning(
        name=v.name,
        phone=v.phone,
        email=v.email,
        company=company.name if company else None,
        face_photo=f"data:{face.mime};base64,{base64.b64encode(face_file.read_bytes()).decode()}"
        if face and face_file and face_file.is_file()  # legacy images can be missing from the backup
        else None,
        last_visit=LastVisit(
            purpose_id=last.purpose_id,
            floor_id=last.floor_id,
            details=last.details,
            devices=[
                {"type": d.type, "brand": d.brand, "purpose": d.purpose}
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
    parsed, side = Parsed(), 0
    if body.ocr:
        faces = [read_lines(img) for img, _, _ in images]
        found = pick_data_side(faces, code)
        if found is None:
            parsed.warnings.append("no_data_side")
        else:
            side, parsed = found, parse(code, faces[found])
    jpeg, width, height = images[side]  # only the data side is kept; the other face is discarded here
    token = secrets.token_urlsafe(32)
    key = f"pending/{token}.jpg"
    storage.write(key, jpeg)
    ocr_result: dict[str, Any] = {
        "fields": parsed.fields,
        "confidence": parsed.confidence,
        "warnings": parsed.warnings,
        "template": parsed.template or None,
    }
    db.add(
        PendingDocument(
            token=token,
            kiosk_id=kiosk.id,
            id_type_id=body.id_type_id,
            source=body.source,
            sha256=storage.sha256(jpeg),
            storage_key=key,
            width=width,
            height=height,
            ocr=ocr_result,
        )
    )
    returning = returning_for(db, kiosk, code, parsed)
    db.commit()
    return OcrOut(**ocr_result, document_token=token, returning=returning)
