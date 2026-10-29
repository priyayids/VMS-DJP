"""Turn OCR lines from an ID card into form fields. Pure functions: no I/O, tested on synthetic text.

One template per public card format; which field each template reads, from where, and how it is checked is listed
in docs/ocr-card-templates.md. Every result is a suggestion: the visitor confirms each field on the kiosk, and low
confidence highlights it.
"""

import re
from dataclasses import dataclass, field
from datetime import date

from app.ocr.engine import Line

_DIGIT_LOOKALIKES = str.maketrans("OoDQIl|BSZ", "0000111852")
_LETTER_LOOKALIKES = str.maketrans("01258", "OIZSB")
_DATE = re.compile(r"(\d{2})\s*[-/.]\s*(\d{2})\s*[-/.]\s*(\d{4})")


@dataclass
class Parsed:
    fields: dict[str, str] = field(default_factory=dict)
    confidence: dict[str, float] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    template: str = ""  # the card format that was read, kept with the OCR result (docs/ocr-card-templates.md)

    def set(self, name: str, value: str, conf: float) -> None:
        self.fields[name], self.confidence[name] = value, round(min(max(conf, 0.0), 1.0), 3)


def fix_digits(s: str) -> str:
    """OCR misreads in a field that must be numeric: O→0, I/l→1, B→8, S→5, Z→2."""
    return s.translate(_DIGIT_LOOKALIKES)


def _digit_run(text: str, lengths: range) -> str | None:
    """A run of the given length in a numeric-looking text (spaces inside the number are allowed)."""
    candidate = re.sub(r"[\s.:-]", "", fix_digits(text))
    for m in re.finditer(r"\d+", candidate):
        if len(m.group()) in lengths:
            return m.group()
    return None


def merge_rows(lines: list[Line], tolerance: float = 12) -> list[Line]:
    """Join boxes on the same printed row: OCR returns 'Tempat/Tgl Lahir' and its ': value' as separate boxes."""
    rows: list[list[Line]] = []
    for ln in sorted(lines, key=lambda x: x.y):
        if rows and abs(ln.y - rows[-1][0].y) <= tolerance:
            rows[-1].append(ln)
        else:
            rows.append([ln])
    merged = []
    for row in rows:
        row.sort(key=lambda x: x.box[0])
        boxes = [x.box for x in row]
        merged.append(
            Line(
                " ".join(x.text for x in row),
                min(x.conf for x in row),
                (
                    min(b[0] for b in boxes),
                    min(b[1] for b in boxes),
                    max(b[2] for b in boxes),
                    max(b[3] for b in boxes),
                ),
            )
        )
    return merged


def _date(dd: str, mm: str, yyyy: str) -> date | None:
    try:
        return date(int(yyyy), int(mm), int(dd))
    except ValueError:
        return None


def nik_info(nik: str) -> tuple[date, str] | None:
    """Birth date and sex encoded in a NIK (digits 7-12 = DDMMYY, women have day + 40)."""
    if not re.fullmatch(r"\d{16}", nik):
        return None
    day, month, yy = int(nik[6:8]), int(nik[8:10]), int(nik[10:12])
    sex = "F" if day > 40 else "M"
    day -= 40 if day > 40 else 0
    year = 2000 + yy if 2000 + yy <= date.today().year else 1900 + yy
    try:
        return date(year, month, day), sex
    except ValueError:
        return None


def _value_after(lines: list[Line], labels: tuple[str, ...]) -> tuple[str, float] | None:
    """The value of a 'Label : value' pair; the value may sit on the next line when OCR split them."""
    for i, ln in enumerate(lines):
        low = ln.text.lower()
        for label in labels:
            pos = low.replace(" ", "").find(label.replace(" ", ""))
            if pos < 0:
                continue
            rest = ln.text.split(":", 1)[1] if ":" in ln.text else re.sub(re.escape(label), "", ln.text, flags=re.I)
            rest = rest.strip(" :")
            if rest:
                return rest, ln.conf
            if i + 1 < len(lines):
                return lines[i + 1].text.strip(" :"), lines[i + 1].conf
    return None


