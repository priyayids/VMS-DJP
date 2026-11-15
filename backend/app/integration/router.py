"""Integration API for other systems (the building-floor VMS): insert a visitor's visit, look a visitor up by ID number.

Only what that needs is exposed, behind its own API key kind (X-Api-Key) and its own docs (/api/integration/docs).
Validation is the same as the admin's Daftarkan Tamu: the body is checked again as InviteIn.
"""

import secrets
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.auth.deps import ApiClient, current_integration
from app.core import clock, ratelimit
from app.core.db import get_db
from app.documents import storage
from app.integration.models import UPLOAD_TTL, ApiUpload
from app.integration.responses import ERRORS, Envelope, ok
from app.masters.models import Floor, VisitPurpose
from app.masters.router import active_items
from app.ocr.router import returning_by_number
from app.visitors.id_types import IdTypeOut, clean_number, id_type_id, id_type_out, id_types
from app.visits.service import FACE_PHOTO_BYTES, ID_CARD_BYTES, upload_visit
from app.visits.service import VisitIn as VisitRules

PREFIX = "/api/integration/v1"
VISITS_PER_DAY = 500  # per API key
UPLOADS_PER_DAY = 1000  # per API key: two images per visit
UPLOAD_ID = r"^upl_[A-Za-z0-9_-]{8,40}$"
router = APIRouter(prefix=PREFIX, tags=["integration"], responses=ERRORS)

DESCRIPTION = "API for the building-floor VMS to register visitors into the DJP VMS."


class Option(BaseModel):
    id: int
    name: str


class Options(BaseModel):
    id_types: list[IdTypeOut]
    purposes: list[Option]
    floors: list[Option]


class OptionsResponse(Envelope[Options]):
    pass


@router.get("/options", summary="Identity types, visit purposes and floors")
def options(_: ApiClient = Depends(current_integration), db: Session = Depends(get_db)) -> OptionsResponse:
    def ids(model):
        return [Option(id=i.id, name=i.name) for i in active_items(db, model)]

    types = [id_type_out(t) for t in id_types(db)]
    db.commit()  # the key's last_seen_at (the admin's Kunci API screen shows it)
    return ok(
        OptionsResponse, Options(id_types=types, purposes=ids(VisitPurpose), floors=ids(Floor)), "Options retrieved."
    )


class UploadOut(BaseModel):
    upload_id: str = Field(description="Send this as id_card or face_photo in POST /visits.")
    width: int
    height: int
    expires_in: int = Field(description="Seconds the id stays valid; it can be used once.")


class UploadResponse(Envelope[UploadOut]):
    pass


@router.post("/uploads", status_code=201, summary="Upload an image (ID card or face photo)")
def upload(
    file: Annotated[UploadFile, File(description="The image file: JPEG or PNG, at most 3 MB.")],
    key: ApiClient = Depends(current_integration),
    db: Session = Depends(get_db),
) -> UploadResponse:
    """Upload one image as a file (multipart/form-data) and get a short `upload_id` back; reference it in
    POST /visits. The image is checked and re-encoded now, so a bad file is refused here, not at the visit."""
    jpeg, width, height = storage.decode_image(file.file.read(ID_CARD_BYTES + 1), ID_CARD_BYTES)
    ratelimit.hit(f"api-uploads:{key.id}", UPLOADS_PER_DAY, 24 * 3600)
    token = "upl_" + secrets.token_urlsafe(12)
    storage.write(f"pending/{token}.jpg", jpeg)
    db.add(
        ApiUpload(
            token=token,
            api_key_id=key.id,
            storage_key=f"pending/{token}.jpg",
            sha256=storage.sha256(jpeg),
            width=width,
            height=height,
        )
    )
    db.commit()
    data = UploadOut(upload_id=token, width=width, height=height, expires_in=int(UPLOAD_TTL.total_seconds()))
    return ok(UploadResponse, data, "Image uploaded.", 201)


def _claim(db: Session, key: ApiClient, token: str, max_bytes: int) -> tuple[tuple[bytes, int, int], ApiUpload]:
    """The uploaded image behind an id: this key's own, unused, not expired. One error for every other case."""
    u = db.query(ApiUpload).filter_by(token=token).with_for_update().one_or_none()
    if u is None or u.api_key_id != key.id or u.created_at < clock.now() - UPLOAD_TTL:
        raise HTTPException(422, "invalid_upload")
    data = storage.path_for(u.storage_key).read_bytes()
    if len(data) > max_bytes:
        raise HTTPException(413, "image_too_large")
    return (data, u.width, u.height), u


class LookupIn(BaseModel):
    id_type_id: int = Field(description="Mandatory. An id from GET /options id_types.")
    id_number: str = Field(max_length=30, description="Mandatory. The complete ID number (e.g. the 16-digit NIK).")


class LastVisit(BaseModel):
    purpose_id: int | None
    floor_id: int | None
    details: str


class VisitorFound(BaseModel):
    name: str
    phone: str | None
    email: str | None
    company: str | None
    last_visit: LastVisit | None = Field(description="The visitor's latest visit, to prefill purpose/floor/details.")


class LookupResponse(Envelope[VisitorFound | None]):
    pass


