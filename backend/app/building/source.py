"""Reads the building-floor VMS database (MariaDB, `vms_kpdjpnew`). Read only, on three levels: the account must be
SELECT-only (the real guarantee), every session is set READ ONLY, and this module holds the only query.
Their schema and our mock: deploy/dev/building-db/."""

import base64
import io
import posixpath
import re
import socket
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

import paramiko
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from app.building.config import settings

# Badges are handed back and reused: only today's visit that has not checked out belongs to the visitor at the kiosk.
# "Not checked out" = the zero date (NOT NULL column), seen on site 2026-12-11. Badges are zero-padded ("VST-0016")
# but the visitor types "16": the number after the prefix is compared without its leading zeros.
_ACTIVE_VISIT = """
SELECT visitor_identitynumber, visitor_fullname, visitor_phone, visitor_company, visitor_imgktp, visitor_imgreal
FROM sets_transvisitor
WHERE LEFT(visitor_numbadge, :plen) = :prefix
AND TRIM(LEADING '0' FROM SUBSTRING(visitor_numbadge, :plen + 1)) = :digits
AND visitor_date = :today AND visitor_checkOut = '0000-00-00 00:00:00'
{filters}
ORDER BY visitorID DESC LIMIT 1
"""
# their stored paths carry the visitor's name: "dir_uploads/visitor/area_3/webcam/KHAR'-6b1b74d68808a.png"
_MEDIA_PATH = re.compile(r"^/?[A-Za-z0-9_/.,'() -]{1,250}$")
MAX_IMAGE_BYTES = 3 * 1024 * 1024


@dataclass
class BuildingVisit:
    id_number: str
    name: str
    phone: str
    company: str
    id_card_path: str
    face_path: str


def enabled() -> bool:
    return bool(settings().building_db_url)


def _engine() -> Engine:
    return _engine_for(settings().building_db_url or "")


@lru_cache(maxsize=4)  # one pool per URL: a changed setting gets a new pool, the old one stops being used
def _engine_for(url: str) -> Engine:
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=600,
        hide_parameters=True,  # their visitors' data stays out of our logs too
        connect_args={"init_command": "SET SESSION TRANSACTION READ ONLY", "connect_timeout": 3, "read_timeout": 5},
    )


def active_visit(number: str, today: date) -> BuildingVisit | None:
    """Today's open visit on badge <prefix><number> in the DJP section; None when there is none."""
    s = settings()
    prefix = s.building_badge_prefix
    params: dict[str, str | int | date] = {"prefix": prefix, "plen": len(prefix), "digits": number.lstrip("0"),
                                           "today": today}  # fmt: skip
    filters = ""
    if s.building_area_id:
        filters += " AND visitor_areaID = :area"
        params["area"] = s.building_area_id
    if s.building_instansi_id:
        filters += " AND visitor_instancID = :instansi"
        params["instansi"] = s.building_instansi_id
    with _engine().connect() as c:
        row = c.execute(text(_ACTIVE_VISIT.format(filters=filters)), params).first()
    if row is None:
        return None
    visit = BuildingVisit(*(str(v or "").strip() for v in row))
    visit.id_card_path = card_path(visit.id_card_path, visit.face_path)
    return visit


def card_path(card: str, face: str) -> str:
    """Their visitor_imgktp holds only the file name ("-47FLxwMXRJ.jpg"); the file is in the "card" folder beside
    the face photo's folder: dir_uploads/visitor/area_3/{webcam,card}/ (seen on site 2026-12-11)."""
    # shortcut: no face path, no folder to borrow; a card setting would be needed if that case shows up
    if not card or "/" in card or "/" not in face:
        return card
    return posixpath.join(posixpath.dirname(posixpath.dirname(face)), "card", card)


MEDIA_MODES = ("http", "file", "inline", "sftp")  # VMS_BUILDING_MEDIA_MODE


