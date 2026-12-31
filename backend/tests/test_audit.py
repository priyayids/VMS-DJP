from datetime import datetime

from app.audit.models import AuditEvent
from app.audit.service import record
from app.auth.deps import load_staff
from app.visitors.models import Visitor
from tests.conftest import auth_header, make_user, make_visit

UTC_MIDNIGHT_WIB = "2026-10-20T17:00:00+00:00"  # = 2026-10-21 00:00 WIB


def test_audit_list_requires_permission(client, db):
    r = client.get("/api/v1/audit", headers=auth_header(make_user(db, "SEKSI_PKL")))
    assert r.status_code == 403


def test_audit_filters_by_date_and_action(client, db):
    admin = make_user(db)
    staff = load_staff(db, admin)
    record(db, action="APPROVE", entity_type="visit_request", entity_id=1, staff=staff)
    record(db, action="CREATE", entity_type="user", entity_id=2, staff=staff)
    db.add(
        AuditEvent(
            occurred_at=datetime.fromisoformat("2026-10-20T16:59:00+00:00"),
            actor_name="x",
            action="APPROVE",
            entity_type="visit_request",
        )
    )  # 23:59 WIB on the 20th
    db.add(
        AuditEvent(
            occurred_at=datetime.fromisoformat(UTC_MIDNIGHT_WIB),
            actor_name="x",
            action="APPROVE",
            entity_type="visit_request",
        )
    )  # 00:00 WIB on the 21st
    db.flush()
    h = auth_header(admin)
    body = client.get("/api/v1/audit", params={"action": "APPROVE"}, headers=h).json()
    assert {e["action"] for e in body["items"]} == {"APPROVE"} and body["total"] == 3
    on_21st = client.get("/api/v1/audit", params={"from": "2026-10-21", "to": "2026-10-21"}, headers=h).json()
    assert [e["at"][:19] for e in on_21st["items"]] == ["2026-10-20T17:00:00"]


def test_login_is_audited(client, db):
    u = make_user(db)
    client.post("/api/v1/auth/login", json={"username": u.username, "password": "secret-pass"})
    e = db.query(AuditEvent).filter_by(action="LOGIN", actor_user_id=u.id).one()
    assert e.actor_name == u.name


def test_failed_login_is_audited_without_password(client, db):
    client.post("/api/v1/auth/login", json={"username": "ghost", "password": "guess-123"})
    e = db.query(AuditEvent).filter_by(action="LOGIN_FAILED").one()
    assert e.detail == {"username": "ghost"} and e.ip == "testclient" and "guess-123" not in str(e.detail)


def test_audit_rows_carry_the_entity_name(client, db):
    admin = make_user(db)
    staff = load_staff(db, admin)
    visit = make_visit(db)
    record(db, action="APPROVE", entity_type="visit_request", entity_id=visit.id, staff=staff)
    record(db, action="UPDATE", entity_type="user", entity_id=admin.id, staff=staff)
    record(db, action="EXPORT", entity_type="report", entity_id=None, staff=staff)
    db.flush()
    items = client.get("/api/v1/audit", headers=auth_header(admin)).json()["items"]
    names = {e["entity_type"]: e["entity_name"] for e in items if e["action"] != "LOGIN"}
    assert names == {"visit_request": db.get(Visitor, visit.visitor_id).name, "user": admin.name, "report": None}


def _sheet(content: bytes) -> list[list]:
    import io

    from openpyxl import load_workbook

    return [list(row) for row in load_workbook(io.BytesIO(content)).active.iter_rows(values_only=True)]


def test_audit_rows_carry_the_readable_summary(client, db):
    admin = make_user(db)
    staff = load_staff(db, admin)
    visit = make_visit(db)
    record(db, action="APPROVE", entity_type="visit_request", entity_id=visit.id, staff=staff,
           detail={"ticket_code": visit.ticket_code})  # fmt: skip
    record(db, action="EXPORT", entity_type="audit", entity_id=None, staff=staff,
           detail={"from": "2026-08-01", "to": None, "rows": 3})  # fmt: skip
    record(db, action="SOMETHING_NEW", entity_type="thing", entity_id=None, staff=staff)
    db.flush()
    items = client.get("/api/v1/audit", headers=auth_header(admin)).json()["items"]
    by_action = {e["action"]: e["summary"] for e in items}
    name = db.get(Visitor, visit.visitor_id).name
    approve = by_action["APPROVE"]
    assert approve.startswith("Menyetujui kunjungan ") and f"(tiket {visit.ticket_code})" in approve
    assert name.split()[0].lower() in by_action["APPROVE"].lower()
    assert by_action["EXPORT"] == "Mengunduh log aktivitas 1 Agu 2026 – hari ini: 3 baris"
    assert by_action["SOMETHING_NEW"] == "Something New"


