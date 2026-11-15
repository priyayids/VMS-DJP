"""Admin: API keys of other systems (Pengguna & Role → Access Keys). Same power as managing accounts: user.manage.

Deleting only clears `active` (refused at once, gone from the list, history kept), like kiosk tokens."""

import ipaddress
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import Staff
from app.cli import new_api_key
from app.core.db import get_db
from app.integration.models import ApiKey
from app.rbac.deps import require

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


class KeyOut(BaseModel):
    id: int
    name: str
    allowed_ips: str | None
    last_seen_at: datetime | None
    created_at: datetime


class KeyCreated(KeyOut):
    key: str  # shown once: only its hash is stored


def _ips(v: str | None) -> str | None:
    """Normalized "ip, cidr, ..." or None (any address). 422 on anything that is not an IP or a range."""
    parts = [p.strip() for p in (v or "").split(",") if p.strip()]
    try:
        return ", ".join(str(ipaddress.ip_network(p, strict=False)) for p in parts) or None
    except ValueError:
        raise ValueError("invalid_ip") from None


class KeyIn(BaseModel):
    name: str = Field(min_length=3, max_length=100)
    allowed_ips: str | None = Field(default=None, max_length=500)

    _ips = field_validator("allowed_ips")(lambda cls, v: _ips(v))


def _out(k: ApiKey) -> KeyOut:
    return KeyOut(
        id=k.id,
        name=k.name,
        allowed_ips=k.allowed_ips,
        last_seen_at=k.last_seen_at,
        created_at=k.created_at,
    )


def _key(db: Session, key_id: int) -> ApiKey:
    k = db.get(ApiKey, key_id)
    if k is None or not k.active:
        raise HTTPException(404, "not_found")
    return k


@router.get("")
def list_keys(_: Staff = Depends(require("user.manage")), db: Session = Depends(get_db)) -> list[KeyOut]:
    keys = db.query(ApiKey).filter_by(active=True).order_by(ApiKey.name)
    return [_out(k) for k in keys]


@router.post("", status_code=201)
def create_key(
    body: KeyIn, staff: Staff = Depends(require("user.manage")), db: Session = Depends(get_db)
) -> KeyCreated:
    k, token = new_api_key(db, body.name.strip(), body.allowed_ips)
    record(db, action="API_KEY_CREATE", entity_type="api_key", entity_id=k.id, staff=staff, detail={"name": k.name})
    db.commit()
    return KeyCreated(**_out(k).model_dump(), key=token)


@router.put("/{key_id}")
def update_key(
    key_id: int, body: KeyIn, staff: Staff = Depends(require("user.manage")), db: Session = Depends(get_db)
) -> KeyOut:
    """Rename or change the allowed addresses."""
    k = _key(db, key_id)
    before = {"name": k.name, "allowed_ips": k.allowed_ips}
    k.name, k.allowed_ips = body.name.strip(), body.allowed_ips
    after = {"name": k.name, "allowed_ips": k.allowed_ips}
    changed = {f: after[f] for f in after if after[f] != before[f]}
    record(db, action="API_KEY_UPDATE", entity_type="api_key", entity_id=k.id, staff=staff, detail=changed)
    db.commit()
    return _out(k)


@router.delete("/{key_id}", status_code=204)
def delete_key(key_id: int, staff: Staff = Depends(require("user.manage")), db: Session = Depends(get_db)) -> None:
    """The key is refused at once; the visits it registered keep showing which system sent them."""
    k = _key(db, key_id)
    k.active = False
    record(db, action="API_KEY_DELETE", entity_type="api_key", entity_id=k.id, staff=staff, detail={"name": k.name})
    db.commit()
