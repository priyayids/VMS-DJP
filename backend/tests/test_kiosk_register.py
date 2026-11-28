import re
from datetime import date, timedelta

import pytest

from app.audit.models import AuditEvent
from app.core import clock
from app.masters.models import Floor, SeksiStaff, VisitPurpose
from app.visitors.models import Visitor
from app.visits import service
from app.visits.models import VisitDevice, VisitRequest
from tests.conftest import (
    auth_header,
    make_kiosk,
    make_pending,
    make_user,
    make_visit,
    make_visitor,
    with_type_id,
)

TODAY = date(2026, 10, 28)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


@pytest.fixture
def kiosk_device(db):
    return make_kiosk(db)


@pytest.fixture
def kiosk(kiosk_device):
    return {"X-Kiosk-Token": kiosk_device[1]}


@pytest.fixture
def refs(db, kiosk_device):
    p, f, s = VisitPurpose(name="Monitoring"), Floor(name="Lantai 2 - DC DJP"), SeksiStaff(name="Andika")
    db.add_all([p, f, s])
    db.flush()
    return {
        "purpose_id": p.id,
        "floor_id": f.id,
        "seksi_staff_id": s.id,  # Master Data "Seksi PERKASA"
        "escort_visitor_id": make_visitor(db, name="SLAMET RIYANTO").id,  # the pendamping, from visitor data
        "token": lambda: make_pending(db, kiosk_device[0].id),
    }


def body(refs, **kw):
    b = {
        "id_type": "KTP",
        "id_number": "3174012345670001",
        "name": "Budi Santoso",
        "phone": "0812 3456 7890",
        "email": "budi@contoh.co.id",
        "company": "PT Contoh",
        "purpose_id": refs["purpose_id"],
        "floor_id": refs["floor_id"],
        "start_date": str(TODAY),
        "end_date": str(TODAY),
        "details": "Monitoring UPS",
        "entry_mode": "SCAN",
        "document_token": refs["token"](),
    }
    return with_type_id(b | kw)


def with_devices(refs, **kw):
    defaults = {
        "devices": [{"type": "Laptop", "brand": "Dell", "purpose": "Konfigurasi"}],
        "escort_visitor_id": refs["escort_visitor_id"],
        "seksi_staff_id": refs["seksi_staff_id"],
    }
    return body(refs, **(defaults | kw))


def test_register_creates_pending_visit_and_returns_only_ticket(client, db, kiosk, refs):
    r = client.post("/api/v1/kiosk/visits", headers=kiosk, json=with_devices(refs))
    assert r.status_code == 201
    assert set(r.json()) == {"ticket_code"}
    ticket = r.json()["ticket_code"]
    assert re.fullmatch(r"[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{8}", ticket)
    visit = db.query(VisitRequest).filter_by(ticket_code=ticket).one()
    assert (visit.status, visit.entry_mode, visit.kiosk_id is not None) == ("PENDING", "SCAN", True)
    assert db.query(VisitDevice).filter_by(visit_request_id=visit.id).count() == 1
    e = db.query(AuditEvent).filter_by(action="REGISTER", entity_id=visit.id).one()
    assert e.detail == {"ticket_code": ticket} and e.actor_user_id is None


def test_returning_visitor_with_spaced_nik_updates_same_visitor(client, db, kiosk, refs):
    client.post("/api/v1/kiosk/visits", headers=kiosk, json=body(refs))
    r = client.post(
        "/api/v1/kiosk/visits", headers=kiosk, json=body(refs, id_number="3174 0123 4567 0001", phone="0899 1111 2222")
    )
    assert r.status_code == 201
    visitors = db.query(Visitor).filter_by(id_number="3174012345670001").all()
    assert len(visitors) == 1 and visitors[0].phone == "089911112222"
    assert db.query(VisitRequest).filter_by(visitor_id=visitors[0].id).count() == 2


def test_sim_with_the_same_nik_reuses_the_ktp_visitor(client, db, kiosk, refs, kiosk_device):
    client.post("/api/v1/kiosk/visits", headers=kiosk, json=body(refs))
    sim_token = make_pending(db, kiosk_device[0].id, id_type="SIM")
    r = client.post("/api/v1/kiosk/visits", headers=kiosk, json=body(refs, id_type="SIM", document_token=sim_token))
    assert r.status_code == 201
    visitors = db.query(Visitor).filter_by(id_number="3174012345670001").all()
    assert [v.id_type for v in visitors] == ["KTP"]
    assert db.query(VisitRequest).filter_by(visitor_id=visitors[0].id).count() == 2


