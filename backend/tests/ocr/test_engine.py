from app.ocr.engine import read_lines
from tests.ocr.conftest import render


def test_engine_reads_synthetic_text():
    lines = read_lines(render(["PROVINSI DKI JAKARTA", "NIK : 3174012345670001", "Nama : BUDI CONTOH"]))
    text = " ".join(line.text for line in lines)
    assert "3174012345670001" in text.replace(" ", "")
    assert all(0 <= line.conf <= 1 for line in lines)


def test_engine_blank_image_returns_nothing():
    assert read_lines(render([])) == []


def test_engine_keeps_spaces_between_words():
    # The Chinese recognition model glues Latin words together ("BUDICONTOH"); the line image still shows the gap.
    lines = read_lines(render(["Nama : BUDI CONTOH SANTOSO"]))
    assert "BUDI CONTOH SANTOSO" in " ".join(line.text for line in lines)


def test_engine_reads_a_specimen_passport_end_to_end():
    from app.ocr.parse import parse, pick_data_side
    from tests.ocr.conftest import render_passport

    faces = [read_lines(render_passport())]
    assert pick_data_side(faces, "PASPOR") == 0
    p = parse("PASPOR", faces[0])
    assert p.warnings == []
    assert p.fields == {
        "id_number": "X1234567",
        "name": "BUDI SANTOSO",
        "birth_date": "1987-02-11",
        "sex": "M",
        "nationality": "IDN",
    }