def fetch_image(value: str, mode: str | None = None) -> bytes | None:
    """The image behind one of their stored image values, by VMS_BUILDING_MEDIA_MODE (or `mode`); None when it
    cannot be had. Path modes accept only a plain relative path, so a value in their database cannot point us at
    another host or outside the media folder."""
    mode = mode or settings().building_media_mode
    try:
        if mode == "inline":
            data = _inline(value)
        elif not _MEDIA_PATH.fullmatch(value) or ".." in value:
            return None
        else:
            data = {"http": _http, "file": _file, "sftp": _sftp}[mode](value.lstrip("/"))
    except (OSError, ValueError, paramiko.SSHException):  # unreachable, missing, refused, timeouts, bad data
        return None
    return data if data is not None and len(data) <= MAX_IMAGE_BYTES else None


def _http(path: str) -> bytes | None:
    base = settings().building_media_url
    if not base:
        return None
    # URLError, HTTPError and timeouts are OSError; ValueError: a URL http.client cannot encode
    with urllib.request.urlopen(f"{base.rstrip('/')}/{urllib.parse.quote(path)}", timeout=5) as r:
        return r.read(MAX_IMAGE_BYTES + 1)


def _file(path: str) -> bytes | None:
    base = settings().building_media_dir
    if not base:
        return None
    with open(Path(base) / path, "rb") as f:
        return f.read(MAX_IMAGE_BYTES + 1)


def _inline(value: str) -> bytes | None:
    """The column holds the image itself: base64, optionally as a data: URL."""
    value = value.strip()
    if value.startswith("data:"):
        value = value.partition(",")[2]
    if not value or len(value) > MAX_IMAGE_BYTES * 4 // 3 + 4:
        return None
    return base64.b64decode("".join(value.split()), validate=True)  # binascii.Error is a ValueError


class _PinnedHostKey(paramiko.MissingHostKeyPolicy):
    """Accepts their server's key only when it matches VMS_BUILDING_SFTP_HOST_KEY; any key while that is empty."""

    def missing_host_key(self, client, hostname, key):  # noqa: ANN001  # paramiko's signature
        pinned = settings().building_sftp_host_key
        # shortcut: unpinned accepts any key (setup has no known_hosts); pin the fingerprint check-building shows
        if pinned and key.fingerprint != pinned.strip():
            raise paramiko.SSHException(f"host key {key.fingerprint} is not the pinned {pinned}")


def _sftp_host() -> str | None:
    s = settings()
    return s.building_sftp_host or (make_url(s.building_db_url).host if s.building_db_url else None)


def _sftp(path: str) -> bytes | None:
    s = settings()
    host = _sftp_host()
    if not (host and s.building_sftp_user):
        return None
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(_PinnedHostKey())
    passphrase = s.building_sftp_password or None
    pkey = load_key(s.building_sftp_key, passphrase) if s.building_sftp_key else None
    key = None if pkey else s.building_sftp_key_path or None
    try:
        # shortcut: one SSH login per image (two per lookup, well under a second on the LAN); pool it if that shows
        client.connect(
            host,
            s.building_sftp_port,
            s.building_sftp_user,
            password=None if pkey or key else passphrase,
            pkey=pkey,
            key_filename=key,
            passphrase=passphrase if key else None,
            timeout=5,
            banner_timeout=5,
            auth_timeout=5,
            allow_agent=False,
            look_for_keys=False,
        )
        with client.open_sftp() as sftp, sftp.open(posixpath.join(s.building_sftp_dir, path), "rb") as f:
            return f.read(MAX_IMAGE_BYTES + 1)
    finally:
        client.close()