def test_person_name_matches_the_admin_display():
    from app.audit.describe import person_name

    assert person_name("BUDI BIN SANTOSO") == "Budi bin Santoso"
    assert person_name("o'neil-smith") == "O'Neil-Smith"
    assert person_name("McDonald JOHN") == "McDonald John"
    assert person_name("user 12") == "user 12"  # looks like a code: kept


def test_activity_labels_match_the_frontend():
    import re
    from pathlib import Path

    from app.audit.describe import ACTIVITY_LABEL

    ts = (Path(__file__).parents[2] / "frontend/src/admin/labels.ts").read_text()
    block = ts[ts.index("const ACTIVITY:") : ts.index("};", ts.index("const ACTIVITY:"))]
    front = dict(re.findall(r'"?([A-Z_-]+)"?: \{ label: "([^"]+)"', block))
    assert front == ACTIVITY_LABEL


def test_audit_export_needs_both_permissions(client, db):
    from app.rbac.models import Role, RolePermission

    make_user(db)  # seeds roles
    role = Role(code="AUDITOR", name="Auditor")
    db.add(role)
    db.flush()
    db.add(RolePermission(role_id=role.id, permission_code="audit.view"))
    db.flush()
    for user in (make_user(db, "SEKSI_PKL"), make_user(db, "AUDITOR")):
        assert client.get("/api/v1/audit/export.xlsx", headers=auth_header(user)).status_code == 403


def test_audit_export_writes_the_filtered_log_and_is_audited(client, db):
    admin = make_user(db)
    staff = load_staff(db, admin)
    db.add(AuditEvent(actor_name="-attacker", action="LOGIN_FAILED", entity_type="user", ip="10.0.0.7",
                      detail={"username": "x"}))  # fmt: skip
    record(db, action="CREATE", entity_type="user", entity_id=admin.id, staff=staff)
    db.flush()
    r = client.get("/api/v1/audit/export.xlsx", params={"action": "LOGIN_FAILED"}, headers=auth_header(admin))
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert 'filename="log-aktivitas-awal-' in r.headers["content-disposition"]
    rows = _sheet(r.content)
    assert rows[0] == ["Waktu", "Pengguna", "Aktivitas", "Keterangan", "IP"]
    assert len(rows) == 2 and isinstance(rows[1][0], datetime)
    assert rows[1][1:3] == ["'-attacker", "Login gagal"] and rows[1][4] == "10.0.0.7"  # formula text neutralised
    assert rows[1][3].startswith("Percobaan masuk gagal")
    e = db.query(AuditEvent).filter_by(action="EXPORT", entity_type="audit").one()
    assert e.actor_user_id == admin.id and e.detail["action"] == "LOGIN_FAILED" and e.detail["rows"] == 1


def test_search_finds_what_the_sentence_shows(client, db):
    admin = make_user(db)
    staff = load_staff(db, admin)
    visit = make_visit(db)
    name = db.get(Visitor, visit.visitor_id).name
    record(db, action="APPROVE", entity_type="visit_request", entity_id=visit.id, staff=staff,
           detail={"ticket_code": visit.ticket_code})  # fmt: skip
    record(db, action="KIOSK_BUILDING_LOOKUP", entity_type="building_badge", entity_id=None, staff=staff,
           detail={"badge": "T-11", "found": False})  # fmt: skip
    record(db, action="KIOSK_BUILDING_LOOKUP", entity_type="building_badge", entity_id=None, staff=staff,
           detail={"code": "0072", "found": False})  # fmt: skip
    db.flush()
    h = auth_header(admin)
    for q, action in ((name.split()[0], "APPROVE"), (visit.ticket_code, "APPROVE"), ("T-11", "KIOSK_BUILDING_LOOKUP"),
                      ("0072", "KIOSK_BUILDING_LOOKUP")):  # fmt: skip
        found = {e["action"] for e in client.get("/api/v1/audit", params={"q": q}, headers=h).json()["items"]}
        assert action in found, q


def test_sentences_keep_staff_names_and_say_what_was_filtered():
    from app.audit.describe import describe

    assert describe("UPDATE", "role", 3, "Auditor QA", {"added": ["x"], "removed": []}, None).endswith(
        "Auditor QA: 1 ditambah, 0 dicabut"
    )
    assert describe("APPROVE", "visit_request", 1, "BUDI SANTOSO", {}, None) == "Menyetujui kunjungan Budi Santoso"
    assert describe("KIOSK_BUILDING_LOOKUP", "building_badge", None, None, {"badge": "T-9", "found": False}, None) == (
        "Kiosk mencari Kartu Visitor T-9 di data gedung: tidak ditemukan"
    )  # legacy detail key
    assert describe("KIOSK_BUILDING_LOOKUP", "building_badge", None, None, {"code": "0007", "found": True}, None) == (
        "Kiosk mencari Kartu Visitor 0007 di data gedung"
    )
    text = describe("EXPORT", "audit", None, None, {"action": "LOGIN_FAILED", "rows": 2}, None)
    assert "aktivitas Login gagal" in text and text.endswith(": 2 baris")
