from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.deps import Kiosk, current_kiosk
from app.core.db import get_db
from app.masters.models import DeviceBrand, DeviceType, EscortStaff, Floor, VisitPurpose
from app.masters.router import MasterOut, active_items, out
from app.rbac.models import Role, RolePermission
from app.users.models import AppUser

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


def seksi_pkl_options(db: Session) -> list[AppUser]:
    """Active users who can approve visits, excluding the system admin role (admins are not desk approvers)."""
    return (
        db.query(AppUser)
        .join(Role, Role.id == AppUser.role_id)
        .join(RolePermission, RolePermission.role_id == Role.id)
        .filter(RolePermission.permission_code == "visit.approve", AppUser.active, ~Role.is_system)
        .order_by(AppUser.name)
        .all()
    )


@router.get("/options")
def options(_: Kiosk = Depends(current_kiosk), db: Session = Depends(get_db)) -> KioskOptions:
    lists = {k: [out(i) for i in active_items(db, m)] for k, m in (
        ("floors", Floor), ("purposes", VisitPurpose), ("escort_staff", EscortStaff),
        ("device_types", DeviceType), ("device_brands", DeviceBrand))}
    return KioskOptions(**lists, seksi_pkl=[Person(id=u.id, name=u.name) for u in seksi_pkl_options(db)])
