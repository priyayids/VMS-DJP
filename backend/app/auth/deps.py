import hashlib
from dataclasses import dataclass
from datetime import datetime

import jwt
from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.auth.security import decode_token
from app.core import clock
from app.core.db import get_db
from app.kiosk.models import KioskDevice
from app.rbac.models import Role, RolePermission
from app.users.models import AppUser


@dataclass(frozen=True)
class Staff:
    id: int
    name: str
    username: str
    role_code: str
    permissions: frozenset[str]
    photo_key: str | None = None
    last_login_at: datetime | None = None


@dataclass(frozen=True)
class Kiosk:
    id: int
    name: str


def load_staff(db: Session, user: AppUser) -> Staff:
    role = db.get_one(Role, user.role_id)
    perms = db.query(RolePermission.permission_code).filter_by(role_id=role.id)
    return Staff(
        user.id, user.name, user.username, role.code, frozenset(p for (p,) in perms), user.photo_key, user.last_login_at
    )


_bearer = HTTPBearer(auto_error=False)


def current_staff(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)
) -> Staff:
    # The user row is read on every request, so deactivation and permission changes apply immediately.
    try:
        user_id, issued_at = decode_token(creds.credentials) if creds else (None, 0.0)
    except (jwt.PyJWTError, ValueError, KeyError):
        user_id, issued_at = None, 0.0
    user = db.get(AppUser, user_id) if user_id else None
    if user and user.password_changed_at and issued_at < user.password_changed_at.timestamp():
        user = None  # issued before the last password reset
    if user is None:
        raise HTTPException(401, "invalid_token")
    if not user.active:
        raise HTTPException(401, "user_inactive")
    return load_staff(db, user)


def hash_kiosk_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def current_kiosk(x_kiosk_token: str | None = Header(default=None), db: Session = Depends(get_db)) -> Kiosk:
    device = (
        db.query(KioskDevice).filter_by(token_hash=hash_kiosk_token(x_kiosk_token), active=True).one_or_none()
        if x_kiosk_token
        else None
    )
    if device is None:
        raise HTTPException(401, "invalid_kiosk")
    device.last_seen_at = clock.now()
    db.flush()
    return Kiosk(device.id, device.name)


def kiosk_or_staff(
    x_kiosk_token: str | None = Header(default=None),
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> Kiosk | Staff:
    """For read-only lookups used both by the kiosk and the desk."""
    if x_kiosk_token:
        return current_kiosk(x_kiosk_token, db)
    return current_staff(creds, db)
