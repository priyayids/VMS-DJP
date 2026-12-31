"""Run by apply-update.ps1 with the OLD backend (before it is replaced), in the program folder (where .env is).

Kartu Visitor settings saved on the old admin page (table building_setting, secrets encrypted under VMS_SETTINGS_KEY)
are written into .env as VMS_BUILDING_*: the new version reads them from .env only. Prints one status word:
  env      .env already sets the building database: nothing changed
  none     nothing saved on the page: Kartu Visitor stays off, nothing changed
  copied   values written to .env (the SFTP key to building-keys\\building_sftp_key), then read back and compared
Exit 1, with the reason on stderr, when a value cannot be read or does not read back the same: the caller then puts
the previous .env back and stops."""

import sys
from pathlib import Path

from sqlalchemy.orm import Session

from app.building import config
from app.building.models import BuildingSetting
from app.core.config import get_settings
from app.core.db import get_engine


def fail(msg: str) -> None:
    print(f"{msg}; set Kartu Visitor with: vms.ps1 building-setup", file=sys.stderr)
    sys.exit(1)


if config.env_controlled():
    print("env")
    sys.exit(0)
with Session(get_engine()) as db:
    row = db.get(BuildingSetting, 1)
if row is None or not row.db_host:
    print("none")
    sys.exit(0)


def secret(name: str) -> str | None:
    token = getattr(row, name)
    value = config.decrypt(token)
    if token and value is None:
        fail(f"cannot decrypt the saved {name} (VMS_SETTINGS_KEY changed?)")
    return value


# Same names vms.ps1 building-setup writes; empty page fields are left out so .env defaults still apply.
values = {
    "building_db_host": row.db_host,
    "building_db_port": row.db_port,
    "building_db_name": row.db_name,
    "building_db_user": row.db_user,
    "building_db_password": secret("db_password"),
    "building_area_id": row.area_code,
    "building_instansi_id": row.instansi_code,
    "building_badge_prefix": row.badge_prefix,
    "building_media_mode": row.media_mode,
    "building_media_url": row.media_url,
    "building_media_dir": row.media_dir,
    "building_sftp_host": row.sftp_host,
    "building_sftp_port": row.sftp_port,
    "building_sftp_user": row.sftp_user,
    "building_sftp_password": secret("sftp_password"),
    "building_sftp_dir": row.sftp_dir,
    "building_sftp_host_key": row.sftp_host_key,
}
values = {k: str(v) for k, v in values.items() if v not in (None, "")}
key = secret("sftp_key")
if key:
    keyfile = Path("building-keys") / "building_sftp_key"
    keyfile.parent.mkdir(exist_ok=True)
    keyfile.write_text(key.replace("\r\n", "\n").strip() + "\n", encoding="ascii")
    values["building_sftp_key_path"] = str(keyfile.resolve())
for k, v in values.items():
    if any(c in v for c in "\r\n\"'#\\ ") and k != "building_sftp_key_path":
        fail(f"{k} has a character .env cannot hold unquoted")

env = Path(".env")
names = {f"VMS_{k.upper()}" for k in values}
kept = [ln for ln in env.read_text(encoding="utf-8-sig").splitlines() if ln.split("=", 1)[0].strip() not in names]
kept.append("# Kartu Visitor, copied from the old admin page by the 2026-12-31 update")
kept += [f"VMS_{k.upper()}={v}" for k, v in values.items()]
env.write_text("\n".join(kept) + "\n", encoding="ascii")

get_settings.cache_clear()
s = get_settings()
for k, v in values.items():
    if str(getattr(s, k)) != v:
        fail(f".env does not read back {k} as saved")
if not config.env_controlled():
    fail(".env still sets no building database")
print("copied")
