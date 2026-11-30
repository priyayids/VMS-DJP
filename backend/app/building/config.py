"""Where the Kartu Visitor settings come from. .env wins: while it sets the building database (VMS_BUILDING_DB_URL
or VMS_BUILDING_DB_HOST), every VMS_BUILDING_* value is read from it and the admin page is read only. Otherwise the
admin page's row (building_setting) applies, its passwords and SFTP key encrypted under VMS_SETTINGS_KEY."""

import base64
import hashlib
import time

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.building.models import BuildingSetting
from app.core.config import Settings, get_settings
from app.core.db import get_engine

# shortcut: each API worker re-reads the row at most this often, so a save reaches the others within 10 s
_TTL = 10.0
_cache: tuple[float, dict[str, object]] | None = None


def env_controlled() -> bool:
    return bool(get_settings().building_db_url)


def _fernet() -> Fernet | None:
    key = get_settings().settings_key
    if len(key) < 32:
        return None
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))


def can_encrypt() -> bool:
    return _fernet() is not None


def encrypt(value: str) -> str:
    f = _fernet()
    if f is None:
        raise RuntimeError("VMS_SETTINGS_KEY is not set")
    return f.encrypt(value.encode()).decode()


def decrypt(token: str | None) -> str | None:
    """None when empty, or unreadable because VMS_SETTINGS_KEY is missing or changed: the page asks again."""
    f = _fernet()
    if not token or f is None:
        return None
    try:
        return f.decrypt(token.encode()).decode()
    except InvalidToken:
        return None


def page_values(row: BuildingSetting | None) -> dict[str, object]:
    """The page's row as settings. An empty page field keeps the .env value (e.g. the media folder production
    mounts); no database host turns Kartu Visitor off."""
    if row is None or not row.db_host:
        return {"building_db_url": None}
    url = URL.create("mysql+pymysql", row.db_user, decrypt(row.db_password), row.db_host, row.db_port or 3306,
                     row.db_name or "vms_kpdjpnew", {"charset": "latin1"})  # fmt: skip
    page = {
        "building_db_url": url.render_as_string(hide_password=False),
        "building_area_id": row.area_code,
        "building_instansi_id": row.instansi_code,
        "building_badge_prefix": row.badge_prefix,
        "building_media_mode": row.media_mode,
        "building_media_url": row.media_url,
        "building_media_dir": row.media_dir,
        "building_sftp_host": row.sftp_host,
        "building_sftp_port": row.sftp_port,
        "building_sftp_user": row.sftp_user,
        "building_sftp_password": decrypt(row.sftp_password),
        "building_sftp_key": decrypt(row.sftp_key),
        "building_sftp_dir": row.sftp_dir,
        "building_sftp_host_key": row.sftp_host_key,
    }
    return {k: v for k, v in page.items() if v not in (None, "")}


def settings() -> Settings:
    """The Kartu Visitor settings in force now (.env, or the admin page's row)."""
    global _cache
    if env_controlled():
        return get_settings()
    if not (_cache and time.monotonic() - _cache[0] < _TTL):
        try:
            with Session(get_engine()) as db:
                _cache = (time.monotonic(), page_values(db.get(BuildingSetting, 1)))
        except SQLAlchemyError:  # our database down or not migrated (check-building runs without it): .env only
            return get_settings()
    return get_settings().model_copy(update=_cache[1])


def saved(row: BuildingSetting) -> None:
    """Applies a just-saved row in this worker at once (the others follow within _TTL)."""
    global _cache
    _cache = (time.monotonic(), page_values(row))


def forget() -> None:
    global _cache
    _cache = None
