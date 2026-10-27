import re
from datetime import date, timedelta

import pytest

from app.audit.models import AuditEvent
from app.core import clock
from app.masters.models import EscortStaff, Floor, VisitPurpose
from app.visitors.models import Visitor
from app.visits import service
from app.visits.models import VisitDevice, VisitRequest
from tests.conftest import auth_header, make_kiosk, make_user, make_visit

TODAY = date(2026, 10, 28)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


@pytest.fixture
def kiosk(db):
    return {"X-Kiosk-Token": make_kiosk(db)[1]}


@pytest.fixture
def refs(db):
    p, f, s = VisitPurpose(name="Monitoring"), Floor(name="Lantai 2 - DC DJP"), EscortStaff(name="Andika")
    db.add_all([p, f, s])
    db.flush()
    return {"purpose_id": p.id, "floor_id": f.id, "escort_staff_id": s.id, "pkl": make_user(db, "SEKSI_PKL")}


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
    }
    return b | kw


def with_devices(refs, **kw):
    return body(
        refs,
        devices=[{"type": "Laptop", "brand": "Dell", "purpose": "Konfigurasi"}],
        escort_staff_id=refs["escort_staff_id"],
        seksi_pkl_user_id=refs["pkl"].id,
        **kw,
    )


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
    ],
)
def test_invalid_fields_422(client, kiosk, refs, override):
    assert client.post("/api/v1/kiosk/visits", headers=kiosk, json=body(refs, **override)).status_code == 422


def test_multi_day_visit_accepted(client, kiosk, refs):
    r = client.post("/api/v1/kiosk/visits", headers=kiosk, json=body(refs, end_date=str(TODAY + timedelta(days=3))))
    assert r.status_code == 201


def test_devices_require_escort_and_seksi(client, kiosk, refs):
    b = with_devices(refs)
    for missing in ("escort_staff_id", "seksi_pkl_user_id"):
        assert client.post("/api/v1/kiosk/visits", headers=kiosk, json=b | {missing: None}).status_code == 422
    bad_row = b | {"devices": [{"type": "Laptop", "brand": " ", "purpose": "x"}]}
    assert client.post("/api/v1/kiosk/visits", headers=kiosk, json=bad_row).status_code == 422


def test_inactive_purpose_rejected(client, db, kiosk, refs):
    db.get(VisitPurpose, refs["purpose_id"]).active = False
    db.flush()
    r = client.post("/api/v1/kiosk/visits", headers=kiosk, json=body(refs))
    assert (r.status_code, r.json()["detail"]) == (422, "invalid_reference")


def test_seksi_must_be_an_approver(client, db, kiosk, refs):
    security = make_user(db, "SECURITY")
    r = client.post("/api/v1/kiosk/visits", headers=kiosk, json=with_devices(refs) | {"seksi_pkl_user_id": security.id})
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
