"""Integration API for the building-floor VMS: own key kind, insert + lookup only, own docs."""

import base64
import io
from datetime import timedelta

import pytest
from PIL import Image

from app.audit.models import AuditEvent
from app.cli import create_kiosk, new_api_key
from app.visitors.models import VisitorDocument
from app.visits.models import VisitRequest
from tests.conftest import make_visitor, type_id
from tests.test_invite import TODAY, body, fixed_today, jpeg, refs  # noqa: F401 (fixtures)

API = "/api/integration/v1"


@pytest.fixture
def key(db):
    return {"X-Api-Key": new_api_key(db, "VMS Gedung Lt 5")[1]}


def upload(client, key, image_b64: str | None = None, name: str = "ktp.jpg") -> str:
    """POST /uploads with an image file; returns its upload_id."""
    data = base64.b64decode(image_b64 or jpeg())
    r = client.post(f"{API}/uploads", files={"file": (name, data, "image/jpeg")}, headers=key)
    assert r.status_code == 201, r.json()
    return r.json()["data"]["upload_id"]


def visit(client, key, refs, **kw):  # noqa: F811
    """A valid visit body whose images were uploaded first (fresh upload ids each time)."""
    b = body(refs)
    b.pop("seksi_staff_id", None)
    b["id_card"], b["face_photo"] = upload(client, key), upload(client, key, jpeg((30, 30, 200), (480, 480)))
    return b | kw


def test_register_visit_pending_with_uploaded_card(client, db, key, refs):  # noqa: F811
    opts = client.get(f"{API}/options", headers=key).json()["data"]
    assert [p["id"] for p in opts["purposes"]] == [refs["purpose_id"]] and opts["floors"][0]["id"] == refs["floor_id"]
    assert [t["name"] for t in opts["id_types"]] == ["KTP", "SIM", "NIP", "Paspor", "Lainnya"]
    ktp = opts["id_types"][0]
    assert ktp == {
        "id": type_id("KTP"),
        "name": "KTP",
        "format": "NIK 16 digit angka",
        "min_length": 16,
        "max_length": 16,
        "charset": "digits",
    }
    r = client.post(f"{API}/visits", json=visit(client, key, refs), headers=key)
    assert r.status_code == 201 and r.json()["data"]["status"] == "PENDING"
    v = db.query(VisitRequest).filter_by(ticket_code=r.json()["data"]["ticket_code"]).one()
    assert v.entry_mode == "API" and v.api_key_id is not None and v.kiosk_id is None and v.registered_by_user_id is None
    kinds = {d.document_type: d.source for d in db.query(VisitorDocument).filter_by(visit_request_id=v.id)}
    assert kinds == {"ID_CARD": "UPLOAD", "FACE_PHOTO": "UPLOAD"}


def test_mandatory_fields_and_rules(client, key, refs):  # noqa: F811
    for missing in ("id_card", "phone", "email", "details", "purpose_id"):
        b = visit(client, key, refs)
        b.pop(missing)
        assert client.post(f"{API}/visits", json=b, headers=key).status_code == 422, missing
    for b, detail in (
        (visit(client, key, refs, id_number="123"), "invalid_number"),
        (visit(client, key, refs, id_type_id=999), "invalid_id_type"),
    ):
        r = client.post(f"{API}/visits", json=b, headers=key)
        assert (r.status_code, r.json()["error"]["type"]) == (422, detail)
    bad = [visit(client, key, refs, start_date="2026-10-01"), visit(client, key, refs, details="   ")]
    for b in bad:
        r = client.post(f"{API}/visits", json=b, headers=key)
        assert r.status_code == 422 and r.json()["error"]["type"] == "validation_error" and r.json()["error"]["details"]
    r = client.post(f"{API}/visits", json=visit(client, key, refs, floor_id=999999), headers=key)
    assert (r.status_code, r.json()["error"]["type"]) == (422, "invalid_reference")
    # optional fields may be left out
    b = visit(client, key, refs)
    b.pop("face_photo")
    assert client.post(f"{API}/visits", json=b, headers=key).status_code == 201


def test_lookup_by_nik(client, db, key):
    v = make_visitor(db, name="RINA KEMBALI", id_number="3175011508850004")

    def look(n):
        return client.post(f"{API}/visitors/lookup", json={"id_type_id": type_id("KTP"), "id_number": n}, headers=key)

    found = look(v.id_number).json()["data"]
    assert found["name"] == "RINA KEMBALI" and "face_photo" not in found
    assert db.query(AuditEvent).filter_by(action="KIOSK_RETURNING_LOOKUP", entity_id=v.id).one().detail == {
        "via": "api"
    }
    assert look("3175011508850099").json()["data"] is None
    assert look("12").status_code == 422


