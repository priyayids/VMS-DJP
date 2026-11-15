"""'Form Membawa Barang Masuk Data Center', in the legacy layout (djp-vms-main helpers/api/device-form-pdf.js):
DJP letterhead, statement, a table of at least 5 rows, and Pendamping / Pemohon / Seksi PERKASA signature blocks that
carry a DISETUJUI or DITOLAK stamp once the visit is decided. Generated on demand, so it always matches the data."""

from datetime import date
from pathlib import Path
from typing import Literal

from fpdf import FPDF

LOGO = Path(__file__).with_name("djp-logo.png")
MONTHS = ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober",
          "November", "Desember")  # fmt: skip
LETTERHEAD = (
    "JALAN GATOT SUBROTO NOMOR 40-42, JAKARTA 12190",
    "TELEPON (021) 5250208; FAKSIMILE (021) 5736911; LAMAN www.pajak.go.id",
    "LAYANAN INFORMASI DAN PENGADUAN KRING PAJAK (021) 1500200",
    "SUREL pengaduan@pajak.go.id; informasi@pajak.go.id",
)
STATEMENT = (
    ". Saya menyatakan bahwa saya akan menjaga kerahasiaan apa pun yang terkait dengan data dan tidak akan membawa "
    "informasi apa pun tanpa persetujuan dari pihak Direktorat Jenderal Pajak."
)
# status -> (pendamping, pemohon, Seksi PERKASA) stamp; legacy stamps on approve and reject only
STAMPS = {"APPROVED": ("DISETUJUI", "TERTANDA", "DISETUJUI"), "REJECTED": ("DITOLAK", "TERTANDA", "DITOLAK")}
STAMP_COLOURS = {"DISETUJUI": (21, 128, 61), "DITOLAK": (185, 28, 28)}


def _t(s: object) -> str:
    return str(s or "").encode("latin-1", "replace").decode("latin-1")  # core PDF fonts are Latin-1


def _text(
    pdf: FPDF, x: float, y: float, s: str, w: float, align: str = "L", size: float = 10, style: Literal["", "B"] = ""
) -> None:
    pdf.set_font("Helvetica", style)
    pdf.set_font_size(size)
    pdf.set_xy(x, y)
    pdf.multi_cell(w, size * 1.2, _t(s), align=align, new_x="LMARGIN", new_y="NEXT")


LINE = 12.0  # line height of 10 pt text


def _wrap(pdf: FPDF, s: str, w: float) -> list[str]:
    """The lines a 10 pt text takes in width w, so whatever follows can start below it (never on top of it)."""
    pdf.set_font("Helvetica", "", 10)
    lines = pdf.multi_cell(w, LINE, _t(s), dry_run=True, output="LINES")
    return lines if isinstance(lines, list) and lines else [""]


def _stamp(pdf: FPDF, text: str, x: float, y: float, w: float) -> None:
    pdf.set_font("Helvetica", "B", 14)
    pdf.set_text_color(*STAMP_COLOURS.get(text, (0, 0, 0)))
    with pdf.rotation(15, x + w / 2, y + 7):  # rising to the right, as in the legacy form
        pdf.set_xy(x, y)
        pdf.cell(w, 14, text, align="C")
    pdf.set_text_color(0, 0, 0)


