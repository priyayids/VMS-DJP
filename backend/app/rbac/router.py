from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import Staff, current_staff
from app.core.db import get_db
from app.rbac.deps import require
from app.rbac.models import Role, RolePermission
from app.rbac.permissions import LOCKED_PERMISSIONS, PERMISSIONS, SYSTEM_ROLE

router = APIRouter(tags=["roles"])


class RoleIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    permissions: list[str]

    @field_validator("permissions")
    @classmethod
    def known(cls, v: list[str]) -> list[str]:
        if unknown := set(v) - set(PERMISSIONS):
            raise ValueError(f"unknown permissions: {sorted(unknown)}")
        return sorted(set(v))


class RoleCreate(RoleIn):
    code: str = Field(pattern=r"^[A-Z][A-Z0-9_]{1,49}$")


class RoleOut(BaseModel):
    id: int
    code: str
    name: str
    is_system: bool
    permissions: list[str]


def guard_grants(staff: Staff, granted: set[str]) -> None:
    """A role manager cannot hand out permissions they don't hold (no self-escalation)."""
    if staff.role_code != SYSTEM_ROLE and not granted <= staff.permissions:
        raise HTTPException(403, "cannot_grant_unheld")


def role_out(db: Session, role: Role) -> RoleOut:
    perms = sorted(p for (p,) in db.query(RolePermission.permission_code).filter_by(role_id=role.id))
    return RoleOut(id=role.id, code=role.code, name=role.name, is_system=role.is_system, permissions=perms)


@router.get("/permissions", dependencies=[Depends(require("role.manage"))])
def list_permissions() -> list[str]:
    return list(PERMISSIONS)


@router.get("/roles")
def list_roles(staff: Staff = Depends(current_staff), db: Session = Depends(get_db)) -> list[RoleOut]:
    # Read access for user managers too: assigning a role needs the list (changing grants still needs role.manage).
    if not {"role.manage", "user.manage"} & staff.permissions:
        raise HTTPException(403, "forbidden")
    return [role_out(db, r) for r in db.query(Role).order_by(Role.id)]


@router.post("/roles", status_code=201)
def create_role(
    body: RoleCreate, staff: Staff = Depends(require("role.manage")), db: Session = Depends(get_db)
) -> RoleOut:
    guard_grants(staff, set(body.permissions))
    if db.query(Role).filter_by(code=body.code).first():
        raise HTTPException(409, "role_code_taken")
    role = Role(code=body.code, name=body.name)
    db.add(role)
    db.flush()
    db.add_all(RolePermission(role_id=role.id, permission_code=p) for p in body.permissions)
    record(
        db,
        action="CREATE",
        entity_type="role",
        entity_id=role.id,
        staff=staff,
        detail={"code": role.code, "permissions": body.permissions},
    )
    db.commit()
    return role_out(db, role)


@router.put("/roles/{role_id}")
def update_role(
    role_id: int, body: RoleIn, staff: Staff = Depends(require("role.manage")), db: Session = Depends(get_db)
) -> RoleOut:
    role = db.get(Role, role_id)
    if role is None:
        raise HTTPException(404, "not_found")
    if role.is_system and staff.role_code != SYSTEM_ROLE:
        raise HTTPException(403, "system_role_required")
    new = set(body.permissions)
    # Without these the system role could remove the last way to manage users and roles: a permanent lockout.
    if role.is_system and not new >= LOCKED_PERMISSIONS:
        raise HTTPException(409, "system_role_locked")
    old = {p for (p,) in db.query(RolePermission.permission_code).filter_by(role_id=role.id)}
    guard_grants(staff, new - old)
    db.query(RolePermission).filter(
        RolePermission.role_id == role.id, RolePermission.permission_code.in_(old - new)
    ).delete()
    db.add_all(RolePermission(role_id=role.id, permission_code=p) for p in sorted(new - old))
    role.name = body.name
    record(
        db,
        action="UPDATE",
        entity_type="role",
        entity_id=role.id,
        staff=staff,
        detail={"added": sorted(new - old), "removed": sorted(old - new)},
    )
    db.commit()
    return role_out(db, role)
