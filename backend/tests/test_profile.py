import base64
import io

import pytest
from PIL import Image

from app.audit.models import AuditEvent
from app.core.config import get_settings
from tests.conftest import auth_header, make_user


@pytest.fixture(autouse=True)
def media(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "media_dir", tmp_path)
    return tmp_path


def png(w=400, h=300) -> str:
    out = io.BytesIO()
    Image.new("RGB", (w, h), "#3366aa").save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode()


def test_profile_photo_upload_replace_and_remove(client, db, media):
    u = make_user(db, "SECURITY")
    h = auth_header(u)
    assert client.get("/api/v1/auth/me", headers=h).json()["photo"] is None

    me = client.put("/api/v1/auth/me/photo", headers=h, json={"image": png()}).json()
    first = me["photo"]
    assert first.startswith(f"/users/{u.id}/photo?v=")
    img = Image.open(io.BytesIO(client.get(f"/api/v1{first}", headers=h).content))
    assert (img.format, img.size) == ("JPEG", (256, 256))  # square, small, re-encoded (no metadata)

    second = client.put("/api/v1/auth/me/photo", headers=h, json={"image": png(300, 500)}).json()["photo"]
    assert second != first and len(list((media / "users" / str(u.id)).iterdir())) == 1  # old file removed

    assert client.delete("/api/v1/auth/me/photo", headers=h).json()["photo"] is None
    assert not list((media / "users" / str(u.id)).iterdir())
    assert client.get(f"/api/v1/users/{u.id}/photo", headers=h).status_code == 404


def test_any_signed_in_staff_sees_staff_photos_but_not_anonymous(client, db):
    owner, other = make_user(db, "SEKSI_PKL"), make_user(db, "SECURITY")
    path = client.put("/api/v1/auth/me/photo", headers=auth_header(owner), json={"image": png()}).json()["photo"]
    assert client.get(f"/api/v1{path}", headers=auth_header(other)).status_code == 200
    assert client.get(f"/api/v1{path}").status_code == 401


def test_profile_photo_rejects_non_images(client, db):
    h = auth_header(make_user(db))
    bad = base64.b64encode(b"not an image").decode()
    assert client.put("/api/v1/auth/me/photo", headers=h, json={"image": bad}).status_code == 422


def test_change_own_password(client, db):
    u = make_user(db, "SECURITY")
    old = auth_header(u)
    url = "/api/v1/auth/me/password"
    wrong = client.post(url, headers=old, json={"current_password": "nope", "new_password": "a-new-password-1"})
    assert wrong.status_code == 400 and wrong.json()["detail"] == "wrong_password"
    short = client.post(url, headers=old, json={"current_password": "secret-pass", "new_password": "short"})
    assert short.status_code == 422

    r = client.post(url, headers=old, json={"current_password": "secret-pass", "new_password": "a-new-password-1"})
    assert r.status_code == 200
    fresh = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=fresh).status_code == 200  # this session continues
    assert client.get("/api/v1/auth/me", headers=old).status_code == 401  # every other session is signed out
    login = {"username": u.username, "password": "a-new-password-1"}
    assert client.post("/api/v1/auth/login", json=login).status_code == 200
    assert db.query(AuditEvent).filter_by(action="UPDATE", entity_id=u.id, actor_user_id=u.id).count() == 1


def test_me_reports_the_last_login(client, db):
    u = make_user(db)
    client.post("/api/v1/auth/login", json={"username": u.username, "password": "secret-pass"})
    assert client.get("/api/v1/auth/me", headers=auth_header(u)).json()["last_login_at"]
