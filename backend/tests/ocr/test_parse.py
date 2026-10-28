"""Parsers on synthetic OCR output: every name and number here is invented."""

from datetime import date

from app.ocr.engine import Line
from app.ocr.parse import fix_digits, mrz_check, nik_info, parse, pick_data_side


def lines(*texts: str, conf: float = 0.95) -> list[Line]:
    return [Line(t, conf, (0, i * 40, 500, i * 40 + 30)) for i, t in enumerate(texts)]


KTP = lines(
    "PROVINSI DKI JAKARTA",
    "KOTA JAKARTA TIMUR",
    "NIK : 3175041102870002",
    "Nama : BUDI CONTOH",
    "Tempat/Tgl Lahir : JAKARTA, 11-02-1987",
    "Jenis kelamin : LAKI-LAKI Gol. Darah : O",
    "Alamat : JL. CONTOH NO. 1",
    "Agama : ISLAM",
)


def test_fix_digits():
    assert fix_digits("3I75O4II02B7OOO2") == "3175041102870002"


def test_nik_info_male_and_female():
    assert nik_info("3175041102870002") == (date(1987, 2, 11), "M")
    assert nik_info("3175045102870002") == (date(1987, 2, 11), "F")  # day + 40 for women
    assert nik_info("3175049902870002") is None


def test_ktp_happy_path():
    p = parse("KTP", KTP)
    assert p.fields == {"id_number": "3175041102870002", "name": "BUDI CONTOH", "birth_date": "1987-02-11", "sex": "M"}
    assert p.confidence["id_number"] >= 0.95 and p.warnings == []


def test_ktp_with_ocr_confusions_and_label_on_its_own_line():
    p = parse("KTP", lines("PROVINSI JAWA BARAT", "NIK", ": 3I75O4II02B7OOO2", "Nama", ": SITI CONTOH"))
    assert (p.fields["id_number"], p.fields["name"]) == ("3175041102870002", "SITI CONTOH")


def test_ktp_female():
    p = parse(
        "KTP",
        lines(
            "NIK : 3175045102870002",
            "Nama : SITI CONTOH",
            "Tempat/Tgl Lahir : BANDUNG, 11-02-1987",
            "Jenis Kelamin : PEREMPUAN",
        ),
    )
    assert p.fields["sex"] == "F" and p.warnings == []


def test_ktp_nik_dob_mismatch_lowers_confidence():
    p = parse("KTP", lines("NIK : 3175041102870002", "Nama : BUDI CONTOH", "Tempat/Tgl Lahir : JAKARTA, 12-03-1990"))
    assert p.fields["id_number"] == "3175041102870002"
    assert "nik_dob_mismatch" in p.warnings and p.confidence["id_number"] < 0.6


def test_ktp_without_nik_warns():
    p = parse("KTP", lines("Nama : BUDI CONTOH"))
    assert "id_number" not in p.fields and "id_number_not_found" in p.warnings


def test_sim():
    p = parse(
        "SIM",
        lines(
            "SURAT IZIN MENGEMUDI",
            "3175041102870002",
            "Nama/Name : AGUS CONTOH",
            "Tempat, Tgl Lahir/Place, Date of Birth : BOGOR, 11-02-1987",
        ),
    )
    assert (p.fields["id_number"], p.fields["name"]) == ("3175041102870002", "AGUS CONTOH")


MRZ1 = "P<IDNCONTOH<<JOHN<ADI<<<<<<<<<<<<<<<<<<<<<<<"
MRZ2 = "X1234567<7IDN8702115M3001019<<<<<<<<<<<<<<02"  # check digits per ICAO 9303 (7-3-1)


def test_mrz_check_digit():
    assert mrz_check("X1234567<") == "7" and mrz_check("870211") == "5"


