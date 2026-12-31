"""Kartu Visitor: the kiosk reads today's open visit from the building-floor VMS (read only), then our own data."""

import io
from datetime import date

import pytest
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from app.building import source as building
from app.core import clock
from app.core.config import get_settings
from app.masters.models import Floor, VisitPurpose
from app.visitors.models import VisitorDocument
from app.visits.models import VisitRequest
from tests.conftest import make_kiosk, make_visitor, type_id

MOCK = "mysql+pymysql://{user}@127.0.0.1:53306/vms_kpdjpnew?charset=latin1"  # deploy/dev/building-db
TODAY = date(2026, 11, 28)
NIK = "3171010101900001"


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (120, 80), "white").save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def configured(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "building_db_url", MOCK.format(user="vms_ro:vms_ro"))
    monkeypatch.setattr(s, "building_area_id", "A-0003")  # as on site
    monkeypatch.setattr(s, "building_instansi_id", None)
    monkeypatch.setattr(s, "building_badge_prefix", "VST-")
    building._engine_for.cache_clear()
    yield s
    building._engine_for.cache_clear()


def _mock_reachable() -> bool:
    try:
        with create_engine(MOCK.format(user="vms_ro:vms_ro"), connect_args={"connect_timeout": 1}).connect():
            return True
    except OperationalError:
        return False


mock_db = pytest.mark.skipif(not _mock_reachable(), reason="mock building DB not running (deploy/dev/building-db)")


@mock_db
@pytest.mark.parametrize(
    ("number", "name"),
    [
        ("0001", "Budi Santoso"),  # same code in another section yesterday: only today's, in ours
        ("1", "Budi Santoso"),  # codes are 4 digits zero-padded: typed with or without the zeros
        ("0007", "Hendra Gunawan"),
        ("7", "Hendra Gunawan"),
        ("0008", None),  # reused badge: Eko's visit checked out
        ("0009", "Joko Susilo"),  # reused badge: Joko holds it now
        ("0010", None),  # checked out
        ("0011", None),  # yesterday, never checked out
        ("0013", None),  # another building section only
        ("0014", None),  # another building section only
        ("9999", None),  # no such visit
        ("VST-0001", None),  # visitor_numbadge is not the lookup key
        ("00011", None),  # exact match: not 0001 by a prefix match
        ("111", None),  # not 0111 or 0011 by a padded/prefix match
    ],
)
def test_active_visit_filters(configured, number, name):
    found = building.active_visit(number, clock.today())  # the mock is dated on its first start
    assert (found.name if found else None) == name


@pytest.mark.parametrize(
    ("card", "face", "path"),
    [
        ("-47FLxwMXRJ.jpg", "dir_uploads/visitor/area_3/webcam/LUIS STEVEN-6b1b.png",
         "dir_uploads/visitor/area_3/card/-47FLxwMXRJ.jpg"),  # as on site: the card file name only
        ("dir_uploads/x/card/a.jpg", "dir_uploads/x/webcam/b.png", "dir_uploads/x/card/a.jpg"),  # a path stays
        ("-47FLxwMXRJ.jpg", "", "-47FLxwMXRJ.jpg"),  # no face folder to borrow: unchanged, then not found
        ("", "dir_uploads/visitor/area_3/webcam/b.png", ""),
    ],
)  # fmt: skip
def test_card_file_name_gets_the_card_folder(card, face, path):
    assert building.card_path(card, face) == path


@mock_db
def test_the_card_found_is_fetchable(configured, monkeypatch):
    monkeypatch.setattr(configured, "building_media_url", "http://127.0.0.1:58080")  # the mock web server
    found = building.active_visit("1", clock.today())
    assert found.id_card_path == "dir_uploads/visitor/area_3/card/MOCK KTP-47FLxwMXRJ.jpeg"
    assert building.fetch_image(found.id_card_path, "http") and building.fetch_image(found.face_path, "http")


@mock_db
def test_instansi_filter(configured, monkeypatch):
    monkeypatch.setattr(configured, "building_instansi_id", "2")  # Dewi (code 0004) visits 2, Budi (0001) does not
    assert building.active_visit("1", clock.today()) is None
    found = building.active_visit("4", clock.today())
    assert found is not None and found.name == "Dewi Lestari"


@mock_db
def test_sessions_are_read_only_even_with_write_rights(configured, monkeypatch):
    monkeypatch.setattr(configured, "building_db_url", MOCK.format(user="root:root"))
    building._engine_for.cache_clear()
    with building._engine().connect() as c, pytest.raises(OperationalError, match="READ ONLY"):
        c.execute(text("DELETE FROM sets_transvisitor WHERE visitorID = -1"))


