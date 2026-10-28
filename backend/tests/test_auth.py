from datetime import timedelta

from fastapi import Depends

from app.auth.deps import Kiosk, Staff, current_kiosk
from app.core import clock
from app.main import create_app
from app.rbac.deps import require
from app.rbac.permissions import PERMISSIONS
from tests.conftest import auth_header, client_for, make_kiosk, make_user


def login(client, username, password="secret-pass"):
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


def test_login_ok_returns_permissions(client, db):
    u = make_user(db, "SEKSI_PKL")
    r = login(client, u.username.upper())  # usernames are case-insensitive
    assert r.status_code == 200
    body = r.json()
    assert body["access_token"]
    assert body["user"]["role_code"] == "SEKSI_PKL"
    assert set(body["user"]["permissions"]) == {
        "visit.approve",
        "visit.checkin",
        "visit.checkout",
        "visitor.edit",
        "report.export",
    }
    assert "password_hash" not in str(body)


def test_login_wrong_password_401_bad_credentials(client, db):
    u = make_user(db)
    r = login(client, u.username, "wrong-pass")
    assert (r.status_code, r.json()["detail"]) == (401, "bad_credentials")


def test_login_unknown_user_same_error(client):
    r = login(client, "nobody")
    assert (r.status_code, r.json()["detail"]) == (401, "bad_credentials")


def test_login_inactive_user_401(client, db):
    u = make_user(db, active=False)
    assert login(client, u.username).status_code == 401


def test_deactivated_user_token_rejected(client, db):
    u = make_user(db)
    h = auth_header(u)
    assert client.get("/api/v1/auth/me", headers=h).status_code == 200
    u.active = False
    db.flush()
    r = client.get("/api/v1/auth/me", headers=h)
    assert (r.status_code, r.json()["detail"]) == (401, "user_inactive")


def test_expired_token_401(client, db, monkeypatch):
    u = make_user(db)
    real_now = clock.now
    monkeypatch.setattr(clock, "now", lambda: real_now() - timedelta(hours=9))
    h = auth_header(u)
    monkeypatch.setattr(clock, "now", real_now)
    r = client.get("/api/v1/auth/me", headers=h)
    assert (r.status_code, r.json()["detail"]) == (401, "invalid_token")


def test_missing_and_garbage_token_401(client):
    assert client.get("/api/v1/auth/me").json()["detail"] == "invalid_token"
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer abc"}).status_code == 401


def test_require_forbidden_403(db):
    app = create_app()

    @app.get("/test/admin-only")
    def admin_only(staff: Staff = Depends(require("user.manage"))):
        return {"ok": staff.username}

    with client_for(app, db) as c:
        r = c.get("/test/admin-only", headers=auth_header(make_user(db, "SECURITY")))
        assert (r.status_code, r.json()["detail"]) == (403, "forbidden")
        assert c.get("/test/admin-only", headers=auth_header(make_user(db, "SUPER_ADMIN"))).status_code == 200


def test_kiosk_token_ok_and_bad(db):
    app = create_app()

    @app.get("/test/kiosk")
    def kiosk_only(kiosk: Kiosk = Depends(current_kiosk)):
        return {"name": kiosk.name}

    device, token = make_kiosk(db, "Kiosk Lobi")
    with client_for(app, db) as c:
        assert c.get("/test/kiosk", headers={"X-Kiosk-Token": token}).json() == {"name": "Kiosk Lobi"}
        assert device.last_seen_at is not None
        r = c.get("/test/kiosk", headers={"X-Kiosk-Token": token + "x"})
        assert (r.status_code, r.json()["detail"]) == (401, "invalid_kiosk")
        device.active = False
        db.flush()
        assert c.get("/test/kiosk", headers={"X-Kiosk-Token": token}).status_code == 401


def test_super_admin_has_every_permission(client, db):
    u = make_user(db, "SUPER_ADMIN")
    assert set(client.get("/api/v1/auth/me", headers=auth_header(u)).json()["permissions"]) == set(PERMISSIONS)


def test_token_expiry_uses_app_clock(client, db, monkeypatch):
    h = auth_header(make_user(db))
    real_now = clock.now
    monkeypatch.setattr(clock, "now", lambda: real_now() + timedelta(hours=9))
    assert client.get("/api/v1/auth/me", headers=h).json()["detail"] == "invalid_token"


def test_legacy_bcrypt_login_rehashes_to_argon2(client, db):
    import bcrypt

    u = make_user(db)
    u.password_hash = bcrypt.hashpw(b"old-pass-123", bcrypt.gensalt(10)).decode().replace("$2b$", "$2a$")
    db.flush()
    r = client.post("/api/v1/auth/login", json={"username": u.username, "password": "old-pass-123"})
    assert r.status_code == 200
    db.refresh(u)
    assert u.password_hash.startswith("$argon2")


def test_legacy_bcrypt_wrong_password_401(client, db):
    import bcrypt

    u = make_user(db)
    u.password_hash = bcrypt.hashpw(b"old-pass-123", bcrypt.gensalt(4)).decode()
    db.flush()
    assert client.post("/api/v1/auth/login", json={"username": u.username, "password": "nope"}).status_code == 401


def test_remember_me_issues_a_thirty_day_token(client, db):
    import jwt

    u = make_user(db)
    short = client.post("/api/v1/auth/login", json={"username": u.username, "password": "secret-pass"}).json()
    long = client.post(
        "/api/v1/auth/login", json={"username": u.username, "password": "secret-pass", "remember": True}
    ).json()
    ttl = lambda t: (lambda p: p["exp"] - p["iat"])(jwt.decode(t["access_token"], options={"verify_signature": False}))  # noqa: E731
    assert abs(ttl(short) - 8 * 3600) < 2 and abs(ttl(long) - 30 * 24 * 3600) < 2  # exp is whole seconds
