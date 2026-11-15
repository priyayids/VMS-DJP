from datetime import datetime

from app.audit.models import AuditEvent
from app.audit.service import record
from app.auth.deps import load_staff
from app.visitors.models import Visitor
from tests.conftest import auth_header, make_user, make_visit

UTC_MIDNIGHT_WIB = "2026-10-20T17:00:00+00:00"  # = 2026-10-21 00:00 WIB


def test_audit_list_requires_permission(client, db):
    r = client.get("/api/v1/audit", headers=auth_header(make_user(db, "SEKSI_PKL")))
    assert r.status_code == 403


def test_audit_filters_by_date_and_action(client, db):
    admin = make_user(db)
    staff = load_staff(db, admin)
    record(db, action="APPROVE", entity_type="visit_request", entity_id=1, staff=staff)
    record(db, action="CREATE", entity_type="user", entity_id=2, staff=staff)
    db.add(
        AuditEvent(
            at=datetime.fromisoformat("2026-10-20T16:59:00+00:00"),
            actor_name="x",
            action="APPROVE",
            entity_type="visit_request",
        )
    )  # 23:59 WIB on the 20th
    db.add(
        AuditEvent(
            at=datetime.fromisoformat(UTC_MIDNIGHT_WIB), actor_name="x", action="APPROVE", entity_type="visit_request"
        )
    )  # 00:00 WIB on the 21st
    db.flush()
    h = auth_header(admin)
    body = client.get("/api/v1/audit", params={"action": "APPROVE"}, headers=h).json()
    assert {e["action"] for e in body["items"]} == {"APPROVE"} and body["total"] == 3
    on_21st = client.get("/api/v1/audit", params={"from": "2026-10-21", "to": "2026-10-21"}, headers=h).json()
    assert [e["at"][:19] for e in on_21st["items"]] == ["2026-10-20T17:00:00"]


def test_login_is_audited(client, db):
    u = make_user(db)
    client.post("/api/v1/auth/login", json={"username": u.username, "password": "secret-pass"})
    e = db.query(AuditEvent).filter_by(action="LOGIN", actor_user_id=u.id).one()
    assert e.actor_name == u.name


def test_failed_login_is_audited_without_password(client, db):
    client.post("/api/v1/auth/login", json={"username": "ghost", "password": "guess-123"})
    e = db.query(AuditEvent).filter_by(action="LOGIN_FAILED").one()
    assert e.detail == {"username": "ghost"} and e.ip == "testclient" and "guess-123" not in str(e.detail)


def test_audit_rows_carry_the_entity_name(client, db):
    admin = make_user(db)
    staff = load_staff(db, admin)
    visit = make_visit(db)
    record(db, action="APPROVE", entity_type="visit_request", entity_id=visit.id, staff=staff)
    record(db, action="UPDATE", entity_type="user", entity_id=admin.id, staff=staff)
    record(db, action="EXPORT", entity_type="report", entity_id=None, staff=staff)
    db.flush()
    items = client.get("/api/v1/audit", headers=auth_header(admin)).json()["items"]
    names = {e["entity_type"]: e["entity_name"] for e in items if e["action"] != "LOGIN"}
    assert names == {"visit_request": db.get(Visitor, visit.visitor_id).name, "user": admin.name, "report": None}