def test_keys_do_not_cross(client, db, key, refs):  # noqa: F811
    kiosk = {"X-Kiosk-Token": create_kiosk(db, "Kiosk Lobby")}
    assert client.get(f"{API}/options", headers={"X-Api-Key": kiosk["X-Kiosk-Token"]}).status_code == 401
    assert client.get(f"{API}/options").json()["error"]["type"] == "invalid_api_key"
    assert client.get("/api/v1/kiosk/options", headers={"X-Kiosk-Token": key["X-Api-Key"]}).status_code == 401
    assert client.get("/api/v1/kiosk/people?q=rina", headers={"X-Kiosk-Token": key["X-Api-Key"]}).status_code == 401
    assert client.get("/api/v1/kiosk/options", headers=kiosk).status_code == 200


def test_docs_are_separate(client):
    mine = client.get("/api/integration/openapi.json").json()
    assert sorted(mine["paths"]) == [f"{API}/options", f"{API}/uploads", f"{API}/visitors/lookup", f"{API}/visits"]
    ours = client.get("/openapi.json").json()["paths"]
    assert "/api/v1/kiosk/visits" in ours and not any(p.startswith("/api/integration") for p in ours)
    assert client.get("/api/integration/docs").status_code == 200


def test_docs_sample_bodies_work_as_they_are(client, key, refs):  # noqa: F811
    schemas = client.get("/api/integration/openapi.json").json()["components"]["schemas"]
    sample = schemas["VisitIn"]["examples"][0]
    assert sample["purpose_id"] == refs["purpose_id"] and sample["start_date"] == str(TODAY)
    assert sample["id_card"].startswith("upl_")  # placeholders: the reader pastes ids from POST /uploads
    filled = sample | {"id_card": upload(client, key), "face_photo": upload(client, key)}
    assert client.post(f"{API}/visits", json=filled, headers=key).status_code == 201
    lookup = schemas["LookupIn"]["examples"][0]
    assert client.post(f"{API}/visitors/lookup", json=lookup, headers=key).json()["data"]["name"] == "Budi Contoh"
    scheme = client.get("/api/integration/openapi.json").json()["components"]["securitySchemes"]
    assert scheme == {
        "APIKeyHeader": {
            "type": "apiKey",
            "in": "header",
            "name": "X-Api-Key",
            "description": scheme["APIKeyHeader"]["description"],
        }
    }


def test_docs_pages_use_the_djp_favicon(client):
    for page in ("/docs", "/redoc", "/api/integration/docs"):
        assert "/api/docs-icon.png" in client.get(page).text, page
    icon = client.get("/api/docs-icon.png")
    assert icon.status_code == 200 and icon.headers["content-type"] == "image/png" and icon.content[:4] == b"\x89PNG"


def test_admin_id_types_have_rules_but_no_code(client, db):
    from tests.conftest import auth_header, make_user

    types = client.get("/api/v1/id-types", headers=auth_header(make_user(db))).json()
    assert [t["name"] for t in types] == ["KTP", "SIM", "NIP", "Paspor", "Lainnya"] and "code" not in types[0]
    assert types[3] == {
        "id": type_id("PASPOR"),
        "name": "Paspor",
        "format": "6–9 huruf atau angka",
        "min_length": 6,
        "max_length": 9,
        "charset": "alnum",
    }
    assert client.get("/api/v1/id-types").status_code == 401


def test_api_actions_are_audited_against_the_key_with_ip(client, db, key):
    v = make_visitor(db)
    client.post(f"{API}/visitors/lookup", json={"id_type_id": type_id("KTP"), "id_number": v.id_number}, headers=key)
    e = db.query(AuditEvent).filter_by(action="KIOSK_RETURNING_LOOKUP", entity_id=v.id).one()
    assert (
        e.api_key_id is not None and e.kiosk_id is None and e.actor_name == "VMS Gedung Lt 5" and e.ip == "testclient"
    )


