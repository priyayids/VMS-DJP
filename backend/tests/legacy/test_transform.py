from datetime import UTC, date, datetime

import pytest
from sqlalchemy import text

from app.legacy import transform as t


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("KTP", "KTP"),
        ("SIM", "SIM"),
        ("NIP", "NIP"),
        ("PASSPORT", "PASPOR"),
        ("Lainnya", "LAINNYA"),
        ("Others", "LAINNYA"),
        (None, "LAINNYA"),
        ("weird", "LAINNYA"),
    ],
)
def test_id_type(raw, expected):
    assert t.id_type(raw) == expected


def test_wib_day_boundary():
    aware = t.wib(datetime(2026, 10, 21, 0, 30))
    assert aware.astimezone(UTC) == datetime(2026, 10, 20, 17, 30, tzinfo=UTC)
    assert t.wib_date(datetime(2026, 10, 21, 0, 30)) == date(2026, 10, 21)
    assert t.wib(None) is None and t.wib_date(None) is None


def test_person_key_normalizes_spacing_case_and_quotes():
    assert t.person_key("Muhammad  Naafi` Akbar") == t.person_key("muhammad naafi' akbar") == "muhammad naafi akbar"


def test_match_person_exact_then_initials():
    people = {t.person_key("Mohammad Yusuf Arief"): 2, t.person_key("Muhammad Naafi` Contoh"): 3}
    assert t.match_person("Muhammad Naafi' Contoh", people) == 3
    assert t.match_person("M Yusuf Arief", people) == 2
    assert t.match_person("Orang Tidak Dikenal", people) is None
    assert t.match_person(None, people) is None


def test_match_person_ambiguous_initials_is_none():
    people = {t.person_key("Mohammad Yusuf"): 1, t.person_key("Muhammad Yusuf"): 2}
    assert t.match_person("M Yusuf", people) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("/api/images/visitor/vu-1/picture/a.png", ("vu-1", "picture", "a.png")),
        ("/images/visitor/3174/ktp/b.png", ("3174", "ktp", "b.png")),
        ("public_files/abc.png", "unavailable_legacy_path"),
        ("public/doc/1-foto.png", "unavailable_legacy_path"),
        ("https://x.invalid/a.png", "unavailable_legacy_path"),
        ("/api/images/visitor/../../etc/passwd", "unavailable_legacy_path"),
        (None, None),
        ("", None),
    ],
)
def test_image_ref(raw, expected):
    assert t.image_ref(raw) == expected


@pytest.mark.parametrize(("raw", "expected"), [("Approved", "APPROVED"), ("Rejected", "REJECTED"), ("New", "PENDING")])
def test_status(raw, expected):
    assert t.status(raw) == expected


def test_devices_parses_json_and_drops_empty_rows():
    raw = (
        '[{"deviceType": " Laptop", "deviceBrand": "Dell", "devicePurpose": ""}, {"deviceType": "", "deviceBrand": ""}]'
    )
    assert t.devices(raw) == [{"type": "Laptop", "brand": "Dell", "purpose": "-"}]
    assert t.devices(None) == [] and t.devices([]) == []


def test_master_ref_uuid_then_numeric_id():
    assert t.master_ref("p-1", {"p-1": 10}, {22: 11}) == 10
    assert t.master_ref("22", {"p-1": 10}, {22: 11}) == 11
    assert t.master_ref("99", {"p-1": 10}, {22: 11}) is None
    assert t.master_ref(None, {}, {}) is None


def test_source_loads_fixture(legacy_engine):
    with legacy_engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM tbl_visitor_check")).scalar() == 10
