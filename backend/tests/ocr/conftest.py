import io

from PIL import Image, ImageDraw, ImageFont


def render(lines: list[str], size=(1000, 630)) -> bytes:
    """A synthetic 'card' as JPEG: black text on white. No real document involved."""
    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=34)
    for i, line in enumerate(lines):
        draw.text((40, 40 + i * 60), line, fill="black", font=font)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=92)
    return out.getvalue()


def render_passport(
    number="X1234567", surname="SANTOSO", given="BUDI", dob="870211", sex="M", expiry="320115"
) -> bytes:
    """A fake Indonesian passport data page (SPECIMEN, invented person) with a valid ICAO 9303 MRZ."""
    from app.ocr.parse import mrz_check

    l1 = f"P<IDN{surname}<<{given}".ljust(44, "<")
    no = number.ljust(9, "<")
    head = f"{no}{mrz_check(no)}IDN{dob}{mrz_check(dob)}{sex}{expiry}{mrz_check(expiry)}"
    l2 = head + "<" * 14 + mrz_check("<" * 14)
    l2 += mrz_check(l2[0:10] + l2[13:20] + l2[21:43])
    img = Image.new("RGB", (1250, 880), "#f4efe4")
    draw = ImageDraw.Draw(img)
    big, mid, small = (ImageFont.load_default(size=s) for s in (34, 28, 22))
    draw.text((40, 30), "REPUBLIK INDONESIA / REPUBLIC OF INDONESIA", fill="#1d2f5e", font=big)
    draw.text((40, 80), "PASPOR / PASSPORT", fill="#1d2f5e", font=mid)
    draw.rectangle((40, 140, 330, 520), outline="#888", width=3)
    draw.text((120, 320), "FOTO", fill="#888", font=mid)
    rows = [
        ("Jenis / Type", "P"),
        ("Kode Negara / Country Code", "IDN"),
        ("No. Paspor / Passport No.", number),
        ("Nama Lengkap / Full Name", f"{given} {surname}"),
        ("Kewarganegaraan / Nationality", "INDONESIA"),
        ("Tgl. Lahir / Date of Birth", f"{dob[4:6]}/{dob[2:4]}/19{dob[:2]}"),
        ("Jenis Kelamin / Sex", sex),
        ("Tgl. Habis Berlaku / Date of Expiry", f"{expiry[4:6]}/{expiry[2:4]}/20{expiry[:2]}"),
    ]
    for i, (label, value) in enumerate(rows):
        draw.text((370, 140 + i * 48), label, fill="#666", font=small)
        draw.text((820, 136 + i * 48), value, fill="black", font=mid)
    draw.text((420, 560), "SPECIMEN", fill="#e3c9c9", font=ImageFont.load_default(size=90))
    mono = ImageFont.truetype("DejaVuSansMono.ttf", 36) if _has_font("DejaVuSansMono.ttf") else big
    draw.text((40, 720), l1, fill="black", font=mono)
    draw.text((40, 790), l2, fill="black", font=mono)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=92)
    return out.getvalue()


def _has_font(name: str) -> bool:
    try:
        ImageFont.truetype(name, 10)
        return True
    except OSError:
        return False
