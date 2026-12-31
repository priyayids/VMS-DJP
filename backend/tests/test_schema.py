from datetime import date

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from app.audit.models import AuditEvent
from app.core import clock
from app.core.schema_guard import SchemaOutOfDate, check_schema, head_revision
from app.visits.models import Attendance
from tests.conftest import make_visit, make_visitor, migrate, recreate_database


def test_upgrade_downgrade_upgrade():
    url = recreate_database("vms_test_mig")
    migrate(url)
    migrate(url, "base", down=True)
    migrate(url)


def test_0019_keeps_a_page_only_kartu_visitor_connection(monkeypatch):
    from app.core.config import get_settings

    url = recreate_database("vms_test_mig")
    migrate(url, "0018")
    engine = create_engine(url)
    with engine.begin() as c:
        c.execute(text("INSERT INTO building_setting (id, db_host) VALUES (1, '10.0.0.5')"))
    monkeypatch.setenv("VMS_BUILDING_DB_URL", "")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="building-setup"):
        migrate(url)  # saved only on the page: would switch Kartu Visitor off
    monkeypatch.delenv("VMS_BUILDING_DB_URL")
    monkeypatch.setenv("VMS_BUILDING_DB_HOST", "10.0.0.5")
    monkeypatch.setenv("VMS_BUILDING_DB_USER", "vms_ro")
    get_settings.cache_clear()
    migrate(url)  # the update copied it into .env first
    with engine.connect() as c:
        assert c.execute(text("SELECT to_regclass('building_setting')")).scalar() is None
    engine.dispose()
    get_settings.cache_clear()


def test_check_schema_detects_stale_db():
    url = recreate_database("vms_test_mig")
    engine = create_engine(url)
    with pytest.raises(SchemaOutOfDate):
        check_schema(engine)  # empty db: no revision
    migrate(url)
    check_schema(engine)  # at head: no error
    engine.dispose()


def test_one_open_attendance_per_visit(db):
    v = make_visit(db)
    db.add_all(
        [
            Attendance(visit_request_id=v.id, checked_in_at=clock.now()),
            Attendance(visit_request_id=v.id, checked_in_at=clock.now()),
        ]
    )
    with pytest.raises(IntegrityError):
        db.flush()


def test_ticket_code_unique(db):
    make_visit(db, ticket_code="ABCD2345")
    with pytest.raises(IntegrityError):
        make_visit(db, ticket_code="ABCD2345")


def test_visit_dates_check(db):
    with pytest.raises(IntegrityError):
        make_visit(db, start_date=date(2026, 10, 29), end_date=date(2026, 10, 28))


def test_visitor_id_unique_only_when_live(db):
    a = make_visitor(
        db,
    )
    a.id_number = "3174012345670001"
    db.flush()
    nested = db.begin_nested()
    with pytest.raises(IntegrityError):
        b = make_visitor(db)
        b.id_number = "3174012345670001"
        db.flush()
    nested.rollback()
    a.deleted_at = clock.now()
    db.flush()
    c = make_visitor(db)
    c.id_number = "3174012345670001"
    db.flush()
    for _ in range(2):
        n = make_visitor(db)
        n.id_number = None
    db.flush()


def test_app_role_cannot_update_or_delete_audit(db):
    db.add(AuditEvent(actor_name="test", action="CREATE", entity_type="x"))
    db.flush()
    for stmt in ("UPDATE audit_event SET action = 'X'", "DELETE FROM audit_event"):
        nested = db.begin_nested()
        with pytest.raises(ProgrammingError, match="permission denied"):
            db.execute(text(stmt))
        nested.rollback()


def test_version_reports_schema_revision(client):
    assert client.get("/api/version").json()["schema_revision"] == head_revision()


def test_usernames_unique_case_insensitive_but_distinct_names_allowed(db):
    from app.rbac.models import Role
    from app.users.models import AppUser

    role = Role(code="R", name="R")
    db.add(role)
    db.flush()
    db.add_all([AppUser(username=u, name=u, password_hash="x", role_id=role.id) for u in ("alice", "bob")])
    db.flush()  # the draft migration's lower('username') constant index made this fail
    db.add(AppUser(username="ALICE", name="a", password_hash="x", role_id=role.id))
    with pytest.raises(IntegrityError):
        db.flush()


def test_all_keys_are_bigint(db):  # request_id is the X-Request-ID text, not a key
    rows = db.execute(
        text("""
        SELECT table_name, column_name, data_type FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name <> 'alembic_version'
          AND (column_name = 'id' OR column_name LIKE '%\\_id') AND column_name NOT IN ('legacy_id', 'request_id')
          AND data_type <> 'bigint'
    """)
    ).all()
    assert rows == []


def test_migration_matches_models():
    from alembic.autogenerate import compare_metadata
    from alembic.runtime.migration import MigrationContext

    import app.models  # noqa: F401
    from app.core.db import Base

    url = recreate_database("vms_test_mig")
    migrate(url)
    engine = create_engine(url)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    engine.dispose()
    assert diff == []


def test_tables_created_by_later_migrations_are_granted_to_app_role():
    url = recreate_database("vms_test_mig")
    migrate(url)
    owner = create_engine(url)
    with owner.begin() as c:
        c.execute(text("CREATE TABLE later_table (id bigint)"))
    owner.dispose()
    app = create_engine(url.replace("vms:vms@", "vms_app:vms_app@"))
    with app.connect() as c:
        assert c.execute(text("SELECT count(*) FROM later_table")).scalar() == 0
    app.dispose()