def _name(value: str) -> str:
    return " ".join(re.sub(r"[^A-Za-z.,' -]", " ", value).upper().split())


def _ktp_like(p: Parsed, lines: list[Line], name_labels: tuple[str, ...]) -> None:
    if (name := _value_after(lines, name_labels)) and len(_name(name[0])) >= 3:
        p.set("name", _name(name[0]), name[1])
    if (
        (born := _value_after(lines, ("tgl lahir", "tanggal lahir", "date of birth", "lahir")))
        and (m := _DATE.search(fix_digits(born[0])))
        and (d := _date(*m.groups()))
    ):
        p.set("birth_date", d.isoformat(), born[1])
    if sex := _value_after(lines, ("jenis kelamin", "kelamin", "sex")):
        value = sex[0].upper()
        if "PEREMPUAN" in value or "WANITA" in value:
            p.set("sex", "F", sex[1])
        elif "LAKI" in value or "PRIA" in value:
            p.set("sex", "M", sex[1])


def _check_nik(p: Parsed) -> None:
    nik = p.fields.get("id_number")
    info = nik_info(nik) if nik else None
    if nik is None:
        p.warnings.append("id_number_not_found")
        return
    if info is None:
        p.confidence["id_number"] = min(p.confidence["id_number"], 0.5)
        p.warnings.append("nik_invalid")
        return
    if not _agrees(info, p):
        p.confidence["id_number"] = min(p.confidence["id_number"], 0.5)
        p.warnings.append("nik_dob_mismatch")
    elif "birth_date" in p.fields and "nik_uncertain" not in p.warnings:
        # Two independent readings agree: the NIK is very likely right.
        p.confidence["id_number"] = max(p.confidence["id_number"], 0.99)


def _agrees(info: tuple[date, str], p: Parsed) -> bool:
    dob, sex = info
    return p.fields.get("birth_date", dob.isoformat()) == dob.isoformat() and p.fields.get("sex", sex) == sex


def parse_ktp(lines: list[Line]) -> Parsed:
    p = Parsed(template="KTP-el")
    _ktp_like(p, lines, ("nama",))
    labelled = _value_after(lines, ("nik",))
    nik = _digit_run(labelled[0], range(16, 17)) if labelled else None
    if nik and labelled:
        p.set("id_number", nik, labelled[1])
    elif labelled and (extra := _digit_run(labelled[0], range(17, 18))):
        # Background pattern read as one extra digit. A window whose encoded birth date matches the printed one is
        # trustworthy; otherwise keep one that decodes and make the visitor check it.
        windows = (extra[:16], extra[1:])
        agreed = [w for w in windows if (i := nik_info(w)) and _agrees(i, p)]
        if agreed and "birth_date" in p.fields:
            p.set("id_number", agreed[0], min(labelled[1], 0.9))
        else:
            p.set("id_number", next((w for w in windows if nik_info(w)), windows[0]), min(labelled[1], 0.4))
            p.warnings.append("nik_uncertain")
    else:
        for ln in lines:
            if run := _digit_run(ln.text, range(16, 17)):
                p.set("id_number", run, ln.conf * 0.9)
                break
    _check_nik(p)
    return p


_SEX = re.compile(r"\b(PRIA|LAKI-LAKI|LAKI|WANITA|PEREMPUAN)\b")


def _below(raw: list[Line], keys: tuple[str, ...]) -> tuple[str, float] | None:
    """Value of a bilingual label ("Nama/Name") printed on the line under it. Only boxes that overlap the label
    horizontally count, so a right-hand column on the same row (SIM C: "Sepeda Motor <= 250 cc") is never taken."""
    label = next((b for b in raw if any(k in b.text.lower().replace(" ", "") for k in keys)), None)
    if label is None:
        return None
    if ":" in label.text and (inline := label.text.split(":", 1)[1].strip()):
        return inline, label.conf
    h = label.box[3] - label.box[1]
    below = [b for b in raw if label.y < b.box[1] < label.box[3] + 1.5 * h]
    under = [b for b in below if b.box[0] < label.box[2] and b.box[2] > label.box[0]]
    if not under:
        return None
    top = min(b.box[1] for b in under)
    row = sorted((b for b in under if b.box[1] - top < h / 2), key=lambda b: b.box[0])
    return " ".join(b.text for b in row), min(b.conf for b in row)


