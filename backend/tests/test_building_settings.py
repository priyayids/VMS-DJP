"""Kartu Visitor admin page: settings saved in our database, secrets encrypted, .env winning when it sets them."""

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.audit.models import AuditEvent
from app.building import config
from app.building import source as building
from app.building.models import BuildingSetting
from app.core.config import get_settings
from tests.conftest import auth_header, make_user

URL = "/api/v1/building-settings"
BODY = {"db_host": "10.0.0.20", "db_port": 3306, "db_name": "vms_kpdjpnew", "db_user": "vms_ro",
        "db_password": "p@ss:w/rd", "area_code": "1", "badge_prefix": "V-", "media_mode": "sftp",
        "sftp_user": "files", "sftp_password": "sftp-secret"}  # fmt: skip


@pytest.fixture
def page(monkeypatch):
    """No building database in .env (the page is in charge) and a settings key."""
    s = get_settings()
    monkeypatch.setattr(s, "building_db_url", None)
    monkeypatch.setattr(s, "settings_key", "k" * 40)
    return s


@pytest.fixture
def admin(db):
    return auth_header(make_user(db))


def test_empty_page(client, page, admin):
    r = client.get(URL, headers=admin).json()
    assert r["source"] == "page" and r["can_encrypt"] is True
    assert r["secrets"] == {"db_password": "empty", "sftp_password": "empty", "sftp_key": "empty"}
    assert building.enabled() is False


def test_save_encrypts_secrets_and_never_returns_them(client, db, page, admin):
    r = client.put(URL, json=BODY, headers=admin)
    assert r.status_code == 200, r.text
    assert "p@ss:w/rd" not in r.text and "sftp-secret" not in r.text
    assert r.json()["secrets"]["db_password"] == "set" and r.json()["values"]["db_host"] == "10.0.0.20"
    row = db.get(BuildingSetting, 1)
    assert row.db_password != "p@ss:w/rd" and config.decrypt(row.db_password) == "p@ss:w/rd"
    detail = db.query(AuditEvent).filter_by(action="BUILDING_SETTINGS_UPDATE").one().detail
    assert detail["db_password"] == "diubah" and "p@ss:w/rd" not in str(detail)


def test_saved_settings_are_in_force_at_once(client, page, admin):
    client.put(URL, json=BODY, headers=admin)
    s = building.settings()
    assert s.building_db_url == "mysql+pymysql://vms_ro:p%40ss%3Aw%2Frd@10.0.0.20:3306/vms_kpdjpnew?charset=latin1"
    assert (s.building_badge_prefix, s.building_media_mode, s.building_sftp_password) == ("V-", "sftp", "sftp-secret")
    assert building.enabled() is True


def test_empty_fields_keep_the_env_value(client, page, admin, monkeypatch):
    monkeypatch.setattr(page, "building_media_dir", "/building-media")  # production mounts the share there
    client.put(URL, json={**BODY, "media_dir": ""}, headers=admin)
    assert building.settings().building_media_dir == "/building-media"


def test_secrets_kept_when_left_out_and_removed_when_empty(client, db, page, admin):
    client.put(URL, json=BODY, headers=admin)
    kept = {k: v for k, v in BODY.items() if k not in ("db_password", "sftp_password")}
    assert client.put(URL, json=kept, headers=admin).json()["secrets"]["db_password"] == "set"
    r = client.put(URL, json={**kept, "sftp_password": ""}, headers=admin).json()
    assert r["secrets"] == {"db_password": "set", "sftp_password": "empty", "sftp_key": "empty"}


def test_env_wins_and_the_page_is_read_only(client, page, admin, monkeypatch):
    monkeypatch.setattr(page, "building_db_url", "mysql+pymysql://ro:secret@10.9.9.9:3307/vms_kpdjpnew")
    r = client.get(URL, headers=admin).json()
    assert r["source"] == "env" and r["values"]["db_host"] == "10.9.9.9" and r["values"]["db_port"] == 3307
    assert r["secrets"]["db_password"] == "set" and "secret" not in str(r["values"])
    assert client.put(URL, json=BODY, headers=admin).json()["detail"] == "env_controlled"


def test_no_settings_key_no_saved_passwords(client, page, admin, monkeypatch):
    monkeypatch.setattr(page, "settings_key", "")
    assert client.get(URL, headers=admin).json()["can_encrypt"] is False
    r = client.put(URL, json=BODY, headers=admin)
    assert r.status_code == 422 and r.json()["detail"] == "settings_key_missing"
    no_secrets = {k: v for k, v in BODY.items() if k not in ("db_password", "sftp_password")}
    assert client.put(URL, json=no_secrets, headers=admin).status_code == 200


def test_a_changed_key_makes_secrets_unreadable_not_wrong(client, db, page, admin, monkeypatch):
    client.put(URL, json=BODY, headers=admin)
    monkeypatch.setattr(page, "settings_key", "z" * 40)
    assert client.get(URL, headers=admin).json()["secrets"]["db_password"] == "unreadable"
    url = config.page_values(db.get(BuildingSetting, 1))["building_db_url"]
    assert url == "mysql+pymysql://vms_ro@10.0.0.20:3306/vms_kpdjpnew?charset=latin1"  # no password, not garbage


def test_host_needs_a_user(client, page, admin):
    r = client.put(URL, json={**BODY, "db_user": ""}, headers=admin)
    assert r.status_code == 422 and r.json()["detail"] == "db_user_required"


@pytest.mark.parametrize("field,value", [("db_host", "http://x"), ("media_url", "ftp://x"), ("db_port", 70000),
                                         ("sftp_host_key", "md5:aa"), ("media_mode", "smb")])  # fmt: skip
def test_bad_values_are_refused(client, page, admin, field, value):
    assert client.put(URL, json={**BODY, field: value}, headers=admin).status_code == 422


def _key(passphrase: bytes | None) -> str:
    enc = serialization.BestAvailableEncryption(passphrase) if passphrase else serialization.NoEncryption()
    raw = Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH, enc
    )
    return raw.decode()


def test_sftp_key_is_checked_and_stored_encrypted(client, db, page, admin):
    key = _key(b"phrase")
    r = client.put(URL, json={**BODY, "sftp_key": key, "sftp_password": ""}, headers=admin)
    assert r.json()["detail"] == "sftp_key_needs_passphrase"
    assert client.put(URL, json={**BODY, "sftp_key": "not a key"}, headers=admin).json()["detail"] == "invalid_sftp_key"
    r = client.put(URL, json={**BODY, "sftp_key": key, "sftp_password": "phrase"}, headers=admin)
    assert r.status_code == 200 and r.json()["secrets"]["sftp_key"] == "set" and "PRIVATE KEY" not in r.text
    assert "PRIVATE KEY" not in db.get(BuildingSetting, 1).sftp_key
    assert building.load_key(building.settings().building_sftp_key or "", "phrase")


def test_only_account_managers(client, db, page):
    security = auth_header(make_user(db, "SECURITY"))
    assert client.get(URL, headers=security).status_code == 403
    assert client.put(URL, json=BODY, headers=security).status_code == 403
    assert client.post(f"{URL}/test", headers=security).status_code == 403


def test_connection_test_reports_steps(client, page, admin):
    steps = client.post(f"{URL}/test", headers=admin).json()
    assert steps == [{"passed": False, "what": "VMS_BUILDING_DB_URL", "detail": "not set: Kartu Visitor is off"}]
