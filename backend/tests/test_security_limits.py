"""Rate limits (login, ID-number lookups, integration keys), key IP allowlist, and the admin's key screen."""

from app.audit.models import AuditEvent
from app.auth import deps
from app.cli import create_kiosk, new_api_key
from app.core import ratelimit
from app.core.config import get_settings
from app.integration import router as integration
from app.main import create_app
from app.ocr import router as ocr
from tests.conftest import auth_header, client_for, make_user, type_id
from tests.test_integration_api import visit
from tests.test_invite import fixed_today, refs  # noqa: F401 (fixtures)

API = "/api/integration/v1"
PW = "secret-pass"  # make_user's default


def login(client, username, password):  # TestClient's address is always "testclient"
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


def test_login_locks_after_ten_failures_and_success_resets(client, db):
    make_user(db, username="rina")
    for _ in range(10):
        assert login(client, "rina", "wrong-password-x").status_code == 401
    r = login(client, "rina", PW)  # even the right password is refused while locked
    assert r.status_code == 429 and r.json()["detail"] == "too_many_attempts" and int(r.headers["Retry-After"]) > 0
    ratelimit.reset("login:rina:testclient")
    assert login(client, "rina", "wrong-password-x").status_code == 401
    assert login(client, "rina", PW).status_code == 200  # success clears the counter
    assert ratelimit.count("login:rina:testclient", 300) == 0
    failed = db.query(AuditEvent).filter_by(action="LOGIN_FAILED").first()
    assert failed is not None and failed.ip == "testclient" and failed.detail == {"username": "rina"}


def test_login_limit_per_ip_over_many_usernames(client, db, monkeypatch):
    monkeypatch.setattr("app.auth.router.LOGIN_FAILS_PER_IP", 3)
    for name in ("a1", "a2", "a3"):
        assert login(client, name, "x" * 10).status_code == 401
    assert login(client, "a4", "x" * 10).status_code == 429


