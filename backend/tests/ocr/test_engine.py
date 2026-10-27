from app.ocr.engine import read_lines
from tests.ocr.conftest import render


def test_engine_reads_synthetic_text():
    lines = read_lines(render(["PROVINSI DKI JAKARTA", "NIK : 3174012345670001", "Nama : BUDI CONTOH"]))
    text = " ".join(line.text for line in lines)
    assert "3174012345670001" in text.replace(" ", "")
    assert all(0 <= line.conf <= 1 for line in lines)


def test_engine_blank_image_returns_nothing():
    assert read_lines(render([])) == []