@pytest.mark.parametrize(
    "override",
    [
        {"id_number": "317401234567000"},
        {"id_type": "NIP", "id_number": "19840420200312100211"},
        {"phone": "0712345"},
        {"email": "budi@contoh"},
        {"name": "Bu"},
        {"end_date": str(TODAY - timedelta(days=1))},
        {"start_date": str(TODAY - timedelta(days=1))},
        {"details": "   "},
        {"company": ""},
        {"entry_mode": "FAX"},
        # over the kiosk limits (MAX in frontend/src/validation.ts)
        {"name": "A" * 101},
        {"email": "a" * 92 + "@contoh.id"},
        {"company": "PT " + "X" * 98},
        {"details": "x" * 501},
        {"document_number": "D" * 51},
    ],
)
def test_invalid_fields_422(client, kiosk, refs, override):
    assert client.post("/api/v1/kiosk/visits", headers=kiosk, json=body(refs, **override)).status_code == 422


def test_fields_at_the_limit_accepted(client, kiosk, refs):
    at_limit = {"name": "A" * 100, "company": "X" * 100, "details": "x" * 500, "document_number": "D" * 50}
    assert client.post("/api/v1/kiosk/visits", headers=kiosk, json=body(refs, **at_limit)).status_code == 201
    long_device = with_devices(refs)
    long_device["devices"][0] |= {"type": "T" * 51}
    assert client.post("/api/v1/kiosk/visits", headers=kiosk, json=long_device).status_code == 422


def test_multi_day_visit_accepted(client, kiosk, refs):
    r = client.post("/api/v1/kiosk/visits", headers=kiosk, json=body(refs, end_date=str(TODAY + timedelta(days=3))))
    assert r.status_code == 201


def test_devices_require_escort_and_seksi(client, kiosk, refs):
    b = with_devices(refs)
    for missing in ("escort_visitor_id", "seksi_staff_id"):
        assert client.post("/api/v1/kiosk/visits", headers=kiosk, json=b | {missing: None}).status_code == 422
    bad_row = b | {"devices": [{"type": "Laptop", "brand": " ", "purpose": "x"}]}
    assert client.post("/api/v1/kiosk/visits", headers=kiosk, json=bad_row).status_code == 422


def test_inactive_purpose_rejected(client, db, kiosk, refs):
    db.get(VisitPurpose, refs["purpose_id"]).active = False
    db.flush()
    r = client.post("/api/v1/kiosk/visits", headers=kiosk, json=body(refs))
    assert (r.status_code, r.json()["detail"]) == (422, "invalid_reference")


def test_seksi_must_be_a_live_master_data_entry(client, db, kiosk, refs):
    db.get(SeksiStaff, refs["seksi_staff_id"]).active = False  # deleted from Master Data meanwhile
    db.flush()
    for seksi in (refs["seksi_staff_id"], 999_999):
        r = client.post("/api/v1/kiosk/visits", headers=kiosk, json=with_devices(refs, seksi_staff_id=seksi))
        assert (r.status_code, r.json()["detail"]) == (422, "invalid_reference")


def test_ticket_collision_retries(db, monkeypatch):
    make_visit(db, ticket_code="AAAA2222")
    codes = iter(["AAAA2222", "BBBB3333"])
    monkeypatch.setattr(service, "_random_code", lambda: next(codes))
    assert service.new_ticket(db) == "BBBB3333"


def test_ticket_gives_up_after_five_collisions(db, monkeypatch):
    make_visit(db, ticket_code="AAAA2222")
    monkeypatch.setattr(service, "_random_code", lambda: "AAAA2222")
    with pytest.raises(RuntimeError):
        service.new_ticket(db)


def test_register_requires_kiosk_token(client, db, refs):
    r = client.post("/api/v1/kiosk/visits", headers=auth_header(make_user(db)), json=body(refs))
    assert r.status_code == 401


