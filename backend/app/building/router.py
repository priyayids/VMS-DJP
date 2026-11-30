"""Admin: Kartu Visitor settings (Pengguna & Role → Kartu Visitor). Same power as managing accounts and API keys:
user.manage. Read only while .env sets the building database. Passwords and the SFTP key are write-only: the page
only learns whether one is stored."""

from datetime import datetime
from typing import Literal

import paramiko
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import Staff
from app.building import config
from app.building.models import BuildingSetting
from app.building.source import diagnose, load_key
from app.core import clock
from app.core.config import get_settings
from app.core.db import get_db
from app.rbac.deps import require
from app.users.models import AppUser

router = APIRouter(prefix="/building-settings", tags=["building-settings"])

HOST = r"^[A-Za-z0-9.\-]+$"  # a name or an IP, no scheme or port
PLAIN = ("db_host", "db_port", "db_name", "db_user", "area_code", "instansi_code", "badge_prefix", "media_mode",
         "media_url", "media_dir", "sftp_host", "sftp_port", "sftp_user", "sftp_dir", "sftp_host_key")  # fmt: skip
SECRETS = ("db_password", "sftp_password", "sftp_key")
SecretState = Literal["set", "unreadable", "empty"]


class Values(BaseModel):
    db_host: str | None = Field(None, max_length=255, pattern=HOST)
    db_port: int | None = Field(None, ge=1, le=65535)
    db_name: str | None = Field(None, max_length=64, pattern=r"^[A-Za-z0-9_$\-]+$")
    db_user: str | None = Field(None, max_length=64)
    area_code: str | None = Field(None, max_length=32)
    instansi_code: str | None = Field(None, max_length=32)
    badge_prefix: str | None = Field(None, max_length=10)
    media_mode: Literal["http", "file", "inline", "sftp"] | None = None
    media_url: str | None = Field(None, max_length=255, pattern=r"^https?://\S+$")
    media_dir: str | None = Field(None, max_length=255)
    sftp_host: str | None = Field(None, max_length=255, pattern=HOST)
    sftp_port: int | None = Field(None, ge=1, le=65535)
    sftp_user: str | None = Field(None, max_length=64)
    sftp_dir: str | None = Field(None, max_length=255)
    sftp_host_key: str | None = Field(None, max_length=100, pattern=r"^SHA256:[A-Za-z0-9+/=]+$")


class SettingsIn(Values):
    """Empty text clears a value. Secrets: leave out (null) to keep the stored one, "" to remove it."""

    model_config = ConfigDict(str_strip_whitespace=True)

    db_password: str | None = Field(None, max_length=200)
    sftp_password: str | None = Field(None, max_length=200)
    sftp_key: str | None = Field(None, max_length=20_000)


class SettingsOut(BaseModel):
    source: Literal["env", "page"]  # env: .env sets the building database and the page is read only
    can_encrypt: bool  # VMS_SETTINGS_KEY is set, so passwords can be saved
    values: Values
    secrets: dict[str, SecretState]
    updated_at: datetime | None
    updated_by: str | None


class Step(BaseModel):
    passed: bool | None  # None: information only
    what: str
    detail: str


def _state(token: str | None) -> SecretState:
    if not token:
        return "empty"
    return "set" if config.decrypt(token) is not None else "unreadable"


def _from_env() -> SettingsOut:
    s = get_settings()
    url = make_url(s.building_db_url or "")
    values = Values.model_construct(
        db_host=url.host, db_port=url.port, db_name=url.database, db_user=url.username,
        area_code=s.building_area_id, instansi_code=s.building_instansi_id, badge_prefix=s.building_badge_prefix,
        media_mode=s.building_media_mode, media_url=s.building_media_url, media_dir=s.building_media_dir,
        sftp_host=s.building_sftp_host, sftp_port=s.building_sftp_port, sftp_user=s.building_sftp_user,
        sftp_dir=s.building_sftp_dir, sftp_host_key=s.building_sftp_host_key,
    )  # fmt: skip
    secrets: dict[str, SecretState] = {
        "db_password": "set" if url.password else "empty",
        "sftp_password": "set" if s.building_sftp_password else "empty",
        "sftp_key": "set" if s.building_sftp_key or s.building_sftp_key_path else "empty",
    }
    return SettingsOut(source="env", can_encrypt=config.can_encrypt(), values=values, secrets=secrets,
                       updated_at=None, updated_by=None)  # fmt: skip


def _out(db: Session) -> SettingsOut:
    if config.env_controlled():
        return _from_env()
    row = db.get(BuildingSetting, 1)
    if row is None:
        return SettingsOut(source="page", can_encrypt=config.can_encrypt(), values=Values.model_construct(),
                           secrets=dict.fromkeys(SECRETS, "empty"), updated_at=None, updated_by=None)  # fmt: skip
    by = db.get(AppUser, row.updated_by_id) if row.updated_by_id else None
    return SettingsOut(
        source="page",
        can_encrypt=config.can_encrypt(),
        values=Values.model_construct(**{f: getattr(row, f) for f in PLAIN}),
        secrets={f: _state(getattr(row, f)) for f in SECRETS},
        updated_at=row.updated_at,
        updated_by=by.name if by else None,
    )


@router.get("")
def get_building_settings(_: Staff = Depends(require("user.manage")), db: Session = Depends(get_db)) -> SettingsOut:
    return _out(db)


@router.put("")
def update_building_settings(
    body: SettingsIn, staff: Staff = Depends(require("user.manage")), db: Session = Depends(get_db)
) -> SettingsOut:
    if config.env_controlled():
        raise HTTPException(409, "env_controlled")
    if any(getattr(body, f) for f in SECRETS) and not config.can_encrypt():
        raise HTTPException(422, "settings_key_missing")
    if body.db_host and not body.db_user:
        raise HTTPException(422, "db_user_required")
    row = db.get(BuildingSetting, 1) or BuildingSetting(id=1)
    if body.sftp_key:
        passphrase = body.sftp_password if body.sftp_password is not None else config.decrypt(row.sftp_password)
        try:
            load_key(body.sftp_key, passphrase or None)
        except paramiko.PasswordRequiredException:
            raise HTTPException(422, "sftp_key_needs_passphrase") from None
        except paramiko.SSHException:
            raise HTTPException(422, "invalid_sftp_key") from None

    changed: dict[str, object] = {}
    for f in PLAIN:
        new = getattr(body, f)
        new = None if new == "" else new
        if getattr(row, f) != new:
            setattr(row, f, new)
            changed[f] = new
    for f in SECRETS:
        new = getattr(body, f)
        if new is None:
            continue  # kept
        setattr(row, f, config.encrypt(new) if new else None)
        changed[f] = "diubah" if new else "dihapus"  # never the value itself
    row.updated_by_id = staff.id
    db.add(row)
    if changed:
        record(db, action="BUILDING_SETTINGS_UPDATE", entity_type="building_setting", entity_id=1, staff=staff,
               detail=changed)  # fmt: skip
    db.commit()
    config.saved(row)
    return _out(db)


@router.post("/test")
def test_building_settings(_: Staff = Depends(require("user.manage"))) -> list[Step]:
    """The connection test of `vms-admin check-building`, on the settings in force (save first)."""
    return [Step(passed=p, what=w, detail=d) for p, w, d in diagnose(clock.today())]