@router.post("/visitors/lookup", summary="Find a visitor by ID number")
def lookup(
    body: LookupIn, key: ApiClient = Depends(current_integration), db: Session = Depends(get_db)
) -> LookupResponse:
    """The stored data of the visitor with this ID number; `data` is `null` when unknown. Every hit is audited.
    POST so the ID number never appears in a URL or access log."""
    code, number = clean_number(db, body.id_type_id, body.id_number)
    found = returning_by_number(db, key, code, number, via="api")
    db.commit()  # the audit row
    if found is None:
        return ok(LookupResponse, None, "No visitor with this ID number.")
    lv = found.last_visit
    visitor = VisitorFound(
        name=found.name,
        phone=found.phone,
        email=found.email,
        company=found.company,
        last_visit=LastVisit(purpose_id=lv.purpose_id, floor_id=lv.floor_id, details=lv.details) if lv else None,
    )
    return ok(LookupResponse, visitor, "Visitor found.")


class VisitIn(BaseModel):
    id_type_id: int = Field(description="Mandatory. An id from GET /options id_types.")
    id_number: str = Field(max_length=30, description="Mandatory. Format and length per id_types in GET /options.")
    name: str = Field(max_length=100, description="Mandatory.")
    phone: str = Field(max_length=16, description="Mandatory. e.g. 081234567890 or +6281234567890.")
    email: str = Field(max_length=100, description="Mandatory.")
    company: str = Field(max_length=100, description="Mandatory. Company or institution.")
    purpose_id: int = Field(description="Mandatory. From GET /options.")
    floor_id: int = Field(description="Mandatory. From GET /options.")
    start_date: date = Field(description="Mandatory. Today or later.")
    end_date: date = Field(description="Mandatory. Not before start_date.")
    details: str = Field(max_length=500, description="Mandatory. What the visit is for.")
    id_card: str = Field(pattern=UPLOAD_ID, description="Mandatory. upload_id of the ID card from POST /uploads.")
    document_number: str | None = Field(default=None, max_length=50, description="Optional. Letter/document number.")
    face_photo: str | None = Field(
        default=None, pattern=UPLOAD_ID, description="Optional. upload_id of the face photo from POST /uploads."
    )


class VisitOut(BaseModel):
    ticket_code: str = Field(description="The visitor shows this at the reception desk.")
    status: str = Field(description="PENDING: waits for approval by Seksi PERKASA.")


class VisitResponse(Envelope[VisitOut]):
    pass


@router.post("/visits", status_code=201, summary="Register a visit")
def register(
    body: VisitIn, key: ApiClient = Depends(current_integration), db: Session = Depends(get_db)
) -> VisitResponse:
    try:  # the same rules as the kiosk and the admin form
        checked = VisitRules.model_validate(body.model_dump(exclude={"id_card", "face_photo"}))
    except ValidationError as e:
        raise RequestValidationError(e.errors(include_url=False, include_context=False)) from None
    if body.face_photo == body.id_card:
        raise HTTPException(422, "invalid_upload")  # each upload is used once
    card, card_upload = _claim(db, key, body.id_card, ID_CARD_BYTES)
    face, face_upload = _claim(db, key, body.face_photo, FACE_PHOTO_BYTES) if body.face_photo else (None, None)
    # a runaway client must not flood Persetujuan; counted only for visits that passed validation
    ratelimit.hit(f"api-visits:{key.id}", VISITS_PER_DAY, 24 * 3600)
    visit = upload_visit(db, checked, card, face, api=key)
    used = [u for u in (card_upload, face_upload) if u is not None]
    for u in used:
        db.delete(u)  # single use: the image now lives under the visitor
    db.commit()
    for u in used:
        storage.delete(u.storage_key)  # after the commit, as for kiosk scans
    data = VisitOut(ticket_code=visit.ticket_code, status=visit.status)
    return ok(VisitResponse, data, "Visit registered; it waits for approval by Seksi PERKASA.", 201)


def add_examples(schema: dict, db: Session) -> dict:
    """Editable 'Try it out' bodies in the docs: today's date and real purpose/floor ids, so the sample is accepted
    as it is once the two upload ids are pasted in. The ID number and person are invented."""
    purpose, floor = (next(iter(active_items(db, m)), None) for m in (VisitPurpose, Floor))
    today = clock.today().isoformat()
    ktp = id_type_id(db, "KTP")
    samples = {
        "LookupIn": {"id_type_id": ktp, "id_number": "3174012345670001"},
        "VisitIn": {
            "id_type_id": ktp,
            "id_number": "3174012345670001",
            "name": "Budi Contoh",
            "phone": "081234567890",
            "email": "budi.contoh@example.com",
            "company": "PT Contoh Sejahtera",
            "purpose_id": purpose.id if purpose else 1,
            "floor_id": floor.id if floor else 1,
            "start_date": today,
            "end_date": today,
            "details": "Rapat koordinasi (contoh dari dokumentasi API)",
            "document_number": None,
            "id_card": "upl_PasteIdFromUploads",
            "face_photo": "upl_PasteIdFromUploads2",
        },
    }
    for name, example in samples.items():
        schema["components"]["schemas"][name]["examples"] = [example]
    return schema
