import pytest

from app.core.normalize import normalize_company


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("PT.PNI", "PNI"),
        ("PT PNI", "PNI"),
        ("PNI", "PNI"),
        ("pt. pni ", "PNI"),
        ("PT. PNI", "PNI"),
        ("PT. KOSTARINDO KARYA MANDIRI", "KOSTARINDO KARYA MANDIRI"),
        ("CV Mitra Data", "MITRA DATA"),
        ("DIT TIK", "DIT TIK"),
        ("PTPN", "PTPN"),
    ],
)
def test_normalize_company(raw, expected):
    assert normalize_company(raw) == expected


from app.core.normalize import mask_id, normalize_id_number, normalize_phone  # noqa: E402


@pytest.mark.parametrize(
    ("id_type", "raw", "expected"),
    [
        ("KTP", "3174 0123.4567-0001", "3174012345670001"),
        ("NIP", "19840420 200312 1 002", "198404202003121002"),
        ("PASPOR", "x 1234567", "X1234567"),
        ("LAINNYA", " ab-12 ", "AB-12"),
    ],
)
def test_normalize_id_number(id_type, raw, expected):
    assert normalize_id_number(id_type, raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"), [("0812-3456-7890", "081234567890"), ("+62 812 3456 7890", "081234567890")]
)
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("3174012345670001", "3174 •••• 0001"),
        ("X1234567", "X1 •••• 67"),
        ("ABC", "••••"),
        ("ABCD", "••••"),
        (None, "–"),
    ],
)
def test_mask_id(raw, expected):
    assert mask_id(raw) == expected