@pytest.mark.parametrize("path", ["http://evil/x.jpg", "../../etc/passwd", "dir_uploads/a\\b.jpg", ""])
def test_fetch_image_refuses_other_hosts_and_odd_paths(monkeypatch, path):
    monkeypatch.setattr(get_settings(), "building_media_url", "http://building.local")
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: pytest.fail("must not fetch"))
    assert building.fetch_image(path) is None


# The endpoint and the visit, with the building database replaced by a stub.


@pytest.fixture
def kiosk(db, configured, monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)
    device, token = make_kiosk(db)
    return device, {"X-Kiosk-Token": token}


def stub(monkeypatch, visit: building.BuildingVisit | None, image: bytes | None = None):
    monkeypatch.setattr(building, "active_visit", lambda number, today: visit)
    monkeypatch.setattr(building, "fetch_image", lambda path: image)


def visit_of(nik: str = NIK) -> building.BuildingVisit:
    return building.BuildingVisit(nik, "Budi Santoso", "081200000001", "PT Contoh", "/media/webcam/a.jpeg", "/m/b.jpeg")


def test_disabled_without_url(client, kiosk, monkeypatch):
    monkeypatch.setattr(get_settings(), "building_db_url", None)
    assert client.get("/api/v1/kiosk/options", headers=kiosk[1]).json()["building_badge_prefix"] is None
    assert client.post("/api/v1/kiosk/building-card", json={"number": "1"}, headers=kiosk[1]).status_code == 404


def test_unknown_badge(client, kiosk, monkeypatch):
    stub(monkeypatch, None)
    r = client.post("/api/v1/kiosk/building-card", json={"number": "11"}, headers=kiosk[1])
    assert r.status_code == 404 and r.json()["detail"] == "badge_not_found"


@pytest.mark.parametrize("number", ["VST-11", "", "12345", "1 1", "007a"])
def test_only_1_to_4_digits_are_accepted(client, kiosk, number):
    assert client.post("/api/v1/kiosk/building-card", json={"number": number}, headers=kiosk[1]).status_code == 422


def test_lookup_passes_the_4_digit_zero_padded_code(client, kiosk, monkeypatch):
    seen: list[str] = []

    def spy(number, today):
        seen.append(number)
        return visit_of()

    stub(monkeypatch, None)  # fetch_image stub; active_visit is replaced below
    monkeypatch.setattr(building, "active_visit", spy)
    r = client.post("/api/v1/kiosk/building-card", json={"number": "72"}, headers=kiosk[1])
    assert r.status_code == 200 and seen == ["0072"]


def test_kiosk_options_keep_the_display_prefix(client, kiosk, configured):
    options = client.get("/api/v1/kiosk/options", headers=kiosk[1]).json()
    assert options["building_badge_prefix"] == "VST-"


def _card_file() -> str:
    """A stored ID card with a file behind it (has_id_card checks the file, not only the row)."""
    from app.documents import storage

    key = f"visitors/test/id_card/{next(_card_seq)}.jpg"
    storage.write(key, b"\xff\xd8 jpeg")
    return key


_card_seq = iter(range(1, 10_000))


def test_a_card_row_without_its_file_is_not_a_card_on_file(client, db, kiosk):
    v = make_visitor(db, id_number=NIK)
    db.add(VisitorDocument(visitor_id=v.id, document_type="ID_CARD", source="LEGACY", storage_key="visitors/gone.jpg",
                           sha256="0" * 64, mime="image/jpeg"))  # fmt: skip
    db.flush()
    r = client.post("/api/v1/kiosk/returning", json={"id_type_id": type_id("KTP"), "id_number": NIK}, headers=kiosk[1])
    assert r.json()["has_id_card"] is False  # a legacy image lost in the backup: the card is photographed again


def test_returning_visitor_sees_their_stored_card(client, db, kiosk):
    v = make_visitor(db, id_number=NIK)
    db.add(VisitorDocument(visitor_id=v.id, document_type="ID_CARD", source="SCANNER", storage_key=_card_file(),
                           sha256="0" * 64, mime="image/jpeg"))  # fmt: skip
    db.flush()
    r = client.post("/api/v1/kiosk/returning", json={"id_type_id": type_id("KTP"), "id_number": NIK}, headers=kiosk[1])
    assert r.json()["has_id_card"] is True and r.json()["id_card_photo"] == "data:image/jpeg;base64,/9gganBlZw=="


def _refs(db):
    p, f = VisitPurpose(name="Monitoring"), Floor(name="Lantai 5")
    db.add_all([p, f])
    db.flush()
    return {"purpose_id": p.id, "floor_id": f.id}


