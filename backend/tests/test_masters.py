from app.masters.models import Floor, VisitPurpose
from app.visitors.models import Company
from tests.conftest import auth_header, make_kiosk, make_user


def test_master_crud_and_deactivate(client, db):
    h = auth_header(make_user(db))
    r = client.post("/api/v1/masters/floors", headers=h, json={"name": "Lantai 2 - DC DJP", "description": "DC"})
    assert r.status_code == 201
    fid = r.json()["id"]
    r = client.put(
        f"/api/v1/masters/floors/{fid}",
        headers=h,
        json={"name": "Lantai 2 - DC DJP", "description": "DC", "active": False, "sort_order": 1},
    )
    assert r.json()["active"] is False
    assert fid not in [f["id"] for f in client.get("/api/v1/masters/floors", headers=h).json()]
    assert fid in [f["id"] for f in client.get("/api/v1/masters/floors?include_inactive=true", headers=h).json()]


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


def test_kiosk_options_only_active_and_seksi_from_permission(client, db):
    db.add_all(
        [
            Floor(name="DC", sort_order=2),
            Floor(name="UPS", sort_order=1),
            Floor(name="Old", active=False),
            VisitPurpose(name="Monitoring"),
        ]
    )
    pkl = make_user(db, "SEKSI_PKL")
    make_user(db, "SEKSI_PKL", active=False)
    make_user(db, "SECURITY")
    make_user(db, "SUPER_ADMIN")
    _, token = make_kiosk(db)
    body = client.get("/api/v1/kiosk/options", headers={"X-Kiosk-Token": token}).json()
    assert [f["name"] for f in body["floors"]][:2] == ["UPS", "DC"] and "Old" not in str(body["floors"])
    assert body["seksi_pkl"] == [{"id": pkl.id, "name": pkl.name}]
    assert set(body) == {"floors", "purposes", "escort_staff", "device_types", "device_brands", "seksi_pkl"}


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