def test_passport_mrz():
    p = parse("PASPOR", lines("REPUBLIK INDONESIA", "PASPOR", MRZ1, MRZ2))
    assert p.fields == {
        "id_number": "X1234567",
        "name": "JOHN ADI CONTOH",
        "birth_date": "1987-02-11",
        "sex": "M",
        "nationality": "IDN",
    }
    assert p.warnings == []


def test_passport_bad_check_digit():
    p = parse("PASPOR", lines(MRZ1, MRZ2.replace("<7IDN", "<9IDN")))
    assert "mrz_check_failed" in p.warnings and p.confidence["id_number"] <= 0.5


def test_nip_card():
    p = parse("NIP", lines("KEMENTERIAN KEUANGAN", "BUDI CONTOH", "NIP 19870211 201001 1 002"))
    assert p.fields == {"id_number": "198702112010011002", "name": "BUDI CONTOH"}
    assert max(p.confidence.values()) <= 0.5


def test_lainnya_parses_nothing():
    assert parse("LAINNYA", KTP).fields == {}


def test_pick_data_side_prefers_the_face_with_data():
    back = lines("REPUBLIK INDONESIA")
    assert pick_data_side([back, KTP], "KTP") == 1
    assert pick_data_side([KTP, back], "KTP") == 0
    assert pick_data_side([back, lines("")], "KTP") is None


def box(text: str, x: float, y: float, conf: float = 0.95) -> Line:
    return Line(text, conf, (x, y - 12, x + 10 * len(text), y + 12))


def test_label_and_value_boxes_on_one_row_are_joined():
    """Real scans: RapidOCR returns 'Tempat/Tgl Lahir' and ': KOTA, 11-02-1987' as separate boxes (y differs ~5 px)."""
    p = parse(
        "KTP",
        [
            box("NIK", 13, 107),
            box("3175041102870002", 217, 114),
            box("Nama", 13, 163),
            box("BUDI CONTOH", 240, 168),
            box("TempatTgl Lahir", 15, 194),
            box(": JAKARTA, 11-02-1987", 219, 196),
            box("Jeniskelamin", 14, 222),
            box(":LAKI-LAKI", 225, 224),
            box("Gol. Darah", 500, 228),
        ],
    )
    assert p.fields == {"id_number": "3175041102870002", "name": "BUDI CONTOH", "birth_date": "1987-02-11", "sex": "M"}
    assert p.confidence["id_number"] >= 0.99


def test_seventeen_digit_nik_keeps_the_window_that_decodes_with_low_confidence():
    p = parse(
        "KTP",
        [box("NIK", 13, 107), box("31750411028700029", 217, 114), box("Nama", 13, 163), box("BUDI CONTOH", 240, 168)],
    )
    assert p.fields["id_number"] == "3175041102870002"
    assert "nik_uncertain" in p.warnings and p.confidence["id_number"] <= 0.4


def test_seventeen_digit_nik_resolved_by_birth_date():
    p = parse(
        "KTP",
        [
            box("NIK", 13, 107),
            box("93175041102870002", 217, 114),  # extra digit in FRONT
            box("Nama", 13, 163),
            box("BUDI CONTOH", 240, 168),
            box("TempatTgl Lahir", 15, 194),
            box(": JAKARTA, 11-02-1987", 219, 196),
        ],
    )
    assert p.fields["id_number"] == "3175041102870002"
    assert "nik_uncertain" not in p.warnings and p.confidence["id_number"] >= 0.9


def test_passport_mrz_line_one_without_its_filler():
    # OCR drops the run of '<' that pads line 1 to 44 characters.
    p = parse("PASPOR", lines(MRZ1.rstrip("<"), MRZ2))
    assert p.fields["name"] == "JOHN ADI CONTOH" and p.warnings == []


def test_passport_nationality_misread_digit():
    p = parse("PASPOR", lines(MRZ1, MRZ2.replace("<7IDN", "<71DN")))
    assert p.fields["nationality"] == "IDN" and p.warnings == []
