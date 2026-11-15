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


def test_cannot_delete_or_demote_last_active_super_admin(client, db):
    for u in db.query(AppUser).all():  # only our admin may be an active super admin in this test
        u.active = False
    admin = make_user(db)
    h = auth_header(admin)
    other = make_user(db)
    other.active = False  # a deleted super admin does not count
    db.flush()
    r = client.put(f"/api/v1/users/{admin.id}", headers=h, json={"name": admin.name, "role_id": rid(db, "SECURITY")})
    assert (r.status_code, r.json()["detail"]) == (409, "last_admin")
    second = make_user(db)
    assert client.delete(f"/api/v1/users/{second.id}", headers=h).status_code == 204
    second.active = True
    db.flush()
    helper = auth_header(second)
    assert client.delete(f"/api/v1/users/{admin.id}", headers=helper).status_code == 204
    assert (client.delete(f"/api/v1/users/{second.id}", headers=helper).json()["detail"]) == "self_delete"


def test_delete_hides_user_keeps_row_and_blocks_login(client, db):
    h = auth_header(make_user(db))
    uid = new_user(client, h, db).json()["id"]
    assert client.delete(f"/api/v1/users/{uid}", headers=h).status_code == 204
    assert "dewi.pkl" not in [u["username"] for u in client.get("/api/v1/users", headers=h).json()["items"]]
    assert db.get(AppUser, uid) is not None  # soft delete: history keeps pointing at this row
    assert (
        client.post("/api/v1/auth/login", json={"username": "dewi.pkl", "password": "long-enough-1"}).status_code == 401
    )
    assert (
        client.put(f"/api/v1/users/{uid}", headers=h, json={"name": "Dewi", "role_id": rid(db, "SECURITY")}).status_code
        == 404
    )
    assert db.query(AuditEvent).filter_by(entity_type="user", action="DELETE", entity_id=uid).count() == 1


def test_readding_deleted_username_creates_a_new_account(client, db):
    h = auth_header(make_user(db))
    old = new_user(client, h, db).json()["id"]
    client.delete(f"/api/v1/users/{old}", headers=h)
    r = new_user(client, h, db, "DEWI.pkl", password="back-again-pass")
    assert r.status_code == 201 and r.json()["id"] != old
    assert db.get(AppUser, old).active is False  # the old account and its history stay as they were
    login = {"username": "dewi.pkl", "password": "back-again-pass"}
    assert client.post("/api/v1/auth/login", json=login).json()["user"]["id"] == r.json()["id"]
    assert client.post("/api/v1/auth/login", json=login | {"password": "long-enough-1"}).status_code == 401
    assert [u["id"] for u in client.get("/api/v1/users", headers=h).json()["items"]].count(r.json()["id"]) == 1
    assert new_user(client, h, db, "dewi.pkl").json()["detail"] == "username_taken"


def test_user_endpoints_require_user_manage(client, db):
    assert client.get("/api/v1/users", headers=auth_header(make_user(db, "SECURITY"))).status_code == 403


def delegated_admin(db):
    """A non-system role holding user.manage + role.manage, as an admin might create for a helpdesk."""
    from app.rbac.models import RolePermission

    role = Role(code="HELPDESK", name="Helpdesk")
    db.add(role)
    db.flush()
    db.add_all(RolePermission(role_id=role.id, permission_code=p) for p in ("user.manage", "role.manage"))
    db.flush()
    u = make_user(db)
    u.role_id = role.id
    db.flush()
    return u, role


def test_delegated_admin_cannot_promote_to_super_admin(client, db):
    helper, _ = delegated_admin(db)
    h = auth_header(helper)
    r = client.put(
        f"/api/v1/users/{helper.id}",
        headers=h,
        json={"name": helper.name, "role_id": rid(db, "SUPER_ADMIN")},
    )
    assert (r.status_code, r.json()["detail"]) == (403, "system_role_required")
    r = (
        new_user(client, h, db)
        if False
        else client.post(
            "/api/v1/users",
            headers=h,
            json={"username": "evil", "name": "Evil", "role_id": rid(db, "SUPER_ADMIN"), "password": "long-enough-1"},
        )
    )
    assert r.status_code == 403


def test_delegated_admin_cannot_touch_super_admin_accounts(client, db):
    helper, _ = delegated_admin(db)
    admin = make_user(db)
    h = auth_header(helper)
    assert (
        client.post(f"/api/v1/users/{admin.id}/password", headers=h, json={"password": "hijacked-pass"}).status_code
        == 403
    )
    assert (
        client.put(f"/api/v1/users/{admin.id}", headers=h, json={"name": "x y", "role_id": admin.role_id}).status_code
        == 403
    )
    assert client.delete(f"/api/v1/users/{admin.id}", headers=h).status_code == 403


def test_delegated_admin_cannot_grant_permissions_they_lack(client, db):
    helper, role = delegated_admin(db)
    r = client.put(
        f"/api/v1/roles/{role.id}",
        headers=auth_header(helper),
        json={"name": "Helpdesk", "permissions": ["user.manage", "role.manage", "audit.view"]},
    )
    assert (r.status_code, r.json()["detail"]) == (403, "cannot_grant_unheld")
    r = client.put(
        f"/api/v1/roles/{rid(db, 'SUPER_ADMIN')}",
        headers=auth_header(helper),
        json={
            "name": "Super Administrator",
            "permissions": list(__import__("app.rbac.permissions", fromlist=["PERMISSIONS"]).PERMISSIONS),
        },
    )
    assert r.status_code == 403


def test_password_reset_revokes_existing_tokens(client, db):
    admin = make_user(db)
    victim = make_user(db, "SECURITY")
    old = auth_header(victim)
    assert client.get("/api/v1/auth/me", headers=old).status_code == 200
    client.post(f"/api/v1/users/{victim.id}/password", headers=auth_header(admin), json={"password": "fresh-pass-123"})
    assert client.get("/api/v1/auth/me", headers=old).json()["detail"] == "invalid_token"