def _register(client, kiosk, db, card: dict, **kw):
    body = {
        "id_type_id": card["id_type_id"],
        "id_number": card["id_number"],
        "name": card["name"],
        "phone": "081200000001",
        "email": "budi@contoh.co.id",
        "company": "PT Contoh",
        "start_date": str(TODAY),
        "end_date": str(TODAY),
        "details": "Maintenance",
        "entry_mode": "BUILDING",
        "document_token": card["document_token"],
        **_refs(db),
    }
    return client.post("/api/v1/kiosk/visits", json=body | kw, headers=kiosk[1])


def test_new_visitor_gets_their_data_and_images(client, db, kiosk, monkeypatch):
    stub(monkeypatch, visit_of(), _png())
    r = client.post("/api/v1/kiosk/building-card", json={"number": "1"}, headers=kiosk[1])
    card = r.json()
    assert r.status_code == 200 and card["returning"] is None
    assert card["name"] == "Budi Santoso" and card["id_type_id"] == type_id("KTP") and card["id_number"] == NIK
    assert card["document_token"] and card["face_photo"].startswith("data:image/jpeg;base64,")
    assert card["card_photo"].startswith("data:image/jpeg;base64,")  # shown with a retake on the photo step

    assert _register(client, kiosk, db, card).status_code == 201
    visit = db.query(VisitRequest).one()
    assert visit.entry_mode == "BUILDING"
    doc = db.query(VisitorDocument).filter_by(visitor_id=visit.visitor_id, document_type="ID_CARD").one()
    assert doc.source == "BUILDING"
    from tests.conftest import auth_header, make_user

    assert client.get(f"/api/v1/visits/{visit.id}", headers=auth_header(make_user(db))).json()["card_captured"] is True


@pytest.mark.parametrize(
    ("number", "code"),
    [("C1234567", "PASPOR"), ("199001012020011001", "NIP"), ("12345678901234", "SIM"), ("12345678", "LAINNYA"),
     ("AB-12", "LAINNYA")],
)  # fmt: skip
def test_non_nik_numbers_get_a_type_by_their_shape(client, kiosk, monkeypatch, number, code):
    stub(monkeypatch, visit_of(number), None)
    card = client.post("/api/v1/kiosk/building-card", json={"number": "7"}, headers=kiosk[1]).json()
    assert card["id_type_id"] == type_id(code) and card["document_token"] is None  # no image: photograph it


def test_a_visitor_we_hold_keeps_their_type_no_duplicate(client, db, kiosk, monkeypatch):
    v = make_visitor(db, id_number="AB-1234", id_type="PASPOR")  # stored under another rule than its shape
    stub(monkeypatch, visit_of("AB-1234"), None)
    card = client.post("/api/v1/kiosk/building-card", json={"number": "7"}, headers=kiosk[1]).json()
    assert card["id_type_id"] == type_id("PASPOR") and card["returning"]["name"] == v.name


def test_misses_are_logged_and_the_lobby_name_is_what_is_confirmed(client, db, kiosk, monkeypatch):
    from app.audit.models import AuditEvent

    stub(monkeypatch, None)
    client.post("/api/v1/kiosk/building-card", json={"number": "99"}, headers=kiosk[1])
    miss = db.query(AuditEvent).filter_by(action="KIOSK_BUILDING_LOOKUP").one()
    assert miss.detail == {"code": "0099", "found": False}  # zero-padded to the 4-digit visitor_code
    make_visitor(db, id_number=NIK, name="NAMA KAMI")
    stub(monkeypatch, visit_of(), _png())
    card = client.post("/api/v1/kiosk/building-card", json={"number": "1"}, headers=kiosk[1]).json()
    assert card["lobby_name"] == "Budi Santoso" and card["name"] == "NAMA KAMI"  # confirm theirs, fill in ours


def test_building_db_down_and_rate_limit(client, kiosk, monkeypatch):
    from sqlalchemy.exc import OperationalError as DbDown

    def down(number, today):
        raise DbDown("x", {}, Exception("unreachable"))

    monkeypatch.setattr(building, "active_visit", down)
    r = client.post("/api/v1/kiosk/building-card", json={"number": "1"}, headers=kiosk[1])
    assert r.status_code == 503 and r.json()["detail"] == "building_unavailable"
    stub(monkeypatch, None)
    codes = [client.post("/api/v1/kiosk/building-card", json={"number": "2"}, headers=kiosk[1]).status_code
             for _ in range(31)]  # fmt: skip
    assert codes[-1] == 429