def test_every_response_has_the_envelope(client, db, key, refs):  # noqa: F811
    ok = client.get(f"{API}/options", headers=key)
    body = ok.json()
    assert (body["success"], body["code"], body["message"]) == (True, 200, "Options retrieved.")
    assert (
        body["request_id"] == ok.headers["X-Request-ID"] and body["timestamp"].endswith("Z")  # ISO 8601, UTC
    )
    created = client.post(f"{API}/visits", json=visit(client, key, refs), headers=key).json()
    assert (created["success"], created["code"]) == (True, 201) and created["data"]["ticket_code"]
    # errors: same shape, machine code in error.type, field list for validation, caller's request id kept
    missing = visit(client, key, refs)
    missing.pop("phone")
    r = client.post(f"{API}/visits", json=missing, headers=key | {"X-Request-ID": "vendor-123"})
    err = r.json()
    assert (r.status_code, err["success"], err["code"], err["error"]["type"]) == (422, False, 422, "validation_error")
    assert {"field": "phone", "message": "Field required"} in err["error"]["details"] and err[
        "request_id"
    ] == "vendor-123"
    nokey = client.get(f"{API}/options").json()
    assert nokey["message"].startswith("Invalid or revoked API key") and nokey["error"]["details"] is None
    assert client.get(f"{API}/nope", headers=key).json()["error"]["type"] == "not_found"
    # our own API keeps FastAPI's plain format (the admin and kiosk frontends read it)
    assert client.get("/api/v1/kiosk/options").json() == {"detail": "invalid_kiosk"}


def test_unexpected_errors_are_wrapped_with_request_id(db, monkeypatch, key, refs):  # noqa: F811
    from fastapi.testclient import TestClient

    from app.core.db import get_db
    from app.integration import router as integration
    from app.main import create_app

    def boom(*a, **kw):
        raise RuntimeError("database on fire")

    monkeypatch.setattr(integration, "id_types", boom)
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    r = TestClient(app, raise_server_exceptions=False).get(f"{API}/options", headers=key)
    body = r.json()
    assert (r.status_code, body["error"]["type"]) == (500, "internal_error")
    assert "fire" not in r.text and body["request_id"] == r.headers["X-Request-ID"]  # no internals leak


def test_upload_ids_are_single_use_per_key_and_expire(client, db, key, refs, monkeypatch):  # noqa: F811
    from app.integration import router as integration

    # a non-image file is refused at upload time, not at the visit
    r = client.post(
        f"{API}/uploads", files={"file": ("ktp.pdf", b"%PDF-1.4 not an image", "application/pdf")}, headers=key
    )
    assert (r.status_code, r.json()["error"]["type"]) == (422, "invalid_image")
    up = client.post(f"{API}/uploads", files={"file": ("ktp.jpg", base64.b64decode(jpeg()), "image/jpeg")}, headers=key)
    assert up.json()["data"]["width"] == 640 and up.json()["data"]["expires_in"] == 3600
    b = visit(client, key, refs)
    assert client.post(f"{API}/visits", json=b, headers=key).status_code == 201
    again = client.post(f"{API}/visits", json=b, headers=key)  # the same ids twice
    assert (again.status_code, again.json()["error"]["type"]) == (422, "invalid_upload")
    other = {"X-Api-Key": new_api_key(db, "Another system")[1]}  # another key cannot use my upload
    mine = upload(client, key)
    r = client.post(f"{API}/visits", json=visit(client, other, refs, id_card=mine), headers=other)
    assert r.json()["error"]["type"] == "invalid_upload"
    same = upload(client, key)
    r = client.post(f"{API}/visits", json=visit(client, key, refs, id_card=same, face_photo=same), headers=key)
    assert r.json()["error"]["type"] == "invalid_upload"
    monkeypatch.setattr(integration, "UPLOAD_TTL", timedelta(seconds=-1))  # everything is expired
    r = client.post(f"{API}/visits", json=visit(client, key, refs), headers=key)
    assert r.json()["error"]["type"] == "invalid_upload"
    assert client.post(f"{API}/visits", json={"id_card": "not-an-upload-id"}, headers=key).status_code == 422


def test_transparent_png_upload_is_stored_on_white(client, db, key, refs):  # noqa: F811
    png = io.BytesIO()
    Image.new("RGBA", (300, 200), (0, 0, 0, 0)).save(png, "PNG")  # transparent, black underneath
    card = client.post(f"{API}/uploads", files={"file": ("ktp.png", png.getvalue(), "image/png")}, headers=key)
    r = client.post(
        f"{API}/visits", json=visit(client, key, refs, id_card=card.json()["data"]["upload_id"]), headers=key
    )
    v = db.query(VisitRequest).filter_by(ticket_code=r.json()["data"]["ticket_code"]).one()
    doc = db.query(VisitorDocument).filter_by(visit_request_id=v.id, document_type="ID_CARD").one()
    from app.documents import storage

    stored = Image.open(storage.path_for(doc.storage_key)).convert("RGB")
    assert (doc.width, doc.height) == (300, 200) and min(stored.getpixel((10, 10))) > 245
    from app.integration.models import ApiUpload

    assert db.query(ApiUpload).filter_by(token=card.json()["data"]["upload_id"]).count() == 0  # used up
