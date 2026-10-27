"""'Formulir Membawa Barang' (equipment declaration), generated on demand so it always matches the data."""

from zoneinfo import ZoneInfo

from fpdf import FPDF

from app.core.config import get_settings


def _t(s: object) -> str:
    return str(s or "-").encode("latin-1", "replace").decode("latin-1")  # core PDF fonts are Latin-1


def render(
    *,
    ticket: str,
    visitor: str,
    company: str | None,
    dates: str,
    purpose: str | None,
    details: str,
    devices: list[tuple[str, str, str]],
    escort: str | None,
    seksi: str | None,
    status: str,
    decided_by: str | None,
    decided_at,
) -> bytes:
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 10, "FORMULIR MEMBAWA BARANG", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, _t(f"Direktorat Jenderal Pajak - Tiket {ticket}"), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    for label, value in (
        ("Nama", visitor),
        ("Instansi", company),
        ("Tanggal", dates),
        ("Keperluan", purpose),
        ("Detail", details),
        ("Pendamping", escort),
        ("Seksi PKL", seksi),
    ):
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(35, 7, label)
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(0, 7, _t(f": {value or '-'}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    with pdf.table(col_widths=(10, 50, 50, 80), text_align="LEFT") as table:
        table.row(["No", "Jenis", "Merek", "Keperluan"])
        for i, (kind, brand, use) in enumerate(devices, 1):
            table.row([str(i), _t(kind), _t(brand), _t(use)])
    pdf.ln(10)
    approved = status == "APPROVED"
    when = decided_at.astimezone(ZoneInfo(get_settings().timezone)).strftime("%d-%m-%Y %H:%M") if decided_at else ""
    boxes = (
        ("Pemohon", visitor, ""),
        ("Pendamping", escort, ""),
        ("Seksi PKL", seksi, f"DISETUJUI\n{decided_by or ''}\n{when}" if approved else ""),
    )
    x0, w = pdf.get_x(), 60
    y0 = pdf.get_y()
    for i, (role, person, stamp) in enumerate(boxes):
        pdf.set_xy(x0 + i * (w + 3), y0)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(w, 7, role, border=1, align="C")
        pdf.set_xy(x0 + i * (w + 3), y0 + 7)
        pdf.set_font("Helvetica", "B" if stamp else "", 9)
        pdf.multi_cell(w, 6, _t(stamp) or "\n\n", border="LR", align="C")
        pdf.set_xy(x0 + i * (w + 3), y0 + 27)
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(w, 7, _t(person), border=1, align="C")
    return bytes(pdf.output())