def test_kiosk_overwrite_of_existing_visitor_is_recorded(client, db, kiosk, refs):
    client.post("/api/v1/kiosk/visits", headers=kiosk, json=body(refs))
    client.post("/api/v1/kiosk/visits", headers=kiosk, json=body(refs, phone="0899 1111 2222", name="Budi Lain"))
    e = db.query(AuditEvent).filter_by(action="REGISTER").order_by(AuditEvent.id.desc()).first()
    assert sorted(e.detail["visitor_changed"]) == ["name", "phone"]
    assert "089911112222" not in str(e.detail)
    assert db.query(Visitor).filter_by(id_number="3174012345670001").one().needs_review is True


def test_register_claims_document(client, db, kiosk, refs, isolated_media):
    from app.documents.models import PendingDocument
    from app.visitors.models import VisitorDocument

    b = body(refs)
    pending_key = db.query(PendingDocument).filter_by(token=b["document_token"]).one().storage_key
    ticket = client.post("/api/v1/kiosk/visits", headers=kiosk, json=b).json()["ticket_code"]
    visit = db.query(VisitRequest).filter_by(ticket_code=ticket).one()
    doc = db.query(VisitorDocument).filter_by(visit_request_id=visit.id, document_type="ID_CARD").one()
    assert doc.storage_key == f"visitors/{visit.visitor_id}/id_card/{doc.id}.jpg"
    assert (doc.source, doc.mime) == ("SCANNER", "image/jpeg")
    assert (isolated_media / doc.storage_key).is_file() and not (isolated_media / pending_key).exists()
    assert db.query(PendingDocument).filter_by(token=b["document_token"]).count() == 0  # single use


@pytest.mark.parametrize("case", ["other_kiosk", "used", "expired", "unknown", "wrong_type"])
def test_token_misuse_rejected(client, db, kiosk, refs, case):
    if case == "other_kiosk":
        token = make_pending(db, make_kiosk(db, "Kiosk Lain")[0].id)
    elif case == "used":
        token = refs["token"]()
        assert (
            client.post("/api/v1/kiosk/visits", headers=kiosk, json=body(refs, document_token=token)).status_code == 201
        )
    elif case == "expired":
        token = make_pending(db, _kiosk_id(db, kiosk), age_minutes=61)
    elif case == "wrong_type":
        token = make_pending(db, _kiosk_id(db, kiosk), id_type="SIM")
    else:
        token = "never-issued-token-0000"
    r = client.post("/api/v1/kiosk/visits", headers=kiosk, json=body(refs, document_token=token))
    assert (r.status_code, r.json()["detail"]) == (422, "invalid_document")


def _kiosk_id(db, header):
    from app.auth.deps import hash_kiosk_token
    from app.kiosk.models import KioskDevice

    return db.query(KioskDevice).filter_by(token_hash=hash_kiosk_token(header["X-Kiosk-Token"])).one().id


def test_document_token_required(client, kiosk, refs):
    b = body(refs)
    del b["document_token"]
    assert client.post("/api/v1/kiosk/visits", headers=kiosk, json=b).status_code == 422


def test_face_photo_stored(client, db, kiosk, refs):
    import base64
    import io

    from PIL import Image

    from app.visitors.models import VisitorDocument

    buf = io.BytesIO()
    Image.new("RGB", (64, 64), "gray").save(buf, "JPEG")
    r = client.post(
        "/api/v1/kiosk/visits", headers=kiosk, json=body(refs, face_photo=base64.b64encode(buf.getvalue()).decode())
    )
    visit = db.query(VisitRequest).filter_by(ticket_code=r.json()["ticket_code"]).one()
    face = db.query(VisitorDocument).filter_by(visit_request_id=visit.id, document_type="FACE_PHOTO").one()
    assert face.source == "CAMERA" and face.storage_key.startswith(f"visitors/{visit.visitor_id}/face_photo/")


def test_keep_contact_uses_stored_phone_and_email(client, db, kiosk, refs):
    from app.visitors.models import Visitor

    client.post("/api/v1/kiosk/visits", headers=kiosk, json=body(refs))
    b = body(refs, keep_contact=True)
    del b["phone"], b["email"]
    assert client.post("/api/v1/kiosk/visits", headers=kiosk, json=b).status_code == 201
    v = db.query(Visitor).filter_by(id_number="3174012345670001").one()
    assert (v.phone, v.email) == ("081234567890", "budi@contoh.co.id")


def test_keep_contact_for_unknown_visitor_rejected(client, kiosk, refs):
    b = body(refs, keep_contact=True, id_number="3174012345679999")
    del b["phone"], b["email"]
    assert client.post("/api/v1/kiosk/visits", headers=kiosk, json=b).status_code == 422


