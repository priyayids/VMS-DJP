from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import Staff, current_staff
from app.core.db import get_db
from app.masters.models import DeviceBrand, DeviceType, EscortStaff, Floor, MasterItem, VisitPurpose
from app.rbac.deps import require

router = APIRouter(prefix="/masters", tags=["masters"])

MASTER_KINDS: dict[str, type[MasterItem]] = {
    "floors": Floor,
    "purposes": VisitPurpose,
    "escort-staff": EscortStaff,
    "device-types": DeviceType,
    "device-brands": DeviceBrand,
}


class MasterIn(BaseModel):
    name: str = Field(max_length=200)
    description: str | None = None
    sort_order: int = 0

    @field_validator("name")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("name is required")
        return v.strip()


class MasterOut(BaseModel):
    id: int
    name: str
    description: str | None
    sort_order: int


def model_for(kind: str) -> type[MasterItem]:
    if kind not in MASTER_KINDS:
        raise HTTPException(404, "not_found")
    return MASTER_KINDS[kind]


def active_items(db: Session, model: type[MasterItem]) -> list[MasterItem]:
    return db.query(model).filter(model.active).order_by(model.sort_order, model.name).all()


def live_item(db: Session, kind: str, item_id: int) -> MasterItem:
    item = db.get(model_for(kind), item_id)
    if item is None or not item.active:
        raise HTTPException(404, "not_found")
    return item


def out(item: MasterItem) -> MasterOut:
    return MasterOut.model_validate(item, from_attributes=True)


@router.get("/{kind}", dependencies=[Depends(current_staff)])
def list_items(kind: str, db: Session = Depends(get_db)) -> list[MasterOut]:
    return [out(i) for i in active_items(db, model_for(kind))]


@router.post("/{kind}", status_code=201)
def create_item(
    kind: str, body: MasterIn, staff: Staff = Depends(require("master.manage")), db: Session = Depends(get_db)
) -> MasterOut:
    item = model_for(kind)(**body.model_dump())
    db.add(item)
    db.flush()
    record(
        db, action="CREATE", entity_type=f"master:{kind}", entity_id=item.id, staff=staff, detail={"name": item.name}
    )
    db.commit()
    return out(item)


@router.put("/{kind}/{item_id}")
def update_item(
    kind: str,
    item_id: int,
    body: MasterIn,
    staff: Staff = Depends(require("master.manage")),
    db: Session = Depends(get_db),
) -> MasterOut:
    item = live_item(db, kind, item_id)
    changed = [f for f, v in body.model_dump().items() if getattr(item, f) != v]
    for f, v in body.model_dump().items():
        setattr(item, f, v)
    record(
        db,
        action="UPDATE",
        entity_type=f"master:{kind}",
        entity_id=item.id,
        staff=staff,
        detail={"name": item.name, "changed": changed},
    )
    db.commit()
    return out(item)


@router.delete("/{kind}/{item_id}", status_code=204)
def delete_item(
    kind: str, item_id: int, staff: Staff = Depends(require("master.manage")), db: Session = Depends(get_db)
) -> Response:
    """Soft delete: gone from admin and kiosk; visits and reports still show the name."""
    item = live_item(db, kind, item_id)
    item.active = False
    record(
        db, action="DELETE", entity_type=f"master:{kind}", entity_id=item.id, staff=staff, detail={"name": item.name}
    )
    db.commit()
    return Response(status_code=204)
