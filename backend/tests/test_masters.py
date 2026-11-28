from datetime import date

from app.audit.models import AuditEvent
from app.masters.models import Floor, VisitPurpose
from app.visitors.models import Company
from tests.conftest import auth_header, make_kiosk, make_user, make_visit


def test_master_crud_and_soft_delete(client, db):
    h = auth_header(make_user(db))
    r = client.post("/api/v1/masters/floors", headers=h, json={"name": "Lantai 2 - DC DJP", "description": "DC"})
    assert r.status_code == 201
    fid = r.json()["id"]
    body = {"name": "Lantai 2 - DC", "description": "DC", "sort_order": 1}
    assert client.put(f"/api/v1/masters/floors/{fid}", headers=h, json=body).json()["name"] == "Lantai 2 - DC"
    assert client.delete(f"/api/v1/masters/floors/{fid}", headers=h).status_code == 204
    assert fid not in [f["id"] for f in client.get("/api/v1/masters/floors", headers=h).json()]
    assert db.get(Floor, fid).active is False  # kept for visits and reports
    assert client.put(f"/api/v1/masters/floors/{fid}", headers=h, json=body).status_code == 404
    assert client.delete(f"/api/v1/masters/floors/{fid}", headers=h).status_code == 404
    assert db.query(AuditEvent).filter_by(entity_type="master:floors", action="DELETE", entity_id=fid).count() == 1
    # the same name again is a new, ordinary item
    r = client.post("/api/v1/masters/floors", headers=h, json={"name": "Lantai 2 - DC"})
    assert r.status_code == 201 and r.json()["id"] != fid


def test_deleted_master_still_named_in_report(client, db):
    floor, purpose = Floor(name="Lantai 9"), VisitPurpose(name="Audit Lama")
    db.add_all([floor, purpose])
    db.flush()
    v = make_visit(db, start_date=date(2026, 10, 20), status="APPROVED", floor_id=floor.id, purpose_id=purpose.id)
    h = auth_header(make_user(db))
    client.delete(f"/api/v1/masters/floors/{floor.id}", headers=h)
    client.delete(f"/api/v1/masters/purposes/{purpose.id}", headers=h)
    rows = client.get("/api/v1/reports/visits", params={"from": "2026-10-01", "to": "2026-10-31"}, headers=h).json()
    row = next(r for r in rows["items"] if r["ticket_code"] == v.ticket_code)
    assert (row["floor"], row["purpose"]) == ("Lantai 9", "Audit Lama")


def test_master_delete_requires_master_manage(client, db):
    f = Floor(name="DC")
    db.add(f)
    db.flush()
    assert (
        client.delete(f"/api/v1/masters/floors/{f.id}", headers=auth_header(make_user(db, "SEKSI_PKL"))).status_code
        == 403
    )


def test_master_write_requires_master_manage(client, db):
    h = auth_header(make_user(db, "SEKSI_PKL"))
    assert client.get("/api/v1/masters/purposes", headers=h).status_code == 200
    assert client.post("/api/v1/masters/purposes", headers=h, json={"name": "Monitoring"}).status_code == 403


def test_unknown_kind_404(client, db):
    assert client.get("/api/v1/masters/planets", headers=auth_header(make_user(db))).status_code == 404


def test_master_name_required_422(client, db):
    h = auth_header(make_user(db))
    assert client.post("/api/v1/masters/floors", headers=h, json={"name": "  "}).status_code == 422


def test_masters_require_login(client):
    assert client.get("/api/v1/masters/floors").status_code == 401


def test_kiosk_options_only_active_and_seksi_from_master_data(client, db):
    from app.masters.models import SeksiStaff

    rina, budi = SeksiStaff(name="Rina", sort_order=2), SeksiStaff(name="Budi", sort_order=1)
    db.add_all(
        [
            Floor(name="DC", sort_order=2),
            Floor(name="UPS", sort_order=1),
            Floor(name="Old", active=False),
            VisitPurpose(name="Monitoring"),
            rina,
            budi,
            SeksiStaff(name="Gone", active=False),
        ]
    )
    make_user(db, "SEKSI_PKL")  # a user account is no longer a kiosk choice
    db.flush()
    _, token = make_kiosk(db)
    body = client.get("/api/v1/kiosk/options", headers={"X-Kiosk-Token": token}).json()
    assert [f["name"] for f in body["floors"]][:2] == ["UPS", "DC"] and "Old" not in str(body["floors"])
    assert body["seksi_pkl"] == [{"id": budi.id, "name": "Budi"}, {"id": rina.id, "name": "Rina"}]  # Master Data order
    assert set(body) == {
        "id_types",
        "floors",
        "purposes",
        "device_types",
        "device_brands",
        "seksi_pkl",
        "building_badge_prefix",
    }
    assert {"id", "code", "name", "format", "min_length", "max_length", "charset"} == set(
        body["id_types"][0]
    )  # code: kiosk only


def test_kiosk_options_requires_kiosk_token(client, db):
    assert client.get("/api/v1/kiosk/options", headers=auth_header(make_user(db))).status_code == 401


def test_companies_autocomplete_matches_substring_and_typo(client, db):
    db.add_all(
        [
            Company(name="PT. KOSTARINDO KARYA MANDIRI", normalized_name="KOSTARINDO KARYA MANDIRI"),
            Company(name="PT PNI", normalized_name="PNI"),
        ]
    )
    db.flush()
    _, token = make_kiosk(db)
    k = {"X-Kiosk-Token": token}
    assert [c["name"] for c in client.get("/api/v1/companies?q=kostarindo", headers=k).json()] == [
        "PT. KOSTARINDO KARYA MANDIRI"
    ]
    assert "PT. KOSTARINDO KARYA MANDIRI" in [
        c["name"] for c in client.get("/api/v1/companies?q=kostarndo", headers=k).json()
    ]
    assert client.get("/api/v1/companies?q=pni", headers=auth_header(make_user(db))).status_code == 200
    assert client.get("/api/v1/companies?q=p", headers=k).status_code == 422


def test_companies_requires_auth(client):
    assert client.get("/api/v1/companies?q=pni").status_code == 401
