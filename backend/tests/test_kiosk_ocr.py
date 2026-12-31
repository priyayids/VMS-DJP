import base64
import io
from datetime import timedelta

import pytest
from PIL import Image

from app.core import clock
from app.core.config import get_settings
from app.documents.models import PendingDocument
from app.ocr import router as ocr_router
from app.ocr.engine import Line
from app.visitors.models import Visitor
from app.visits.models import VisitDevice
from tests.conftest import auth_header, make_kiosk, make_user, make_visit, type_id, with_type_id
from tests.ocr.conftest import render

NIK = "3175041102870002"
KTP_LINES = [
    Line(t, 0.97, (0, i * 40, 400, i * 40 + 30))
    for i, t in enumerate(
        ["PROVINSI DKI JAKARTA", f"NIK : {NIK}", "Nama : BUDI CONTOH", "Tempat/Tgl Lahir : JAKARTA, 11-02-1987"]
    )
]


@pytest.fixture(autouse=True)
def media(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "media_dir", tmp_path)
    return tmp_path


@pytest.fixture
def kiosk(db):
    return {"X-Kiosk-Token": make_kiosk(db)[1]}


@pytest.fixture
def fake_ocr(monkeypatch):
    """Face 0 is the blank back, face 1 carries the data."""
    # uploads are re-encoded by the server, so the faces are told apart by size, not bytes
    monkeypatch.setattr(
        ocr_router, "read_lines", lambda img: KTP_LINES if Image.open(io.BytesIO(img)).width == 1000 else []
    )


FRONT, BACK = render(["front"]), render(["back"], size=(900, 560))
b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731


def ocr(client, kiosk, images, **kw):
    return client.post(
        "/api/v1/kiosk/ocr",
        headers=kiosk,
        json=with_type_id({"id_type": "KTP", "source": "SCANNER", "images": [b64(i) for i in images]} | kw),
    )


def test_ocr_returns_fields_and_token(client, db, kiosk, fake_ocr, media):
    r = ocr(client, kiosk, [BACK, FRONT])
    assert r.status_code == 200
    body = r.json()
    assert body["fields"]["id_number"] == NIK and body["fields"]["name"] == "BUDI CONTOH"
    assert body["returning"] is None and body["warnings"] == []
    assert body["card_photo"].startswith("data:image/jpeg;base64,")
    pending = db.query(PendingDocument).filter_by(token=body["document_token"]).one()
    assert (pending.source, pending.id_type_id) == ("SCANNER", type_id("KTP"))
    assert body["template"] == pending.ocr["template"] == "KTP-el"  # which card format was read stays with the image
    assert (media / pending.storage_key).is_file()
    assert len(list((media / "pending").iterdir())) == 1  # only the data side is kept


def test_garbage_image_no_data_side(client, kiosk):
    white = render([])  # the real engine finds nothing
    r = ocr(client, kiosk, [white, white])
    assert r.status_code == 200
    assert r.json()["fields"] == {} and "no_data_side" in r.json()["warnings"] and r.json()["document_token"]


def test_oversized_and_non_image_rejected(client, kiosk, monkeypatch):
    monkeypatch.setattr(ocr_router, "MAX_IMAGE_BYTES", 1000)
    assert ocr(client, kiosk, [FRONT]).status_code == 413
    monkeypatch.undo()
    r = client.post(
        "/api/v1/kiosk/ocr",
        headers=kiosk,
        json={"id_type_id": type_id("KTP"), "source": "SCANNER", "images": [b64(b"not an image")]},
    )
    assert (r.status_code, r.json()["detail"]) == (422, "invalid_image")
    bad_b64 = client.post(
        "/api/v1/kiosk/ocr", headers=kiosk, json={"id_type_id": type_id("KTP"), "source": "SCANNER", "images": ["%%%"]}
    )
    assert bad_b64.status_code == 422
    assert ocr(client, kiosk, [FRONT, FRONT, FRONT]).status_code == 422


def test_returning_visitor_prefill(client, db, kiosk, fake_ocr):
    v = Visitor(
        id_type_id=type_id("KTP"), id_number=NIK, name="BUDI CONTOH", phone="081234567890", email="b@contoh.test"
    )
    db.add(v)
    db.flush()
    visit = make_visit(db, visitor_id=v.id, details="Monitoring UPS")
    db.add(VisitDevice(visit_request_id=visit.id, device_type="Laptop", device_brand="Dell", purpose="Konfigurasi"))
    db.flush()
    body = ocr(client, kiosk, [FRONT]).json()
    assert body["returning"]["phone"] == "081234567890"
    last = body["returning"]["last_visit"]
    assert (last["purpose_id"], last["details"], last["devices"]) == (
        visit.purpose_id,
        "Monitoring UPS",
        [{"type": "Laptop", "brand": "Dell", "purpose": "Konfigurasi"}],
    )


def test_photo_only_mode_skips_ocr(client, db, kiosk, monkeypatch):
    monkeypatch.setattr(ocr_router, "read_lines", lambda img: pytest.fail("OCR must not run"))
    r = ocr(client, kiosk, [FRONT], source="CAMERA", ocr=False)
    assert r.status_code == 200 and r.json()["fields"] == {}
    assert db.query(PendingDocument).filter_by(token=r.json()["document_token"]).one().source == "CAMERA"


