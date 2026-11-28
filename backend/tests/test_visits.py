from datetime import UTC, date, datetime

import pytest

from app.audit.models import AuditEvent
from app.core import clock
from app.masters.models import SeksiStaff
from app.visits.models import Attendance, VisitDevice
from tests.conftest import auth_header, make_user, make_visit

NOW = datetime(2026, 10, 28, 3, 0, tzinfo=UTC)  # 10:00 WIB on 2026-10-28
TODAY = date(2026, 10, 28)


@pytest.fixture(autouse=True)
def fixed_now(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOW)


def at(monkeypatch, iso: str):
    monkeypatch.setattr(clock, "now", lambda: datetime.fromisoformat(iso))


@pytest.fixture
def escort(db):
    s = SeksiStaff(name="Andika")
    db.add(s)
    db.flush()
    return s.id


@pytest.fixture
def pkl(db):
    return auth_header(make_user(db, "SEKSI_PKL"))


def post(client, h, path, **json):
    return client.post(f"/api/v1{path}", headers=h, json=json or None)


def test_approve_then_checkin_then_checkout_audited(client, db, pkl, escort):
    v = make_visit(db, start_date=TODAY)
    assert post(client, pkl, f"/visits/{v.id}/approve").json()["status"] == "APPROVED"
    r = post(client, pkl, f"/visits/{v.id}/checkin", escort_staff_id=escort)
    assert r.status_code == 200 and r.json()["open_attendance_id"]
    r = post(client, pkl, f"/attendance/{r.json()['open_attendance_id']}/checkout")
    assert r.status_code == 200 and r.json()["open_attendance_id"] is None
    actions = [
        e.action
        for e in db.query(AuditEvent).filter_by(entity_type="visit_request", entity_id=v.id).order_by(AuditEvent.id)
    ]
    assert actions == ["APPROVE", "CHECK-IN", "CHECK-OUT"]


def test_reject_requires_reason_and_stores_it(client, db, pkl):
    v = make_visit(db, start_date=TODAY)
    assert post(client, pkl, f"/visits/{v.id}/reject", reason=" ").status_code == 422
    r = post(client, pkl, f"/visits/{v.id}/reject", reason="Jadwal bentrok")
    assert (r.json()["status"], r.json()["reject_reason"]) == ("REJECTED", "Jadwal bentrok")


def test_approve_twice_409_invalid_status(client, db, pkl):
    v = make_visit(db, start_date=TODAY)
    post(client, pkl, f"/visits/{v.id}/approve")
    r = post(client, pkl, f"/visits/{v.id}/approve")
    assert (r.status_code, r.json()["detail"]) == (409, "invalid_status")


def test_checkin_pending_409_not_approved(client, db, pkl, escort):
    v = make_visit(db, start_date=TODAY)
    r = post(client, pkl, f"/visits/{v.id}/checkin", escort_staff_id=escort)
    assert (r.status_code, r.json()["detail"]) == (409, "not_approved")


def test_double_checkin_409_already_inside(client, db, pkl, escort):
    v = make_visit(db, start_date=TODAY, status="APPROVED")
    assert post(client, pkl, f"/visits/{v.id}/checkin", escort_staff_id=escort).status_code == 200
    r = post(client, pkl, f"/visits/{v.id}/checkin", escort_staff_id=escort)
    assert (r.status_code, r.json()["detail"]) == (409, "already_inside")
    assert db.query(Attendance).filter_by(visit_request_id=v.id, checked_out_at=None).count() == 1