def load_key(text_: str, passphrase: str | None) -> paramiko.PKey:
    """A private key from its text (OpenSSH or PEM). SSHException when it is not one, or the passphrase is wrong."""
    for kind in (paramiko.Ed25519Key, paramiko.ECDSAKey, paramiko.RSAKey):
        try:
            return kind.from_private_key(io.StringIO(text_), password=passphrase)
        except paramiko.PasswordRequiredException:
            raise
        except (paramiko.SSHException, ValueError):
            continue
    raise paramiko.SSHException("not a private key, or a wrong passphrase")


def sftp_host_key() -> str | None:
    """Their SFTP server's key fingerprint (SHA256:...), to pin; None when it cannot be reached."""
    host = _sftp_host()
    if not host:
        return None
    try:
        t = paramiko.Transport(socket.create_connection((host, settings().building_sftp_port), timeout=5))
    except OSError:
        return None
    try:
        t.banner_timeout = 5
        t.start_client(timeout=5)
        return t.get_remote_server_key().fingerprint
    except (OSError, paramiko.SSHException):
        return None
    finally:
        t.close()


# Connection test for setup (`vms-admin check-building`): read only like the rest, and it shows only codes, counts and
# badge numbers, never a visitor's name or ID number. The values it lists are what the VMS_BUILDING_* settings need.
_DIAGNOSTICS = {
    "grants": "SHOW GRANTS FOR CURRENT_USER()",
    "today": "SELECT visitor_areaID, visitor_instancID, COUNT(*) FROM sets_transvisitor WHERE visitor_date = :today "
    "GROUP BY visitor_areaID, visitor_instancID ORDER BY COUNT(*) DESC LIMIT 10",
    "badges": "SELECT DISTINCT visitor_numbadge FROM sets_transvisitor WHERE visitor_date = :today "
    "ORDER BY visitor_numbadge LIMIT 8",
    "checkout": "SELECT CAST(visitor_checkOut AS CHAR), COUNT(*) FROM sets_transvisitor WHERE visitor_date = :today "
    "GROUP BY visitor_checkOut ORDER BY COUNT(*) DESC LIMIT 3",
    "image": "SELECT visitor_imgreal FROM sets_transvisitor WHERE visitor_date = :today AND visitor_imgreal <> '' "
    "ORDER BY visitorID DESC LIMIT 1",
}
_LAYOUT = (
    "SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_KEY FROM information_schema.COLUMNS "
    "WHERE TABLE_SCHEMA = DATABASE() ORDER BY TABLE_NAME, ORDINAL_POSITION"
)


def table_layout() -> list[tuple[str, ...]]:
    """Their schema as (table, column, type, nullable, key) rows, no data: taken home from the one site visit."""
    with _engine().connect() as c:
        return [tuple(str(v) for v in r) for r in c.execute(text(_LAYOUT))]


_WRITE = re.compile(r"\b(INSERT|UPDATE|DELETE|ALTER|DROP|CREATE|ALL PRIVILEGES)\b", re.I)


