import hashlib
import ipaddress
from dataclasses import dataclass
from datetime import datetime

import jwt
from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.auth.security import decode_token
from app.core import clock, ratelimit
from app.core.db import get_db
from app.integration.models import ApiKey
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


@dataclass(frozen=True)
class ApiClient:
    """Another system calling /api/integration/* with its API key."""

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


_api_key = APIKeyHeader(name="X-Api-Key", auto_error=False, description="Integration key from vms-admin create-api-key")


def ip_allowed(ip: str, allowed: str | None) -> bool:
    """`allowed` is a comma-separated list of IPs / CIDR ranges; empty or None lets any address in."""
    nets = [n.strip() for n in (allowed or "").split(",") if n.strip()]
    if not nets:
        return True
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in ipaddress.ip_network(n, strict=False) for n in nets)


API_REQUESTS_PER_MINUTE = 60


def current_integration(
    request: Request, x_api_key: str | None = Depends(_api_key), db: Session = Depends(get_db)
) -> ApiClient:
    """Another system (the building-floor VMS) by its API key. Opens /api/integration/* only, never the kiosk API."""
    device = (
        db.query(ApiKey).filter_by(token_hash=hash_kiosk_token(x_api_key), active=True).one_or_none()
        if x_api_key
        else None
    )
    if device is None:
        raise HTTPException(401, "invalid_api_key")
    if not ip_allowed(request.client.host if request.client else "", device.allowed_ips):
        raise HTTPException(403, "ip_not_allowed")  # a leaked key is useless away from the vendor's server
    ratelimit.hit(f"api:{device.id}", API_REQUESTS_PER_MINUTE, 60)
    device.last_seen_at = clock.now()
    db.flush()
    return ApiClient(device.id, device.name)