def test_checkin_respects_jakarta_day(client, db, pkl, escort, monkeypatch):
    v = make_visit(db, start_date=date(2026, 10, 29), status="APPROVED")
    user = make_user(db, "SEKSI_PKL")
    at(monkeypatch, "2026-10-28T16:00:00+00:00")  # 23:00 WIB on the 28th
    r = post(client, auth_header(user), f"/visits/{v.id}/checkin", escort_staff_id=escort)
    assert (r.status_code, r.json()["detail"]) == (409, "outside_dates")
    at(monkeypatch, "2026-10-28T23:30:00+00:00")  # 06:30 WIB on the 29th (a new shift: log in again)
    assert post(client, auth_header(user), f"/visits/{v.id}/checkin", escort_staff_id=escort).status_code == 200


def test_reentry_after_checkout_same_day_allowed(client, db, pkl, escort):
    v = make_visit(db, start_date=TODAY, status="APPROVED")
    aid = post(client, pkl, f"/visits/{v.id}/checkin", escort_staff_id=escort).json()["open_attendance_id"]
    post(client, pkl, f"/attendance/{aid}/checkout")
    r = post(client, pkl, f"/visits/{v.id}/checkin", escort_staff_id=escort)
    assert r.status_code == 200 and len(r.json()["attendance"]) == 2


def test_checkout_overnight_allowed(client, db, pkl, escort, monkeypatch):
    v = make_visit(db, start_date=TODAY, status="APPROVED")
    aid = post(client, pkl, f"/visits/{v.id}/checkin", escort_staff_id=escort).json()["open_attendance_id"]
    at(monkeypatch, "2026-10-29T01:00:00+00:00")  # next morning, after the visit's end date
    morning_shift = auth_header(make_user(db, "SECURITY"))
    assert post(client, morning_shift, f"/attendance/{aid}/checkout").status_code == 200


def test_checkout_twice_409(client, db, pkl, escort):
    v = make_visit(db, start_date=TODAY, status="APPROVED")
    aid = post(client, pkl, f"/visits/{v.id}/checkin", escort_staff_id=escort).json()["open_attendance_id"]
    post(client, pkl, f"/attendance/{aid}/checkout")
    r = post(client, pkl, f"/attendance/{aid}/checkout")
    assert (r.status_code, r.json()["detail"]) == (409, "already_checked_out")


def test_checkin_requires_active_escort(client, db, pkl, escort):
    v = make_visit(db, start_date=TODAY, status="APPROVED")
    db.get(SeksiStaff, escort).active = False
    db.flush()
    r = post(client, pkl, f"/visits/{v.id}/checkin", escort_staff_id=escort)
    assert (r.status_code, r.json()["detail"]) == (422, "invalid_reference")


def test_by_ticket_normalizes_input(client, db, pkl):
    v = make_visit(db, ticket_code="K7Q29XMA")
    r = client.get("/api/v1/visits/by-ticket/k7q2-9xma", headers=pkl)
    assert r.json()["id"] == v.id
    r = client.get("/api/v1/visits/by-ticket/NOPE0000", headers=pkl)
    assert (r.status_code, r.json()["detail"]) == (404, "ticket_not_found")


def test_approve_checkin_needs_both_permissions(client, db, escort):
    v = make_visit(db, start_date=TODAY)
    security = auth_header(make_user(db, "SECURITY"))
    assert post(client, security, f"/visits/{v.id}/approve-checkin", escort_staff_id=escort).status_code == 403
    r = post(client, auth_header(make_user(db, "SEKSI_PKL")), f"/visits/{v.id}/approve-checkin", escort_staff_id=escort)
    assert r.status_code == 200 and r.json()["status"] == "APPROVED" and r.json()["open_attendance_id"]


def test_approve_checkin_outside_dates_changes_nothing(client, db, pkl, escort):
    v = make_visit(db, start_date=date(2026, 10, 30))
    r = post(client, pkl, f"/visits/{v.id}/approve-checkin", escort_staff_id=escort)
    assert (r.status_code, r.json()["detail"]) == (409, "outside_dates")
    db.refresh(v)
    assert v.status == "PENDING"


def test_security_cannot_approve(client, db):
    v = make_visit(db, start_date=TODAY)
    assert post(client, auth_header(make_user(db, "SECURITY")), f"/visits/{v.id}/approve").status_code == 403


