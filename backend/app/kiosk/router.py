from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.deps import Kiosk, current_kiosk
from app.core.db import get_db
from app.documents import storage
from app.masters.models import DeviceBrand, DeviceType, EscortStaff, Floor, VisitPurpose
from app.masters.router import MasterOut, active_items, out
from app.users.queries import seksi_pkl_options
from app.visits.service import RegisterIn, register_visit

router = APIRouter(prefix="/kiosk", tags=["kiosk"])


class Person(BaseModel):
    id: int
    name: str


class KioskOptions(BaseModel):
    floors: list[MasterOut]
    purposes: list[MasterOut]
    escort_staff: list[MasterOut]
    device_types: list[MasterOut]
    device_brands: list[MasterOut]
    seksi_pkl: list[Person]


@router.get("/options")
def options(_: Kiosk = Depends(current_kiosk), db: Session = Depends(get_db)) -> KioskOptions:
    lists = {
        k: [out(i) for i in active_items(db, m)]
        for k, m in (
            ("floors", Floor),
            ("purposes", VisitPurpose),
            ("escort_staff", EscortStaff),
            ("device_types", DeviceType),
            ("device_brands", DeviceBrand),
        )
    }
    return KioskOptions(**lists, seksi_pkl=[Person(id=u.id, name=u.name) for u in seksi_pkl_options(db)])


class TicketOut(BaseModel):
    ticket_code: str


@router.post("/visits", status_code=201)
def register(body: RegisterIn, kiosk: Kiosk = Depends(current_kiosk), db: Session = Depends(get_db)) -> TicketOut:
    visit, pending_key = register_visit(db, kiosk, body)
    db.commit()
    storage.delete(pending_key)  # after the commit: the ID image now lives under the visitor
    # Only the ticket: the kiosk is a public screen and must not echo stored personal data.
    return TicketOut(ticket_code=visit.ticket_code)
