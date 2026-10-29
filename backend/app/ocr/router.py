import base64
import secrets
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import Kiosk, current_kiosk
from app.core import clock
from app.core.db import get_db
from app.core.normalize import normalize_id_number
from app.documents import storage
from app.documents.models import PENDING_TTL, PendingDocument
from app.ocr.engine import read_lines
from app.ocr.parse import Parsed, parse, pick_data_side
from app.visitors.models import Company, VisitorDocument
from app.visitors.router import IdType, find_visitor
from app.visits.models import VisitDevice, VisitRequest

router = APIRouter(prefix="/kiosk", tags=["kiosk"])
MAX_IMAGE_BYTES = 3 * 1024 * 1024


class OcrIn(BaseModel):
    id_type: IdType
    source: Literal["SCANNER", "CAMERA"]
    images: list[Annotated[str, Field(max_length=4_200_000)]] = Field(min_length=1, max_length=2)  # ≈3 MiB each
    ocr: bool = True  # False: manual entry, the photo is kept as the ID image without reading it


class LastVisit(BaseModel):
    purpose_id: int | None
    floor_id: int | None
    details: str
    devices: list[dict[str, str]]
    escort_staff_id: int | None
    seksi_pkl_user_id: int | None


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


def purge_expired(db: Session) -> None:
    cutoff = clock.now() - PENDING_TTL
    for p in db.query(PendingDocument).filter(
        PendingDocument.created_at < cutoff, PendingDocument.claimed_at.is_(None)
    ):
        storage.delete(p.storage_key)
        db.delete(p)
    db.flush()


UNSURE_NUMBER = {
    "nik_dob_mismatch",
    "nik_invalid",
    "nik_uncertain",
    "nip_invalid",
    "mrz_check_failed",
    "id_number_not_found",
}


def returning_for(db: Session, kiosk: Kiosk, id_type: str, parsed: Parsed) -> Returning | None:
    """Prefill for a returning visitor, only when the card's number read cleanly. Contact details are shown in full
    (owner's decision, 2026-10-28: speed for regulars over the public screen); every lookup is audited."""
    number = parsed.fields.get("id_number")
    if not number or UNSURE_NUMBER & set(parsed.warnings) or parsed.confidence.get("id_number", 0) < 0.9:
        return None
    v = find_visitor(db, id_type, normalize_id_number(id_type, number))
    if v is None:
        return None
    record(db, action="KIOSK_RETURNING_LOOKUP", entity_type="visitor", entity_id=v.id, kiosk=kiosk)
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
            escort_staff_id=last.escort_staff_id,
            seksi_pkl_user_id=last.seksi_pkl_user_id,
        )
        if last
        else None,
    )


@router.post("/ocr")
def kiosk_ocr(body: OcrIn, kiosk: Kiosk = Depends(current_kiosk), db: Session = Depends(get_db)) -> OcrOut:
    images = [storage.decode_jpeg(b, MAX_IMAGE_BYTES) for b in body.images]
    purge_expired(db)
    parsed, side = Parsed(), 0
    if body.ocr:
        faces = [read_lines(img) for img, _, _ in images]
        found = pick_data_side(faces, body.id_type)
        if found is None:
            parsed.warnings.append("no_data_side")
        else:
            side, parsed = found, parse(body.id_type, faces[found])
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
            id_type=body.id_type,
            source=body.source,
            sha256=storage.sha256(jpeg),
            storage_key=key,
            width=width,
            height=height,
            ocr=ocr_result,
        )
    )
    returning = returning_for(db, kiosk, body.id_type, parsed)
    db.commit()
    return OcrOut(**ocr_result, document_token=token, returning=returning)