def diagnose(today: date) -> list[tuple[bool | None, str, str]]:
    """Steps as (passed, what, detail); None = information only. Stops at the first failed connection step."""
    s = settings()
    if not s.building_db_url:
        return [(False, "VMS_BUILDING_DB_URL", "not set: Kartu Visitor is off")]
    url = make_url(s.building_db_url)
    steps: list[tuple[bool | None, str, str]] = [
        (None, "Database", f"{url.drivername}://{url.username}@{url.host}:{url.port or 3306}/{url.database}"),
        (None, "Filters", f"area={s.building_area_id or '(none)'} instansi={s.building_instansi_id or '(none)'} "
         f"badge prefix={s.building_badge_prefix!r}"),
    ]  # fmt: skip
    try:
        socket.create_connection((url.host or "", url.port or 3306), timeout=3).close()
        steps.append((True, "Network", "port reachable"))
    except OSError as e:
        return [*steps, (False, "Network", f"cannot reach {url.host}:{url.port or 3306} ({e})")]
    try:
        with _engine().connect() as c:
            c.execute(text("SELECT 1"))
            steps.append((True, "Login", "connected, session is READ ONLY"))
            grants = [str(r[0]).split(" TO ")[0] for r in c.execute(text(_DIAGNOSTICS["grants"]))]
            writes = sorted({w.upper() for g in grants for w in _WRITE.findall(g)})
            rights = "SELECT only"
            if writes:
                rights = f"can also {', '.join(writes)}: ask the vendor for a SELECT-only account"
            steps.append((not writes, "Account rights", rights))
            rows = c.execute(text(_DIAGNOSTICS["today"]), {"today": today}).all()
            steps.append((bool(rows), "Visits today", ", ".join(f"area {a} / instansi {i}: {n}" for a, i, n in rows)
                          or "none yet today (check again during office hours)"))  # fmt: skip
            badges = [str(r[0]) for r in c.execute(text(_DIAGNOSTICS["badges"]), {"today": today})]
            steps.append((None, "Badge numbers today", ", ".join(badges) or "-"))
            marks = c.execute(text(_DIAGNOSTICS["checkout"]), {"today": today}).all()
            steps.append((None, "visitor_checkOut values", ", ".join(f"{v} ({n})" for v, n in marks) or "-"))
            image = c.execute(text(_DIAGNOSTICS["image"]), {"today": today}).scalar()
    except Exception as e:  # driver errors carry the server's message (wrong password, unknown database, ...)
        return [*steps, (False, "Database", str(e).splitlines()[0][:200])]
    if not image:
        return [*steps, (None, "Images", "no image value today to test with (check again during office hours)")]
    return steps + _diagnose_images(str(image))


def _diagnose_images(value: str) -> list[tuple[bool | None, str, str]]:
    """Tries every image mode on one of today's values, so setup can pick the one that works on site."""
    s = settings()
    rel = value.lstrip("/")
    shown = value if len(value) <= 80 else f"{value[:60]}... ({len(value)} characters)"
    steps: list[tuple[bool | None, str, str]] = [(None, "Image value", shown)]
    where = {
        "http": s.building_media_url and f"{s.building_media_url.rstrip('/')}/{rel}",
        "file": s.building_media_dir and str(Path(s.building_media_dir) / rel),
        "inline": "the value itself as base64",
        "sftp": s.building_sftp_user
        and f"sftp://{s.building_sftp_user}@{_sftp_host()}:{s.building_sftp_port}"
        f"{posixpath.join(s.building_sftp_dir, rel)}",
    }
    needs = {"http": "VMS_BUILDING_MEDIA_URL", "file": "VMS_BUILDING_MEDIA_DIR", "sftp": "VMS_BUILDING_SFTP_USER"}
    working = []
    for mode in MEDIA_MODES:
        label = f"Images: {mode}" + (" (in use)" if mode == s.building_media_mode else "")
        if not where[mode]:
            steps.append((None, label, f"not set up ({needs[mode]} empty)"))
            continue
        ok = fetch_image(value, mode) is not None
        working += [mode] if ok else []
        steps.append((ok if mode == s.building_media_mode else (ok or None), label,
                      f"{'works' if ok else 'nothing'}: {where[mode]}"))  # fmt: skip
    if s.building_sftp_user:
        key = sftp_host_key()
        pin = (s.building_sftp_host_key or "").strip()
        note = ("set VMS_BUILDING_SFTP_HOST_KEY to this to pin it" if not pin else "pinned" if key == pin
                else f"NOT the pinned {pin}: images refused until their IT confirms the new key")  # fmt: skip
        wrong = bool(key and pin and key != pin)
        steps.append((False if wrong else None, "SFTP host key", f"{key} ({note})" if key else "server not reachable"))
    if s.building_media_mode not in working:
        hint = f"set VMS_BUILDING_MEDIA_MODE={working[0]}" if working else "the kiosk photographs the card instead"
        steps.append((None, "Images", f"the mode in use gets nothing: {hint}"))
    return steps
