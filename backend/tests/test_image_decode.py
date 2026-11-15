"""Uploaded images become clean JPEGs; transparency must not turn them into a black block."""

import base64
import io

from PIL import Image

from app.documents.storage import decode_jpeg


def b64(img: Image.Image, fmt: str = "PNG") -> str:
    out = io.BytesIO()
    img.save(out, fmt)
    return base64.b64encode(out.getvalue()).decode()


def decoded(b: str) -> Image.Image:
    jpeg, _, _ = decode_jpeg(b, 3 * 1024 * 1024)
    return Image.open(io.BytesIO(jpeg)).convert("RGB")


def test_transparent_png_lands_on_white_not_black():
    card = Image.new("RGBA", (100, 60), (0, 0, 0, 0))  # fully transparent, and black underneath (typical export)
    for x in range(30, 70):
        for y in range(20, 40):
            card.putpixel((x, y), (200, 30, 30, 255))  # an opaque red mark in the middle
    out = decoded(b64(card))
    assert out.getpixel((5, 5))[0] > 245 and min(out.getpixel((5, 5))) > 245  # background: white
    r, g, b = out.getpixel((50, 30))
    assert r > 180 and g < 70 and b < 70  # the content is kept


def test_palette_png_with_transparency_and_plain_jpeg():
    pal = Image.new("P", (40, 40), 0)
    pal.putpalette([0, 0, 0, 10, 120, 200] + [0] * 762)
    pal.info["transparency"] = 0
    pal.paste(1, (10, 10, 30, 30))
    out = decoded(b64(pal))
    assert min(out.getpixel((2, 2))) > 245 and out.getpixel((20, 20))[2] > 150
    photo = Image.new("RGB", (50, 50), (10, 120, 200))
    assert decoded(b64(photo, "JPEG")).getpixel((25, 25))[2] > 180  # ordinary photos are unchanged
