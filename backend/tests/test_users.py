from app.audit.models import AuditEvent
from app.rbac.models import Role
from app.users.models import AppUser
from tests.conftest import auth_header, make_user


def rid(db, code):
    return db.query(Role).filter_by(code=code).one().id


def new_user(client, h, db, username="dewi.pkl", password="long-enough-1"):
    return client.post(
        "/api/v1/users",
        headers=h,
        json={"username": username, "name": "Dewi", "role_id": rid(db, "SEKSI_PKL"), "password": password},
    )


def test_create_and_list_users_audited(client, db):
    h = auth_header(make_user(db))
    r = new_user(client, h, db)
    assert r.status_code == 201
    listing = client.get("/api/v1/users", headers=h).json()
    assert "dewi.pkl" in [u["username"] for u in listing["items"]]
    assert db.query(AuditEvent).filter_by(entity_type="user", action="CREATE", entity_id=r.json()["id"]).count() == 1


def test_user_list_never_returns_password_hash(client, db):
    h = auth_header(make_user(db))
    assert "password" not in client.get("/api/v1/users", headers=h).text


def test_username_unique_case_insensitive(client, db):
    h = auth_header(make_user(db))
    new_user(client, h, db, "dewi.pkl")
    r = new_user(client, h, db, "DEWI.PKL")
    assert (r.status_code, r.json()["detail"]) == (409, "username_taken")


def test_password_too_short_422(client, db):
    h = auth_header(make_user(db))
    assert new_user(client, h, db, password="short").status_code == 422
    uid = new_user(client, h, db).json()["id"]
    assert client.post(f"/api/v1/users/{uid}/password", headers=h, json={"password": "short"}).status_code == 422


def test_password_reset_lets_user_log_in(client, db):
    h = auth_header(make_user(db))
    uid = new_user(client, h, db).json()["id"]
    assert (
        client.post(f"/api/v1/users/{uid}/password", headers=h, json={"password": "brand-new-pass"}).status_code == 204
    )
    r = client.post("/api/v1/auth/login", json={"username": "dewi.pkl", "password": "brand-new-pass"})
    assert r.status_code == 200


def test_cannot_deactivate_last_active_super_admin(client, db):
    for u in db.query(AppUser).all():  # only our admin may be an active super admin in this test
        u.active = False
    admin = make_user(db)
    h = auth_header(admin)
    r = client.put(
        f"/api/v1/users/{admin.id}", headers=h, json={"name": admin.name, "role_id": admin.role_id, "active": False}
    )
    assert (r.status_code, r.json()["detail"]) == (409, "last_admin")
    r = client.put(
        f"/api/v1/users/{admin.id}",
        headers=h,
        json={"name": admin.name, "role_id": rid(db, "SECURITY"), "active": True},
    )
    assert (r.status_code, r.json()["detail"]) == (409, "last_admin")
    make_user(db)  # a second active super admin makes it allowed
    r = client.put(
        f"/api/v1/users/{admin.id}", headers=h, json={"name": admin.name, "role_id": admin.role_id, "active": False}
    )
    assert r.status_code == 200


def test_user_endpoints_require_user_manage(client, db):
    assert client.get("/api/v1/users", headers=auth_header(make_user(db, "SECURITY"))).status_code == 403
