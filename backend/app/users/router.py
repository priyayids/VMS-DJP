from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import Staff, current_staff
from app.auth.security import hash_password
from app.core import clock
from app.core.db import get_db
from app.core.paging import Page, Paging, paging
from app.documents import storage
from app.rbac.deps import require
from app.rbac.models import Role
from app.rbac.permissions import SYSTEM_ROLE
from app.users.models import AppUser

router = APIRouter(prefix="/users", tags=["users"])
manage = require("user.manage")


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=2, max_length=150)
    role_id: int
    password: str = Field(min_length=10, max_length=200)


class UserUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    role_id: int


class PasswordIn(BaseModel):
    password: str = Field(min_length=10, max_length=200)


class UserRow(BaseModel):
    id: int
    username: str
    name: str
    role_id: int
    role_code: str
    active: bool
    last_login_at: datetime | None


def row(db: Session, u: AppUser) -> UserRow:
    return UserRow(
        id=u.id,
        username=u.username,
        name=u.name,
        role_id=u.role_id,
        role_code=db.get_one(Role, u.role_id).code,
        active=u.active,
        last_login_at=u.last_login_at,
    )


def get_role(db: Session, role_id: int) -> Role:
    role = db.get(Role, role_id)
    if role is None:
        raise HTTPException(422, "invalid_reference")
    return role


def guard_system_role(staff: Staff, *roles: Role) -> None:
    """Only a system-role user may assign the system role or manage a system-role account (no self-promotion)."""
    if staff.role_code != SYSTEM_ROLE and any(r.code == SYSTEM_ROLE for r in roles):
        raise HTTPException(403, "system_role_required")


def active_super_admins(db: Session) -> int:
    return db.query(AppUser).join(Role).filter(Role.code == SYSTEM_ROLE, AppUser.active).count()


@router.get("", dependencies=[Depends(manage)])
def list_users(page: Paging = Depends(paging), db: Session = Depends(get_db)) -> Page[UserRow]:
    # Deleted (inactive) accounts are hidden but kept: visits and the audit log still point at them.
    total = db.scalar(select(func.count()).select_from(AppUser).where(AppUser.active)) or 0
    users = db.scalars(
        select(AppUser).where(AppUser.active).order_by(AppUser.name).limit(page.limit).offset(page.offset)
    )
    return Page(items=[row(db, u) for u in users], total=total)


@router.post("", status_code=201)
def create_user(body: UserCreate, staff: Staff = Depends(manage), db: Session = Depends(get_db)) -> UserRow:
    role = get_role(db, body.role_id)
    guard_system_role(staff, role)
    # A deleted account's username is free again: the new account starts clean, the old one keeps its history.
    if db.query(AppUser).filter(func.lower(AppUser.username) == body.username.lower(), AppUser.active).count():
        raise HTTPException(409, "username_taken")
    u = AppUser(
        username=body.username, name=body.name, role_id=body.role_id, password_hash=hash_password(body.password)
    )
    db.add(u)
    db.flush()
    record(db, action="CREATE", entity_type="user", entity_id=u.id, staff=staff, detail={"username": u.username})
    db.commit()
    return row(db, u)


@router.put("/{user_id}")
def update_user(
    user_id: int, body: UserUpdate, staff: Staff = Depends(manage), db: Session = Depends(get_db)
) -> UserRow:
    u = db.get(AppUser, user_id)
    if u is None or not u.active:
        raise HTTPException(404, "not_found")
    new_role = get_role(db, body.role_id)
    guard_system_role(staff, new_role, db.get_one(Role, u.role_id))
    leaves_admin = db.get_one(Role, u.role_id).code == SYSTEM_ROLE and new_role.code != SYSTEM_ROLE
    if leaves_admin and active_super_admins(db) <= 1:
        raise HTTPException(409, "last_admin")
    changed = [f for f in ("name", "role_id") if getattr(u, f) != getattr(body, f)]
    u.name, u.role_id = body.name, body.role_id
    record(db, action="UPDATE", entity_type="user", entity_id=u.id, staff=staff, detail={"changed": changed})
    db.commit()
    return row(db, u)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, staff: Staff = Depends(manage), db: Session = Depends(get_db)) -> Response:
    """Soft delete: the account can no longer sign in and leaves the list; its history stays."""
    u = db.get(AppUser, user_id)
    if u is None or not u.active:
        raise HTTPException(404, "not_found")
    if u.id == staff.id:
        raise HTTPException(409, "self_delete")
    role = db.get_one(Role, u.role_id)
    guard_system_role(staff, role)
    if role.code == SYSTEM_ROLE and active_super_admins(db) <= 1:
        raise HTTPException(409, "last_admin")
    u.active = False
    record(db, action="DELETE", entity_type="user", entity_id=u.id, staff=staff, detail={"username": u.username})
    db.commit()
    return Response(status_code=204)


@router.post("/{user_id}/password", status_code=204)
def reset_password(user_id: int, body: PasswordIn, staff: Staff = Depends(manage), db: Session = Depends(get_db)):
    u = db.get(AppUser, user_id)
    if u is None:
        raise HTTPException(404, "not_found")
    guard_system_role(staff, db.get_one(Role, u.role_id))
    u.password_hash = hash_password(body.password)
    u.password_changed_at = clock.now()
    record(db, action="UPDATE", entity_type="user", entity_id=u.id, staff=staff, detail={"changed": ["password"]})
    db.commit()
    return Response(status_code=204)


@router.get("/{user_id}/photo", dependencies=[Depends(current_staff)])
def user_photo(user_id: int, db: Session = Depends(get_db)) -> FileResponse:
    """A staff member's profile photo, for any signed-in staff (it appears next to their name)."""
    u = db.get(AppUser, user_id)
    if u is None or not u.photo_key or not storage.path_for(u.photo_key).is_file():
        raise HTTPException(404, "not_found")
    # the URL carries the photo's version, so it can be cached until it changes
    return FileResponse(
        storage.path_for(u.photo_key), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"}
    )