def test_odd_image_paths_from_their_database_never_crash(monkeypatch):
    monkeypatch.setattr(get_settings(), "building_media_url", "http://building.local")
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: pytest.fail("must not fetch"))
    for path in ("/media/ktp/foto_\u00e9.jpeg", "/media/ok.jpeg\n", "/media/a\x00.jpeg"):
        assert building.fetch_image(path) is None


def test_building_token_cannot_be_used_by_another_kiosk(client, db, kiosk, monkeypatch):
    stub(monkeypatch, visit_of(), _png())
    card = client.post("/api/v1/kiosk/building-card", json={"number": "1"}, headers=kiosk[1]).json()
    _, other_token = make_kiosk(db)
    r = _register(client, (None, {"X-Kiosk-Token": other_token}), db, card)
    assert r.status_code == 422 and r.json()["detail"] == "invalid_document"


def test_known_visitor_keeps_our_data_and_card(client, db, kiosk, monkeypatch):
    v = make_visitor(db, id_number=NIK, name="BUDI SANTOSO (KAMI)")
    db.add(
        VisitorDocument(
            visitor_id=v.id,
            document_type="ID_CARD",
            source="SCANNER",
            storage_key=_card_file(),
            sha256="0" * 64,
            mime="image/jpeg",
        )
    )
    db.flush()
    stub(monkeypatch, visit_of(), _png())
    card = client.post("/api/v1/kiosk/building-card", json={"number": "1"}, headers=kiosk[1]).json()
    assert card["name"] == "BUDI SANTOSO (KAMI)" and card["returning"]["has_id_card"] is True
    assert card["document_token"] is None  # ours is on file: theirs is not fetched

    assert _register(client, kiosk, db, card, name="Budi Santoso").status_code == 201


def test_no_token_needs_a_card_on_file(client, db, kiosk):
    card = {
        "id_type_id": type_id("KTP"),
        "id_number": "3171010202910002",
        "name": "Siti Aminah",
        "document_token": None,
    }
    r = _register(client, kiosk, db, card, entry_mode="MANUAL")
    assert r.status_code == 422 and r.json()["detail"] == "invalid_document"


def test_manual_known_visitor_skips_the_card_photo(client, db, kiosk):
    v = make_visitor(db, id_number=NIK)
    db.add(
        VisitorDocument(
            visitor_id=v.id,
            document_type="ID_CARD",
            source="SCANNER",
            storage_key=_card_file(),
            sha256="0" * 64,
            mime="image/jpeg",
        )
    )
    db.flush()
    r = client.post("/api/v1/kiosk/returning", json={"id_type_id": type_id("KTP"), "id_number": NIK}, headers=kiosk[1])
    assert r.json()["has_id_card"] is True
    card = {"id_type_id": type_id("KTP"), "id_number": NIK, "name": v.name, "document_token": None}
    assert _register(client, kiosk, db, card, entry_mode="MANUAL").status_code == 201
    assert db.query(VisitorDocument).filter_by(visitor_id=v.id, document_type="ID_CARD").count() == 1  # no new image
    from tests.conftest import auth_header, make_user

    visit = db.query(VisitRequest).filter_by(visitor_id=v.id).one()
    detail = client.get(f"/api/v1/visits/{visit.id}", headers=auth_header(make_user(db))).json()
    assert detail["card_captured"] is False  # the admin says the card on file was reused


def test_check_building_without_url(monkeypatch):
    monkeypatch.setattr(get_settings(), "building_db_url", None)
    assert building.diagnose(TODAY) == [(False, "VMS_BUILDING_DB_URL", "not set: Kartu Visitor is off")]


@mock_db
def test_check_building_reports_values_and_rights(configured, monkeypatch):
    steps = {what: (passed, detail) for passed, what, detail in building.diagnose(clock.today())}
    assert steps["Login"][0] and steps["Account rights"] == (True, "SELECT only")
    assert "area A-0003 / instansi 1" in steps["Visits today"][1] and "0001" in steps["Visitor codes today"][1]
    assert "Budi" not in str(steps)  # codes and counts only, never a visitor's name
    monkeypatch.setattr(configured, "building_db_url", MOCK.format(user="root:root"))
    building._engine_for.cache_clear()
    rights = {what: (passed, detail) for passed, what, detail in building.diagnose(clock.today())}["Account rights"]
    assert rights[0] is False and "ALL PRIVILEGES" in rights[1]


@mock_db
def test_table_layout_lists_columns_without_rows(configured):
    layout = building.table_layout()
    cols = {(t, c) for t, c, *_ in layout}
    assert ("sets_transvisitor", "visitor_code") in cols and ("sets_transvisitor", "visitor_imgreal") in cols
    assert "Budi" not in str(layout)  # names of tables and columns only, never a row