def test_expired_pending_purged(client, db, kiosk, fake_ocr, media, monkeypatch):
    token = ocr(client, kiosk, [FRONT]).json()["document_token"]
    old = db.query(PendingDocument).filter_by(token=token).one()
    real_now = clock.now
    monkeypatch.setattr(clock, "now", lambda: real_now() + timedelta(hours=2))
    from app.documents.cleanup import purge_temporary

    purge_temporary(db)  # the scheduled cleanup (every 15 minutes), not the next scan
    assert db.query(PendingDocument).filter_by(token=token).count() == 0
    assert not (media / old.storage_key).exists()


def test_requires_kiosk(client, db):
    r = client.post(
        "/api/v1/kiosk/ocr",
        headers=auth_header(make_user(db)),
        json={"id_type_id": type_id("KTP"), "source": "SCANNER", "images": [b64(FRONT)]},
    )
    assert r.status_code == 401


def test_huge_body_rejected_before_auth(client):
    r = client.post("/api/v1/kiosk/ocr", content=b"x" * (9 * 1024 * 1024), headers={"content-type": "application/json"})
    assert r.status_code == 413  # no kiosk token sent: the size check comes first


def test_extreme_aspect_ratio_image_is_not_a_500(client, kiosk):
    r = ocr(client, kiosk, [render([], size=(8000, 4))])
    assert r.status_code == 200 and "no_data_side" in r.json()["warnings"]


def _visitor(db):
    v = Visitor(
        id_type_id=type_id("KTP"), id_number=NIK, name="BUDI CONTOH", phone="081234567890", email="budi@contoh.test"
    )
    db.add(v)
    db.flush()
    return v


def test_returning_prefill_gives_stored_contact_and_is_audited(client, db, kiosk, fake_ocr):
    from app.audit.models import AuditEvent

    v = _visitor(db)
    body = ocr(client, kiosk, [FRONT]).json()
    assert body["returning"]["phone"] == "081234567890" and body["returning"]["email"] == "budi@contoh.test"
    assert db.query(AuditEvent).filter_by(action="KIOSK_RETURNING_LOOKUP", entity_id=v.id).count() == 1


def test_no_prefill_when_the_number_is_uncertain(client, db, kiosk, monkeypatch):
    _visitor(db)
    mismatch = [
        Line(t, 0.97, (0, i * 40, 400, i * 40 + 30))
        for i, t in enumerate(
            ["PROVINSI DKI JAKARTA", f"NIK : {NIK}", "Nama : BUDI CONTOH", "Tempat/Tgl Lahir : JAKARTA, 12-03-1990"]
        )
    ]
    monkeypatch.setattr(ocr_router, "read_lines", lambda img: mismatch)
    body = ocr(client, kiosk, [FRONT]).json()
    assert "nik_dob_mismatch" in body["warnings"] and body["returning"] is None


def test_sim_scan_finds_the_ktp_visitor_by_nik(client, db, kiosk, monkeypatch):
    # Since 2024 a renewed SIM carries the holder's NIK: same person, same visitor.
    _visitor(db)
    sim = [
        Line(t, 0.97, (0, i * 40, 400, i * 40 + 30)) for i, t in enumerate(["SURAT IZIN MENGEMUDI", NIK, "Nama : BUDI"])
    ]
    monkeypatch.setattr(ocr_router, "read_lines", lambda img: sim)
    body = ocr(client, kiosk, [FRONT], id_type="SIM").json()
    assert body["returning"]["name"] == "BUDI CONTOH"


def test_only_ktp_and_sim_share_a_number(db):
    v = _visitor(db)
    assert ocr_router.find_visitor(db, "SIM", NIK) == v
    assert ocr_router.find_visitor(db, "PASPOR", NIK) is None


def test_returning_prefill_includes_the_latest_face_photo(client, db, kiosk, fake_ocr, media):
    from app.documents import storage
    from app.visitors.models import VisitorDocument

    v = _visitor(db)
    assert ocr(client, kiosk, [FRONT]).json()["returning"]["face_photo"] is None  # none on record yet
    for i, data in enumerate((b"old-photo", b"new-photo")):
        key = f"visitors/{v.id}/face_photo/{i}.jpg"
        storage.write(key, data)
        db.add(VisitorDocument(visitor_id=v.id, document_type="FACE_PHOTO", source="CAMERA", storage_key=key,
                               sha256=str(i), mime="image/jpeg",
                               captured_at=clock.now() + timedelta(minutes=i)))  # fmt: skip
    db.flush()
    photo = ocr(client, kiosk, [FRONT]).json()["returning"]["face_photo"]
    assert photo == "data:image/jpeg;base64," + base64.b64encode(b"new-photo").decode()


def test_manual_number_lookup_prefills_like_a_scan_and_is_audited(client, db, kiosk):
    from app.audit.models import AuditEvent

    v = _visitor(db)
    look = lambda **b: client.post("/api/v1/kiosk/returning", json={"id_type_id": type_id("KTP")} | b, headers=kiosk)  # noqa: E731
    r = look(id_number=v.id_number)
    assert r.status_code == 200
    found = r.json()
    assert (found["name"], found["phone"], found["email"]) == (v.name, "081234567890", "budi@contoh.test")
    e = db.query(AuditEvent).filter_by(action="KIOSK_RETURNING_LOOKUP", entity_id=v.id).one()
    assert e.detail == {"via": "manual"}  # told apart from scan lookups in the activity log
    assert look(id_number="3175 0411 0287 0099").json() is None  # a new visitor: nothing to fill
    assert look(id_number="31750411").status_code == 422  # only a complete, well-formed number is looked up
    assert (
        client.post(
            "/api/v1/kiosk/returning", json={"id_type_id": type_id("KTP"), "id_number": v.id_number}
        ).status_code
        == 401
    )
