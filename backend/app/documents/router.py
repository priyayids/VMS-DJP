from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import Staff, current_staff
from app.core.db import get_db
from app.documents import storage
from app.visitors.models import VisitorDocument

router = APIRouter(tags=["documents"])


class DocumentOut(BaseModel):
    id: int
    kind: str = Field(validation_alias="document_type")  # the API keeps the short name
    source: str
    visit_request_id: int | None
    captured_at: datetime
    width: int | None
    height: int | None


@router.get("/visitors/{visitor_id}/documents", dependencies=[Depends(current_staff)])
def list_documents(visitor_id: int, db: Session = Depends(get_db)) -> list[DocumentOut]:
    docs = db.query(VisitorDocument).filter_by(visitor_id=visitor_id).order_by(VisitorDocument.captured_at.desc())
    return [DocumentOut.model_validate(d, from_attributes=True) for d in docs]


@router.get("/documents/{document_id}/file")
def document_file(
    document_id: int, staff: Staff = Depends(current_staff), db: Session = Depends(get_db)
) -> FileResponse:
    doc = db.get(VisitorDocument, document_id)
    if doc is None:
        raise HTTPException(404, "not_found")
    if doc.document_type != "FACE_PHOTO":  # default deny: anything but a face photo is an identity document
        # ID images may be needed by audit or police; every look is recorded, and only permitted roles get one.
        if "visitor.view_id" not in staff.permissions:
            raise HTTPException(403, "forbidden")
        record(
            db,
            action="VIEW_ID_IMAGE",
            entity_type="visitor",
            entity_id=doc.visitor_id,
            staff=staff,
            detail={"document_id": doc.id},
        )
        db.commit()
    if not storage.path_for(doc.storage_key).is_file():
        raise HTTPException(404, "not_found")
    return FileResponse(storage.path_for(doc.storage_key), media_type=doc.mime, headers={"Cache-Control": "no-store"})