def test_visit_detail_masks_id(client, db, pkl):
    v = make_visit(db)
    r = client.get(f"/api/v1/visits/{v.id}", headers=pkl)
    assert r.status_code == 200 and "•" in r.json()["visitor"]["id_number_masked"]


def test_list_filters_status_and_date(client, db, pkl):
    a = make_visit(db, start_date=TODAY)
    make_visit(db, start_date=date(2026, 10, 30))
    make_visit(db, start_date=TODAY, status="APPROVED")
    body = client.get("/api/v1/visits", params={"status": "PENDING", "date": str(TODAY)}, headers=pkl).json()
    assert [x["id"] for x in body["items"]] == [a.id] and body["total"] == 1


def test_list_rows_count_devices(client, db, pkl):
    with_devices, plain = make_visit(db, start_date=TODAY), make_visit(db, start_date=TODAY)
    db.add_all(
        [
            VisitDevice(visit_request_id=with_devices.id, device_type=t, device_brand="Dell", purpose="Konfigurasi")
            for t in ("Laptop", "Switch")
        ]
    )
    db.flush()
    rows = {x["id"]: x["device_count"] for x in client.get("/api/v1/visits", headers=pkl).json()["items"]}
    assert (rows[with_devices.id], rows[plain.id]) == (2, 0)


def test_list_filters_date_range_and_presence(client, db, pkl):
    def ids(**params):
        return {x["id"] for x in client.get("/api/v1/visits", params=params, headers=pkl).json()["items"]}

    def entry(v, out):
        db.add(
            Attendance(visit_request_id=v.id, checked_in_at=datetime(2026, 10, 28, 2, tzinfo=UTC), checked_out_at=out)
        )
        db.flush()

    waiting = make_visit(db, start_date=TODAY, status="APPROVED")
    inside = make_visit(db, start_date=date(2026, 10, 27), end_date=TODAY, status="APPROVED")
    entry(inside, None)
    left = make_visit(db, start_date=date(2026, 11, 2), status="APPROVED")
    entry(left, datetime(2026, 10, 28, 3, tzinfo=UTC))
    # overlap: the range 25-27 Oct catches the visit running 27-28 Oct only
    assert ids(date_from="2026-10-25", date_to="2026-10-27") == {inside.id}
    assert ids(date_from="2026-10-28") == {waiting.id, inside.id, left.id}
    assert ids(date_to="2026-10-28") == {waiting.id, inside.id}
    assert ids(status="APPROVED", presence="NONE") == {waiting.id}
    assert ids(status="APPROVED", presence="IN") == {inside.id}  # inside now only, not those who left
    assert ids(status="APPROVED", presence="OUT") == {left.id}
    rows = client.get("/api/v1/visits", headers=pkl).json()["items"]
    assert {x["id"]: x["presence"] for x in rows} == {waiting.id: "NONE", inside.id: "IN", left.id: "OUT"}


def test_attendance_inside_and_left_today(client, db, pkl, escort):
    v1 = make_visit(db, start_date=TODAY, status="APPROVED")
    v2 = make_visit(db, start_date=TODAY, status="APPROVED")
    post(client, pkl, f"/visits/{v1.id}/checkin", escort_staff_id=escort)
    aid = post(client, pkl, f"/visits/{v2.id}/checkin", escort_staff_id=escort).json()["open_attendance_id"]
    post(client, pkl, f"/attendance/{aid}/checkout")
    inside = client.get("/api/v1/attendance", params={"state": "inside"}, headers=pkl).json()
    left = client.get("/api/v1/attendance", params={"state": "left_today"}, headers=pkl).json()
    assert v1.id in [x["visit_id"] for x in inside] and v2.id not in [x["visit_id"] for x in inside]
    assert [x["visit_id"] for x in left] == [v2.id]
