"""Scanner agent with a fake driver for the e2e smoke test: 'scans' a synthetic KTP (invented data)."""

import io
import sys

import uvicorn
from PIL import Image, ImageDraw, ImageFont

from vms_agent.main import create_app

LINES = ["PROVINSI DKI JAKARTA", "NIK : 3175041102870002", "Nama : BUDI CONTOH",
         "Tempat/Tgl Lahir : JAKARTA, 11-02-1987", "Jenis Kelamin : LAKI-LAKI"]


def jpeg(lines: list[str]) -> bytes:
    img = Image.new("RGB", (1000, 630), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=34)
    for i, line in enumerate(lines):
        draw.text((40, 40 + i * 60), line, fill="black", font=font)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=92)
    return out.getvalue()


class FakeDriver:
    def status(self):
        return "connected"

    def scan(self, timeout: int) -> list[bytes]:
        return [jpeg([]), jpeg(LINES)]  # back face first: the server must pick the data side

    def cancel(self) -> None:
        pass


if __name__ == "__main__":
    origin = sys.argv[1]
    uvicorn.run(create_app(FakeDriver(), [origin]), host="127.0.0.1", port=8765, log_level="warning")