def test_phone_required_without_keep_contact(client, kiosk, refs):
    b = body(refs)
    del b["phone"]
    assert client.post("/api/v1/kiosk/visits", headers=kiosk, json=b).status_code == 422


def test_kiosk_pendamping_and_seksi_are_stored_on_the_visit(client, db, kiosk, refs):
    r = client.post("/api/v1/kiosk/visits", headers=kiosk, json=with_devices(refs))
    assert r.status_code == 201
    visit = db.query(VisitRequest).filter_by(ticket_code=r.json()["ticket_code"]).one()
    assert (visit.escort_visitor_id, visit.seksi_staff_id) == (refs["escort_visitor_id"], refs["seksi_staff_id"])
    assert db.query(SeksiStaff).count() == 1  # picking a pendamping never adds to the Seksi PERKASA list
    detail = client.get(f"/api/v1/visits/{visit.id}", headers=auth_header(make_user(db))).json()
    assert detail["escort_person"]["name"] == "SLAMET RIYANTO" and detail["seksi_pkl"]["name"] == "Andika"


def test_old_visit_keeps_its_seksi_user_account(client, db):
    user = make_user(db, "SEKSI_PKL")
    old = make_visit(db, legacy_seksi_user_id=user.id)  # recorded before Seksi PERKASA came from Master Data
    detail = client.get(f"/api/v1/visits/{old.id}", headers=auth_header(make_user(db))).json()
    assert detail["seksi_pkl"]["name"] == user.name and detail["escort_person"] is None


def test_escort_from_deleted_or_unknown_visitor_rejected(client, db, kiosk, refs):
    from app.core import clock as c

    gone = make_visitor(db, deleted_at=c.now())
    for vid in (gone.id, 999_999):
        r = client.post("/api/v1/kiosk/visits", headers=kiosk, json=with_devices(refs, escort_visitor_id=vid))
        assert (r.status_code, r.json()["detail"]) == (422, "invalid_reference")


def test_people_search_for_the_pendamping_picker(client, db, kiosk):

    slamet = make_visitor(db, name="SLAMET RIYANTO")
    make_visitor(db, name="SLAMET WIDODO")
    for i in range(12):
        make_visitor(db, name=f"SLAMET {i}")
    find = lambda q: client.get("/api/v1/kiosk/people", params={"q": q}, headers=kiosk)  # noqa: E731
    hits = find("riyan").json()
    assert [h["name"] for h in hits] == ["SLAMET RIYANTO"]
    assert set(hits[0]) == {
        "id",
        "name",
        "id_type_id",
        "id_type_name",
        "id_number_masked",
        "company",
    }  # no phone, email, full ID
    assert "•" in hits[0]["id_number_masked"] and slamet.id_number not in str(hits)
    assert len(find("slamet").json()) == 8  # a short list, however many match
    assert find(slamet.id_number[:8]).json() == []  # part of a NIK finds nobody
    assert [h["id"] for h in find(slamet.id_number).json()] == [slamet.id]  # the whole NIK does
    assert find("sl").status_code == 422 and find("  sl ").status_code == 422
    assert find("%%%").json() == []  # no LIKE wildcards from the kiosk
    assert client.get("/api/v1/kiosk/people", params={"q": "slamet"}).status_code == 401


@pytest.mark.parametrize("field", ["name", "details", "email", "company"])
def test_nul_characters_are_a_422_not_a_500(client, kiosk, refs, field):
    value = {"name": "Budi\u0000 Santoso", "details": "x\u0000y", "email": "a\u0000@b.co", "company": "PT\u0000 A"}[
        field
    ]
    r = client.post("/api/v1/kiosk/visits", json=body(refs, **{field: value}), headers=kiosk)
    assert r.status_code == 422 and r.json()["detail"] == "invalid_characters"


def test_nul_in_a_query_string_is_a_422(client, db):
    from tests.conftest import auth_header, make_user

    r = client.get("/api/v1/audit", params={"q": "a\x00b"}, headers=auth_header(make_user(db)))
    assert r.status_code == 422


def test_database_errors_never_carry_query_values():
    from app.core.db import get_engine

    assert get_engine().hide_parameters  # a failed INSERT logs "[SQL parameters hidden]", not the NIK or name
