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
