from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.deps import Kiosk, Staff, current_kiosk, kiosk_or_staff
from app.building import source as building
from app.core.config import get_settings
from app.core.db import get_db
from app.documents import storage
from app.masters.models import DeviceBrand, DeviceType, Floor, SeksiStaff, VisitPurpose
from app.masters.router import MasterOut, active_items, out
from app.visitors.id_types import KioskIdType, id_types, kiosk_id_type_out
from app.visitors.router import PersonHit, search_people
from app.visits.service import RegisterIn, register_visit

router = APIRouter(prefix="/kiosk", tags=["kiosk"])


class Person(BaseModel):
    id: int
    name: str


class KioskOptions(BaseModel):
    id_types: list[KioskIdType]  # with the code: the kiosk's texts and scanner choice are keyed by it
    floors: list[MasterOut]
    purposes: list[MasterOut]
    device_types: list[MasterOut]
    device_brands: list[MasterOut]
    seksi_pkl: list[Person]  # Master Data "Seksi PERKASA" (seksi_staff); the id is sent back as seksi_staff_id
    building_badge_prefix: str | None  # "Kartu Visitor" is offered (shown before the typed number); None: not set up


@router.get("/options")
def options(_: Kiosk = Depends(current_kiosk), db: Session = Depends(get_db)) -> KioskOptions:
    lists = {
        k: [out(i) for i in active_items(db, m)]
        for k, m in (
            ("floors", Floor),
            ("purposes", VisitPurpose),
            ("device_types", DeviceType),
            ("device_brands", DeviceBrand),
        )
    }
    types = [kiosk_id_type_out(t) for t in id_types(db)]
    return KioskOptions(
        **lists,
        id_types=types,
        seksi_pkl=[Person(id=s.id, name=s.name) for s in active_items(db, SeksiStaff)],
        building_badge_prefix=get_settings().building_badge_prefix if building.enabled() else None,
    )


@router.get("/people")
def people(
    q: str = Query(min_length=3, max_length=50),
    _: Kiosk | Staff = Depends(kiosk_or_staff),
    db: Session = Depends(get_db),
) -> list[PersonHit]:  # the kiosk, and staff registering a guest in the admin
    """Pendamping picker: search visitor data by name (3+ characters) or a complete ID number; masked results."""
    if len(q.strip()) < 3:
        raise HTTPException(422, "query_too_short")
    return search_people(db, q)


class TicketOut(BaseModel):
    ticket_code: str


@router.post("/visits", status_code=201)
def register(body: RegisterIn, kiosk: Kiosk = Depends(current_kiosk), db: Session = Depends(get_db)) -> TicketOut:
    visit, pending_key = register_visit(db, kiosk, body)
    db.commit()
    if pending_key:
        storage.delete(pending_key)  # after the commit: the ID image now lives under the visitor
    # Only the ticket: the kiosk is a public screen and must not echo stored personal data.
    return TicketOut(ticket_code=visit.ticket_code)
