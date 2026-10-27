import pytest

from app.core.normalize import normalize_company


@pytest.mark.parametrize(("raw", "expected"), [
    ("PT.PNI", "PNI"), ("PT PNI", "PNI"), ("PNI", "PNI"), ("pt. pni ", "PNI"), ("PT. PNI", "PNI"),
    ("PT. KOSTARINDO KARYA MANDIRI", "KOSTARINDO KARYA MANDIRI"), ("CV Mitra Data", "MITRA DATA"),
    ("DIT TIK", "DIT TIK"), ("PTPN", "PTPN"),
])
def test_normalize_company(raw, expected):
    assert normalize_company(raw) == expected
