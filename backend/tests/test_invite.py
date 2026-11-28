"""Employee guest registration from the admin (POST /visits/invite): one screen, files uploaded, still PENDING."""

import base64
import io
from datetime import date

import pytest
from PIL import Image

from app.audit.models import AuditEvent
from app.core import clock
from app.masters.models import Floor, SeksiStaff, VisitPurpose
from app.visitors.models import VisitorDocument
from app.visits.models import VisitRequest
from tests.conftest import auth_header, make_user, make_visitor, type_id, with_type_id

TODAY = date(2026, 10, 28)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def jpeg(colour=(200, 30, 30), size=(640, 400)) -> str:
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, "JPEG")
    return base64.b64encode(out.getvalue()).decode()


@pytest.fixture
def refs(db):
    p, f, s = VisitPurpose(name="Monitoring"), Floor(name="Lantai 2"), SeksiStaff(name="Andika")
    db.add_all([p, f, s])
    db.flush()
    return {"purpose_id": p.id, "floor_id": f.id, "seksi_staff_id": s.id}


def body(refs, **kw):
    b = {
        "id_type": "KTP",
        "id_number": "3174012345670001",
        "name": "Budi Tamu",
        "phone": "0812 3456 7890",
        "email": "budi@contoh.co.id",
        "company": "PT Contoh",
        "purpose_id": refs["purpose_id"],
        "floor_id": refs["floor_id"],
        "start_date": str(TODAY),
        "end_date": str(TODAY),
        "details": "Rapat koordinasi",
        "id_card": jpeg(),
        "face_photo": jpeg((30, 30, 200), (480, 480)),
    }
    return with_type_id(b | kw)


def test_employee_registers_a_guest_pending_with_uploaded_documents(client, db, refs):
    employee = make_user(db)  # the system role holds every permission, visit.invite included
    r = client.post("/api/v1/visits/invite", json=body(refs), headers=auth_header(employee))
    assert r.status_code == 201
    visit = db.get(VisitRequest, r.json()["id"])
    assert visit.ticket_code == r.json()["ticket_code"]
    assert (visit.status, visit.entry_mode, visit.registered_by_user_id, visit.kiosk_id) == (
        "PENDING",
        "STAFF",
        employee.id,
        None,
    )
    docs = {d.document_type: d for d in db.query(VisitorDocument).filter_by(visit_request_id=visit.id)}
    assert set(docs) == {"ID_CARD", "FACE_PHOTO"} and docs["ID_CARD"].source == "UPLOAD"
    e = db.query(AuditEvent).filter_by(action="REGISTER", entity_id=visit.id).one()
    assert e.actor_user_id == employee.id  # who registered the guest
    detail = client.get(f"/api/v1/visits/{visit.id}", headers=auth_header(employee)).json()
    assert detail["registered_by"]["name"] == employee.name


def test_invite_with_devices_needs_pendamping_and_seksi(client, db, refs):
    h = auth_header(make_user(db))
    devices = {"devices": [{"type": "Laptop", "brand": "Dell", "purpose": "Konfigurasi"}]}
    assert client.post("/api/v1/visits/invite", json=body(refs, **devices), headers=h).status_code == 422
    escort = make_visitor(db, name="SLAMET RIYANTO")
    ok = body(refs, **devices, escort_visitor_id=escort.id, seksi_staff_id=refs["seksi_staff_id"])
    r = client.post("/api/v1/visits/invite", json=ok, headers=h)
    assert r.status_code == 201
    assert db.get(VisitRequest, r.json()["id"]).escort_visitor_id == escort.id


def test_invite_requires_the_permission_and_a_real_image(client, db, refs):
    assert client.post("/api/v1/visits/invite", json=body(refs)).status_code == 401
    guard = auth_header(make_user(db, "SECURITY"))
    assert client.post("/api/v1/visits/invite", json=body(refs), headers=guard).status_code == 403
    h = auth_header(make_user(db))
    not_an_image = base64.b64encode(b"%PDF-1.4 " + b"x" * 200).decode()
    r = client.post("/api/v1/visits/invite", json=body(refs, id_card=not_an_image), headers=h)
    assert (r.status_code, r.json()["detail"]) == (422, "invalid_image")
    assert client.post("/api/v1/visits/invite", json=body(refs, id_card=None), headers=h).status_code == 422


def test_invite_lookup_fills_a_returning_guest_and_is_audited(client, db):
    employee = make_user(db)
    v = make_visitor(db, name="RINA KEMBALI", id_number="3175011508850004")
    look = lambda n: client.post(  # noqa: E731
        "/api/v1/visits/invite/lookup",
        json={"id_type_id": type_id("KTP"), "id_number": n},
        headers=auth_header(employee),
    )
    assert look(v.id_number).json()["name"] == "RINA KEMBALI"
    e = db.query(AuditEvent).filter_by(action="KIOSK_RETURNING_LOOKUP", entity_id=v.id).one()
    assert e.detail == {"via": "staff"} and e.actor_user_id == employee.id
    assert look("3175011508850099").json() is None
    assert look("31750115").status_code == 422
