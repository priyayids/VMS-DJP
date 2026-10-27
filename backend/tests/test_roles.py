from app.audit.models import AuditEvent
from app.rbac.models import Role
from tests.conftest import auth_header, make_user


def role_id(db, code):
    return db.query(Role).filter_by(code=code).one().id


def test_role_endpoints_require_role_manage(client, db):
    h = auth_header(make_user(db, "SEKSI_PKL"))
    assert client.get("/api/v1/roles", headers=h).status_code == 403
    assert client.get("/api/v1/permissions", headers=h).status_code == 403


def test_role_update_replaces_grants_and_audits(client, db):
    h = auth_header(make_user(db))
    rid = role_id(db, "SECURITY")
    r = client.put(
        f"/api/v1/roles/{rid}", headers=h, json={"name": "Security", "permissions": ["visit.checkin", "report.export"]}
    )
    assert r.status_code == 200
    assert sorted(r.json()["permissions"]) == ["report.export", "visit.checkin"]
    e = db.query(AuditEvent).filter_by(entity_type="role", entity_id=rid).one()
    assert e.detail == {"added": ["report.export"], "removed": ["visit.checkout"]}


def test_create_role(client, db):
    h = auth_header(make_user(db))
    r = client.post(
        "/api/v1/roles", headers=h, json={"code": "AUDITOR", "name": "Auditor", "permissions": ["audit.view"]}
    )
    assert r.status_code == 201 and r.json()["permissions"] == ["audit.view"]
    dup = client.post("/api/v1/roles", headers=h, json={"code": "AUDITOR", "name": "Dup", "permissions": []})
    assert (dup.status_code, dup.json()["detail"]) == (409, "role_code_taken")


def test_unknown_permission_422(client, db):
    h = auth_header(make_user(db))
    r = client.put(f"/api/v1/roles/{role_id(db, 'SECURITY')}", headers=h, json={"name": "S", "permissions": ["nope"]})
    assert r.status_code == 422


def test_super_admin_role_cannot_lose_user_or_role_manage(client, db):
    h = auth_header(make_user(db))
    r = client.put(
        f"/api/v1/roles/{role_id(db, 'SUPER_ADMIN')}",
        headers=h,
        json={"name": "Super Administrator", "permissions": ["audit.view"]},
    )
    assert (r.status_code, r.json()["detail"]) == (409, "system_role_locked")
