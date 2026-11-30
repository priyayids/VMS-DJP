import os

OWNER = "postgresql+psycopg://vms:vms@127.0.0.1:55432"
APP = "postgresql+psycopg://vms_app:vms_app@127.0.0.1:55432"
TEST_DB = "vms_test"

os.environ.setdefault("VMS_JWT_SECRET", "x" * 32)
os.environ["VMS_DATABASE_URL"] = f"{APP}/{TEST_DB}"
os.environ["VMS_MIGRATION_DATABASE_URL"] = f"{OWNER}/{TEST_DB}"

from app.core.config import Settings  # noqa: E402

Settings.model_config["env_file"] = None  # a developer's backend/.env must not change what the suite tests

from datetime import date  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.db import get_db, get_engine  # noqa: E402
from app.core.schema_guard import alembic_config  # noqa: E402
from app.main import create_app  # noqa: E402


def recreate_database(name: str) -> str:
    """Drop and create `name` as the owner; returns its owner URL."""
    admin = create_engine(f"{OWNER}/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        c.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    return f"{OWNER}/{name}"


def migrate(url: str, target: str = "head", down: bool = False) -> None:
    cfg = alembic_config(url)
    (command.downgrade if down else command.upgrade)(cfg, target)


@pytest.fixture(scope="session", autouse=True)
def test_database():
    migrate(recreate_database(TEST_DB))
    yield
    get_engine().dispose()


@pytest.fixture
def db():
    """One app-role connection per test; everything the test (and the API) does is rolled back."""
    conn = get_engine().connect()
    outer = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    outer.rollback()
    conn.close()


@pytest.fixture
def client(db):
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as c:
        yield c


# ---------- factories ----------
from app.masters.models import Floor, VisitPurpose  # noqa: E402
from app.visitors.models import Visitor  # noqa: E402
from app.visits.models import VisitRequest  # noqa: E402

_seq = iter(range(1, 10**9))


def type_id(code: str) -> int:
    """The id of an identity type (tests name types by code for readability; the API takes ids)."""
    with get_engine().connect() as c:
        return c.execute(text("SELECT id FROM id_type WHERE code = :c"), {"c": code}).scalar_one()


def with_type_id(body: dict) -> dict:
    """A request body written with "id_type": "KTP" → "id_type_id": <id>, as the API expects."""
    if "id_type" in body:
        body = dict(body)
        body["id_type_id"] = type_id(body.pop("id_type"))
    return body


def make_visitor(db, **kw) -> Visitor:
    n = next(_seq)
    kw["id_type_id"] = type_id(kw.pop("id_type", "KTP"))
    defaults = {
        "id_number": f"{3174000000000000 + n}",
        "name": f"VISITOR {n}",
        "phone": "081234567890",
        "email": f"v{n}@contoh.co.id",
    }
    v = Visitor(**(defaults | kw))
    db.add(v)
    db.flush()
    return v


def make_visit(db, **kw) -> VisitRequest:
    if "visitor_id" not in kw:
        kw["visitor_id"] = make_visitor(db).id
    if "purpose_id" not in kw:
        p = VisitPurpose(name=f"Purpose {next(_seq)}")
        db.add(p)
        db.flush()
        kw["purpose_id"] = p.id
    if "floor_id" not in kw:
        f = Floor(name=f"Floor {next(_seq)}")
        db.add(f)
        db.flush()
        kw["floor_id"] = f.id
    kw.setdefault("ticket_code", f"T{next(_seq):07d}")
    kw.setdefault("start_date", date(2026, 10, 28))
    kw.setdefault("end_date", kw["start_date"])
    kw.setdefault("details", "Monitoring")
    v = VisitRequest(**kw)
    db.add(v)
    db.flush()
    return v


def client_for(app, db) -> TestClient:
    app.dependency_overrides[get_db] = lambda: db
    return TestClient(app)


def make_user(db, role_code: str = "SUPER_ADMIN", active: bool = True, password: str = "secret-pass", **kw):
    from app.auth.security import hash_password
    from app.cli import seed_defaults
    from app.rbac.models import Role
    from app.users.models import AppUser

    seed_defaults(db)
    role = db.query(Role).filter_by(code=role_code).one()
    n = next(_seq)
    kw.setdefault("username", f"user{n}")
    u = AppUser(name=f"User {n}", password_hash=hash_password(password), role_id=role.id, active=active, **kw)
    db.add(u)
    db.flush()
    return u


def auth_header(user) -> dict:
    from app.auth.security import issue_token

    return {"Authorization": f"Bearer {issue_token(user.id)}"}


def make_kiosk(db, name: str = "Kiosk Lobi") -> tuple:
    """Returns (KioskDevice, raw token)."""
    from app.cli import create_kiosk
    from app.kiosk.models import KioskDevice

    token = create_kiosk(db, name)
    return db.query(KioskDevice).order_by(KioskDevice.id.desc()).first(), token


@pytest.fixture(autouse=True)
def isolated_media(tmp_path_factory, monkeypatch):
    """Tests never touch the real media folder."""
    from app.core.config import get_settings

    path = tmp_path_factory.mktemp("media")
    monkeypatch.setattr(get_settings(), "media_dir", path)
    return path


def make_pending(db, kiosk_id: int, id_type: str = "KTP", source: str = "SCANNER", age_minutes: int = 0) -> str:
    """A pending ID image (synthetic JPEG) as /kiosk/ocr would leave it; returns its token."""
    import io
    import secrets
    from datetime import timedelta

    from PIL import Image

    from app.core import clock
    from app.documents import storage
    from app.documents.models import PendingDocument
    from app.visitors.models import id_type_id

    buf = io.BytesIO()
    Image.new("RGB", (100, 63), "white").save(buf, "JPEG")
    token = secrets.token_urlsafe(32)
    key = f"pending/{token}.jpg"
    storage.write(key, buf.getvalue())
    p = PendingDocument(
        token=token,
        kiosk_id=kiosk_id,
        id_type_id=id_type_id(db, id_type),  # via the given session: the e2e scripts use their own database
        source=source,
        sha256=storage.sha256(buf.getvalue()),
        storage_key=key,
        width=100,
        height=63,
        ocr={"fields": {}, "confidence": {}, "warnings": []},
    )
    db.add(p)
    db.flush()
    if age_minutes:
        p.created_at = clock.now() - timedelta(minutes=age_minutes)
        db.flush()
    return token


@pytest.fixture(autouse=True)
def forget_building_settings():
    """The Kartu Visitor page's settings are cached per worker: a test's save must not leak into the next test."""
    from app.building import config

    config.forget()
    yield
    config.forget()


@pytest.fixture(autouse=True)
def clear_rate_limits():
    """Rate-limit counters use their own connection (outside the per-test rollback): start each test clean."""
    yield
    with get_engine().begin() as c:
        c.execute(text("DELETE FROM rate_limit"))
