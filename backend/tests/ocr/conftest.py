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