def _sex(text: str) -> str | None:
    m = _SEX.search(text.upper())
    return ("F" if m.group(1) in ("WANITA", "PEREMPUAN") else "M") if m else None


def parse_sim(raw: list[Line]) -> Parsed:
    """SIM-2024: since July 2024 the SIM number is the holder's 16-digit NIK; bilingual labels with the value on the
    line below. SIM-legacy: a 4-4-6 SIM number and numbered fields (1. name, 2. place, date of birth,
    3. blood type - sex)."""
    lines = merge_rows(raw)
    nik = next(((run, ln) for ln in lines if (run := _digit_run(ln.text, range(16, 17)))), None)
    number = nik or next(((run, ln) for ln in lines if (run := _digit_run(ln.text, range(12, 15)))), None)
    p = Parsed(template="SIM-2024" if nik else "SIM-legacy")
    if number:
        p.set("id_number", number[0], number[1].conf)
    if nik:
        name, born, sex = _below(raw, ("nama/name", "nama")), _below(raw, ("lahir",)), _below(raw, ("kelamin", "/sex"))
    else:
        numbered = {
            m.group(1): (m.group(2), ln.conf) for ln in lines if (m := re.match(r"\s*([1-3])\s*[.,]?\s+(.*)", ln.text))
        }
        name, born, sex = numbered.get("1"), numbered.get("2"), numbered.get("3")
    if name and len(_name(name[0])) >= 3:
        p.set("name", _name(name[0]), name[1])
    # "PLACE, DD-MM-YYYY": the comma keeps the expiry date (printed alone) from being taken as the birth date
    if (
        born
        and "," in born[0]
        and (m := _DATE.search(fix_digits(born[0].split(",", 1)[1])))
        and (d := _date(*m.groups()))
    ):
        p.set("birth_date", d.isoformat(), born[1])
    if sex and (value := _sex(sex[0])):
        p.set("sex", value, sex[1])
    if nik:
        _check_nik(p)  # the NIK encodes birth date and sex: cross-check it like a KTP
    elif "id_number" not in p.fields:
        p.warnings.append("id_number_not_found")
    return p


def mrz_check(s: str) -> str:
    """ICAO 9303 check digit: weights 7-3-1, digits as value, A-Z = 10-35, '<' = 0."""

    def value(c: str) -> int:
        return int(c) if c.isdigit() else ord(c) - 55 if c.isalpha() else 0

    return str(sum(value(c) * w for c, w in zip(s, (7, 3, 1) * 15, strict=False)) % 10)


def _mrz_date(yymmdd: str, future: bool) -> date | None:
    if not yymmdd.isdigit():
        return None
    yy = int(yymmdd[:2])
    year = 2000 + yy if future or 2000 + yy <= date.today().year else 1900 + yy
    return _date(yymmdd[4:6], yymmdd[2:4], str(year))


def parse_passport(lines: list[Line]) -> Parsed:
    p = Parsed(template="PASPOR-TD3")
    mrz = [(re.sub(r"\s", "", ln.text).upper(), ln.conf) for ln in lines]
    # Line 2 is always full length; line 1 often loses its '<' padding to OCR, so it is found by its "P<" start.
    second = [i for i, (t, _) in enumerate(mrz) if len(t) >= 40 and t.count("<") >= 3]
    if not second or second[-1] == 0 or not re.match(r"P[A-Z<]", mrz[second[-1] - 1][0]):
        p.warnings.append("mrz_not_found")
        return p
    (l1, c1), (l2, c2) = mrz[second[-1] - 1], mrz[second[-1]]
    l1, l2 = l1.ljust(44, "<")[:44], l2.ljust(44, "<")[:44]
    # Nationality is letters, the dates are digits: undo OCR swaps there (no check digit covers nationality).
    l2 = (
        l2[:10]
        + l2[10:13].translate(_LETTER_LOOKALIKES)
        + fix_digits(l2[13:19])
        + l2[19:21]
        + fix_digits(l2[21:27])
        + l2[27:]
    )
    conf = min(c1, c2)
    number, dob, expiry = l2[0:9], l2[13:19], l2[21:27]
    checks = [(number, l2[9]), (dob, l2[19]), (expiry, l2[27]), (l2[0:10] + l2[13:20] + l2[21:43], l2[43])]
    if any(mrz_check(field_) != digit for field_, digit in checks):
        conf = min(conf, 0.5)
        p.warnings.append("mrz_check_failed")
    surname, _, given = l1[5:].partition("<<")
    p.set("id_number", number.replace("<", ""), conf)
    p.set("name", " ".join(f"{given} {surname}".replace("<", " ").split()), conf)
    if d := _mrz_date(dob, future=False):
        p.set("birth_date", d.isoformat(), conf)
    if l2[20] in "MF":
        p.set("sex", l2[20], conf)
    p.set("nationality", l2[10:13].replace("<", ""), conf)
    return p