def test_lookups_are_capped_per_kiosk_staff_and_key(client, db, monkeypatch):
    monkeypatch.setattr(ocr, "LOOKUPS_PER_MINUTE", 2)
    kiosk = {"X-Kiosk-Token": create_kiosk(db, "Kiosk Lobby")}
    look = {"id_type_id": type_id("KTP"), "id_number": "3174012345670099"}  # unknown: misses count too
    codes = [client.post("/api/v1/kiosk/returning", json=look, headers=kiosk).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    staff = auth_header(make_user(db))  # a separate counter per caller
    codes = [client.post("/api/v1/visits/invite/lookup", json=look, headers=staff).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    key = {"X-Api-Key": new_api_key(db, "VMS Gedung")[1]}
    codes = [client.post(f"{API}/visitors/lookup", json=look, headers=key).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_integration_key_request_and_daily_visit_limits(client, db, refs, monkeypatch):  # noqa: F811
    monkeypatch.setattr(deps, "API_REQUESTS_PER_MINUTE", 3)
    key = {"X-Api-Key": new_api_key(db, "VMS Gedung")[1]}
    assert [client.get(f"{API}/options", headers=key).status_code for _ in range(4)] == [200, 200, 200, 429]
    monkeypatch.setattr(deps, "API_REQUESTS_PER_MINUTE", 100)
    monkeypatch.setattr(integration, "VISITS_PER_DAY", 1)
    assert client.post(f"{API}/visits", json=visit(client, key, refs), headers=key).status_code == 201
    assert client.post(f"{API}/visits", json=visit(client, key, refs), headers=key).status_code == 429


def test_ip_allowlist(db, client):
    assert deps.ip_allowed("10.1.2.3", None) and deps.ip_allowed("10.1.2.3", "")
    assert deps.ip_allowed("10.1.2.3", "192.168.1.5, 10.1.0.0/16")
    assert not deps.ip_allowed("10.2.0.1", "10.1.0.0/16") and not deps.ip_allowed("testclient", "10.1.0.0/16")
    device, token = new_api_key(db, "VMS Gedung")
    device.allowed_ips = "10.1.0.0/16"
    db.flush()
    r = client.get(f"{API}/options", headers={"X-Api-Key": token})  # TestClient's address is not in the range
    assert (r.status_code, r.json()["error"]["type"]) == (403, "ip_not_allowed")


def test_admin_manages_api_keys(client, db):
    admin = auth_header(make_user(db))
    r = client.post(
        "/api/v1/api-keys", json={"name": "VMS Gedung Lt 5", "allowed_ips": " 10.5.0.10 ,10.6.0.0/24"}, headers=admin
    )
    assert r.status_code == 201
    created = r.json()
    assert created["key"].startswith("vmsapi_") and created["allowed_ips"] == "10.5.0.10/32, 10.6.0.0/24"
    key = {"X-Api-Key": created["key"]}
    assert client.get(f"{API}/options", headers=key).status_code == 403  # the test client is not in the list
    opened = {"name": "VMS Gedung Lt 5", "allowed_ips": None}  # no allowlist
    assert client.put(f"/api/v1/api-keys/{created['id']}", json=opened, headers=admin).status_code == 200
    assert client.get(f"{API}/options", headers=key).status_code == 200
    listed = client.get("/api/v1/api-keys", headers=admin).json()
    assert [k["name"] for k in listed] == ["VMS Gedung Lt 5"] and "key" not in listed[0]
    assert listed[0]["last_seen_at"] is not None  # using the key is visible on the Kunci API screen
    bad = client.put(
        f"/api/v1/api-keys/{created['id']}", json={"name": "VMS Gedung Lt 5", "allowed_ips": "bukan-ip"}, headers=admin
    )
    assert bad.status_code == 422
    assert client.delete(f"/api/v1/api-keys/{created['id']}", headers=admin).status_code == 204
    assert client.get("/api/v1/api-keys", headers=admin).json() == []
    assert client.get(f"{API}/options", headers={"X-Api-Key": created["key"]}).status_code == 401
    assert {e.action for e in db.query(AuditEvent).filter_by(entity_type="api_key")} == {
        "API_KEY_CREATE",
        "API_KEY_UPDATE",
        "API_KEY_DELETE",
    }
    guard = auth_header(make_user(db, "SECURITY"))
    assert client.get("/api/v1/api-keys", headers=guard).status_code == 403


def test_integration_docs_can_be_switched_off(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "integration_docs", False)
    c = client_for(create_app(), db)
    assert c.get("/api/integration/docs").status_code == 404
    assert c.get("/api/integration/openapi.json").status_code == 404
    assert c.get("/docs").status_code == 200  # the internal docs stay


def test_admin_manages_kiosk_tokens(client, db):
    admin = auth_header(make_user(db))
    r = client.post("/api/v1/kiosk-devices", json={"name": "Kiosk Lobby Lt 1"}, headers=admin)
    assert r.status_code == 201 and r.json()["token"].startswith("kiosk_")
    created, kiosk = r.json(), {"X-Kiosk-Token": r.json()["token"]}
    assert client.get("/api/v1/kiosk/options", headers=kiosk).status_code == 200  # the new token works at once
    listed = client.get("/api/v1/kiosk-devices", headers=admin).json()
    assert [d["name"] for d in listed] == ["Kiosk Lobby Lt 1"] and "token" not in listed[0]
    assert listed[0]["last_seen_at"] is not None
    renamed = client.put(f"/api/v1/kiosk-devices/{created['id']}", json={"name": "Kiosk Lobby"}, headers=admin)
    assert renamed.json()["name"] == "Kiosk Lobby"
    assert client.delete(f"/api/v1/kiosk-devices/{created['id']}", headers=admin).status_code == 204
    assert client.get("/api/v1/kiosk/options", headers=kiosk).status_code == 401  # access removed at once
    assert client.get("/api/v1/kiosk-devices", headers=admin).json() == []  # gone from the list
    assert client.delete(f"/api/v1/kiosk-devices/{created['id']}", headers=admin).status_code == 404
    assert {e.action for e in db.query(AuditEvent).filter_by(entity_type="kiosk")} == {
        "KIOSK_CREATE",
        "KIOSK_UPDATE",
        "KIOSK_DELETE",
    }
    assert client.get("/api/v1/kiosk-devices", headers=auth_header(make_user(db, "SECURITY"))).status_code == 403
