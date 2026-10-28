from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import Staff, current_staff, load_staff
from app.auth.security import DUMMY_HASH, hash_password, issue_token, needs_rehash, verify_password
from app.core import clock
from app.core.db import get_db
from app.users.models import AppUser

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginIn(BaseModel):
    username: str
    password: str
    remember: bool = False


class UserOut(BaseModel):
    id: int
    name: str
    username: str
    role_code: str
    permissions: list[str]


class LoginOut(BaseModel):
    access_token: str
    user: UserOut


def user_out(s: Staff) -> UserOut:
    return UserOut(id=s.id, name=s.name, username=s.username, role_code=s.role_code, permissions=sorted(s.permissions))


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)) -> LoginOut:
    user = db.query(AppUser).filter(func.lower(AppUser.username) == body.username.strip().lower()).one_or_none()
    ok = verify_password(user.password_hash if user else DUMMY_HASH, body.password)
    if not (user and ok and user.active):
        record(
            db,
            action="LOGIN_FAILED",
            entity_type="user",
            entity_id=user.id if user else None,
            detail={"username": body.username.strip()[:100]},
        )
        db.commit()
        raise HTTPException(401, "bad_credentials")
    user.last_login_at = clock.now()
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    staff = load_staff(db, user)
    record(db, action="LOGIN", entity_type="user", entity_id=user.id, staff=staff)
    db.commit()
    return LoginOut(access_token=issue_token(user.id, body.remember), user=user_out(staff))


@router.get("/me")
def me(staff: Staff = Depends(current_staff)) -> UserOut:
    return user_out(staff)
