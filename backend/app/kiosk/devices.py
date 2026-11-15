"""Admin: kiosk tokens (Pengguna & Role → Access Keys), next to the API keys. user.manage.

Deleting only clears `active`: the kiosk is refused at once and leaves the list, while its visits and audit rows
keep their reference (the same soft delete as users and Master Data; no restore)."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import Staff
from app.cli import new_device
from app.core.db import get_db
from app.kiosk.models import KioskDevice
from app.rbac.deps import require

router = APIRouter(prefix="/kiosk-devices", tags=["kiosk-devices"])


class DeviceOut(BaseModel):
    id: int
    name: str
    last_seen_at: datetime | None
    created_at: datetime


class DeviceCreated(DeviceOut):
    token: str  # shown once: only its hash is stored. The kiosk is set up with it (installer, or /?kiosk_token=…)


class DeviceIn(BaseModel):
    name: str = Field(min_length=3, max_length=100)


def _out(d: KioskDevice) -> DeviceOut:
    return DeviceOut(id=d.id, name=d.name, last_seen_at=d.last_seen_at, created_at=d.created_at)


@router.get("")
def list_devices(_: Staff = Depends(require("user.manage")), db: Session = Depends(get_db)) -> list[DeviceOut]:
    devices = db.query(KioskDevice).filter_by(active=True).order_by(KioskDevice.name)
    return [_out(d) for d in devices]


@router.post("", status_code=201)
def create_device(
    body: DeviceIn, staff: Staff = Depends(require("user.manage")), db: Session = Depends(get_db)
) -> DeviceCreated:
    d, token = new_device(db, body.name.strip())
    record(db, action="KIOSK_CREATE", entity_type="kiosk", entity_id=d.id, staff=staff, detail={"name": d.name})
    db.commit()
    return DeviceCreated(**_out(d).model_dump(), token=token)


@router.put("/{device_id}")
def update_device(
    device_id: int, body: DeviceIn, staff: Staff = Depends(require("user.manage")), db: Session = Depends(get_db)
) -> DeviceOut:
    d = _live(db, device_id)
    before, d.name = d.name, body.name.strip()
    record(
        db, action="KIOSK_UPDATE", entity_type="kiosk", entity_id=d.id, staff=staff, detail={"name": [before, d.name]}
    )
    db.commit()
    return _out(d)


@router.delete("/{device_id}", status_code=204)
def delete_device(
    device_id: int, staff: Staff = Depends(require("user.manage")), db: Session = Depends(get_db)
) -> None:
    """The kiosk is refused at once (it shows the "not set up" screen); its history stays."""
    d = _live(db, device_id)
    d.active = False
    record(db, action="KIOSK_DELETE", entity_type="kiosk", entity_id=d.id, staff=staff, detail={"name": d.name})
    db.commit()


def _live(db: Session, device_id: int) -> KioskDevice:
    d = db.get(KioskDevice, device_id)
    if d is None or not d.active:
        raise HTTPException(404, "not_found")
    return d