def render(
    *,
    name: str,
    id_number: str,
    company: str | None,
    day: date,
    devices: list[tuple[str, str, str]],
    escort: str | None,
    seksi: str | None,
    status: str,
) -> bytes:
    pdf = FPDF(unit="pt", format="A4")
    pdf.set_margins(40, 40, 40)
    pdf.set_auto_page_break(False)
    pdf.add_page()
    m, cw = 40.0, pdf.w - 80

    # letterhead
    pdf.image(str(LOGO), m, 25, w=40)
    hx, hw = m + 70, cw - 70
    _text(pdf, hx, 28, "KEMENTERIAN KEUANGAN REPUBLIK INDONESIA", hw, "C", 12, "B")
    _text(pdf, hx, pdf.get_y() + 2, "DIREKTORAT JENDERAL PAJAK", hw, "C", 11, "B")
    for line in LETTERHEAD:
        _text(pdf, hx, pdf.get_y() + 1, line, hw, "C", 7.8)
    pdf.set_line_width(1)
    pdf.line(m, 105, m + cw, 105)

    _text(pdf, m, 135, "FORM MEMBAWA BARANG MASUK DATA CENTER", cw, "C", 12, "B")
    _text(pdf, m, 170, "Saya yang bertanda tangan di bawah ini:", cw)
    y = 194.0
    for label, value in (
        ("Nama", name),
        ("NIP/NIK", id_number),
        ("Unit Kerja/Perusahaan", company or "-"),
        ("Hari/Tanggal", day.strftime("%d/%m/%Y")),
    ):
        # a long name or company wraps; the next field starts below it, the label stays on the first line
        lines = _wrap(pdf, value or "-", cw - 174)
        _text(pdf, m, y, label, 160)
        _text(pdf, m + 160, y, ":", 14)
        _text(pdf, m + 174, y, value or "-", cw - 174)
        y += len(lines) * LINE + 2
    _text(pdf, m, y + 8, "Dengan ini menyatakan bahwa saya perlu untuk membawa perangkat:", cw)

    # device table: 5 rows like the paper template, more when the visitor brings more. A long value wraps inside
    # its cell and the row grows (never shrunk text, never past the border); a row that does not fit goes to a new
    # page under a repeated heading.
    head_h, min_row = 26.0, 24.0
    widths = (44.0, 163.0, 153.0, cw - 360)
    xs = [m, m + widths[0], m + widths[0] + widths[1], m + widths[0] + widths[1] + widths[2]]
    pdf.set_line_width(1)

    def row_box(top: float, h: float) -> None:
        pdf.rect(m, top, cw, h)
        for x in xs[1:]:
            pdf.line(x, top, x, top + h)

    def heading(top: float) -> float:
        row_box(top, head_h)
        for x, w, title in zip(xs, widths, ("No.", "Jenis Barang", "Merk Tipe", "Keperluan"), strict=True):
            _text(pdf, x + 10, top + 7, title, w - 12, style="B")
        return top + head_h

    y = heading(y + 38)
    for i in range(max(5, len(devices))):
        cells = devices[i] if i < len(devices) else ("", "", "")
        wrapped = [_wrap(pdf, value, w - 20) for value, w in zip(cells, widths[1:], strict=True)]
        h = max(min_row, max(len(lines) for lines in wrapped) * LINE + 12)
        if y + h > pdf.h - m:
            pdf.add_page()
            y = heading(m)
        row_box(y, h)
        pdf.set_font("Helvetica", "", 10)
        pdf.set_xy(xs[0], y + 7)
        pdf.cell(widths[0], 10, f"{i + 1}.", align="C")  # one line, so "10." to "99." never break
        for x, w, lines in zip(xs[1:], widths[1:], wrapped, strict=True):
            for k, line in enumerate(lines):
                pdf.set_xy(x + 10, y + 6 + k * LINE)
                pdf.cell(w - 20, LINE, line)
        y += h

    # statement, with "Data Center" in italics; a long table pushes it and the signatures to a second page
    pdf.set_xy(m, y + 16)
    if pdf.get_y() + 60 > pdf.h - m:
        pdf.add_page()
        pdf.set_xy(m, m)
    pdf.set_font("Helvetica", "", 10)
    pdf.write(12, "Ke dalam ruangan ")
    pdf.set_font("Helvetica", "I", 10)
    pdf.write(12, "Data Center")
    pdf.set_font("Helvetica", "", 10)
    pdf.write(12, STATEMENT)

    # signatures: Pendamping left, the visitor right, Seksi PERKASA centred below
    sign_top = pdf.get_y() + 34
    if sign_top + 300 > pdf.h - m:
        pdf.add_page()
        sign_top = m
    bw = 220.0
    left, right, centre = m, m + cw - bw, m + cw / 2 - bw / 2
    stamps = STAMPS.get(status)
    _text(pdf, left, sign_top, "Menyetujui,\nPendamping", bw, "C")
    _text(
        pdf, right, sign_top, f"Jakarta, {day.day} {MONTHS[day.month - 1]} {day.year}\nYang membuat pernyataan", bw, "C"
    )
    if stamps:
        _stamp(pdf, stamps[0], left, sign_top + 48, bw)
        _stamp(pdf, stamps[1], right, sign_top + 48, bw)
    name_y = sign_top + 85
    _text(pdf, left, name_y, (escort or "-").upper(), bw, "C")
    _text(pdf, right, name_y, (name or "-").upper(), bw, "C")
    centre_top = name_y + 55
    _text(pdf, centre, centre_top, "Mengetahui,\nSeksi PERKASA", bw, "C")
    if stamps:
        _stamp(pdf, stamps[2], centre, centre_top + 48, bw)
    _text(pdf, centre, centre_top + 85, (seksi or "-").upper(), bw, "C")
    return bytes(pdf.output())