def nip_info(nip: str) -> tuple[date, str] | None:
    """Birth date and sex encoded in an 18-digit NIP (Perka BKN 22/2007): YYYYMMDD birth, YYYYMM CPNS start,
    1 male / 2 female, 3-digit serial. None when the structure is impossible."""
    if not re.fullmatch(r"\d{18}", nip):
        return None
    born = _date(nip[6:8], nip[4:6], nip[0:4])
    start_year, start_month, sex = int(nip[8:12]), int(nip[12:14]), nip[14]
    if (
        not born
        or sex not in "12"
        or not 1 <= start_month <= 12
        or not born.year + 17 <= start_year <= date.today().year
    ):
        return None
    return born, "M" if sex == "1" else "F"


def parse_nip(lines: list[Line]) -> Parsed:
    """Staff cards differ per agency (no public layout, no sample yet): the 18-digit NIP is checked against its own
    structure; the name is the text line above it, kept at low confidence."""
    p = Parsed(template="NIP")
    for i, ln in enumerate(lines):
        if run := _digit_run(ln.text, range(18, 19)):
            info = nip_info(run)
            p.set("id_number", run, min(ln.conf, 0.9 if info else 0.4))
            if info:
                p.set("birth_date", info[0].isoformat(), ln.conf)
                p.set("sex", info[1], ln.conf)
            else:
                p.warnings.append("nip_invalid")
            above = [x for x in lines[:i] if len(_name(x.text)) >= 3 and not re.search(r"\d", x.text)]
            if above:
                p.set("name", _name(above[-1].text), min(above[-1].conf, 0.5))
            break
    if "id_number" not in p.fields:
        p.warnings.append("id_number_not_found")
    return p


PARSERS = {"KTP": parse_ktp, "SIM": parse_sim, "PASPOR": parse_passport, "NIP": parse_nip}
_KEYWORDS = {
    "KTP": ("nik", "provinsi", "nama", "lahir", "kelamin", "agama", "alamat"),
    "SIM": ("surat izin", "mengemudi", "nama", "lahir", "alamat", "driving"),
    "PASPOR": ("paspor", "passport", "<<"),
    "NIP": ("nip", "nama", "kementerian", "pegawai"),
}


def parse(id_type: str, lines: list[Line]) -> Parsed:
    if id_type == "SIM":
        return parse_sim(lines)  # reads label positions, so it gets the boxes before rows are merged
    parser = PARSERS.get(id_type)
    return parser(merge_rows(lines)) if parser else Parsed()


def pick_data_side(faces: list[list[Line]], id_type: str) -> int | None:
    """Index of the face carrying the data (the card may be fed either side up); None if neither has any."""
    keywords = _KEYWORDS.get(id_type, ())

    def score(lines: list[Line]) -> int:
        text = " ".join(ln.text.lower() for ln in lines)
        digits = sum(1 for ln in lines if _digit_run(ln.text, range(12, 19)))
        return 2 * sum(k in text for k in keywords) + digits

    scores = [score(f) for f in faces]
    best = max(range(len(faces)), key=lambda i: scores[i], default=None)
    return best if best is not None and scores[best] >= 2 else None
