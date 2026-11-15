"""Images on the media volume. Paths come only from server-built keys, never from user input."""

import base64
import binascii
import hashlib
import io
from pathlib import Path

from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError

from app.core.config import get_settings

Image.MAX_IMAGE_PIXELS = 40_000_000  # refuse decompression bombs


def path_for(key: str) -> Path:
    root = get_settings().media_dir.resolve()
    path = (root / key).resolve()
    if root not in path.parents:
        raise ValueError(f"storage key escapes media dir: {key!r}")
    return path


def write(key: str, data: bytes) -> None:
    path = path_for(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(path)


def move(src_key: str, dst_key: str) -> None:
    dst = path_for(dst_key)
    dst.parent.mkdir(parents=True, exist_ok=True)
    path_for(src_key).replace(dst)


def delete(key: str) -> None:
    path_for(key).unlink(missing_ok=True)


def decode_jpeg(b64: str, max_bytes: int) -> tuple[bytes, int, int]:
    """Base64 image (kiosk, admin) → re-encoded JPEG. 413 too big, 422 not an image."""
    if len(b64) * 3 // 4 > max_bytes:
        raise HTTPException(413, "image_too_large")
    try:
        raw = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "invalid_image") from None
    return decode_image(raw, max_bytes)


def decode_image(raw: bytes, max_bytes: int) -> tuple[bytes, int, int]:
    """Image file bytes → re-encoded JPEG (drops EXIF/GPS metadata and anything hidden in the file).
    413 too big, 422 not an image (PDFs, renamed files, decompression bombs)."""
    if len(raw) > max_bytes:
        raise HTTPException(413, "image_too_large")
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except (ValueError, UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(422, "invalid_image") from None
    out = io.BytesIO()
    _on_white(img).save(out, "JPEG", quality=90)
    return out.getvalue(), img.width, img.height


def _on_white(img: Image.Image) -> Image.Image:
    """RGB for JPEG. A transparent PNG is laid on white first: a plain convert() keeps whatever colour sits under the
    transparent pixels, which is often black, and turns a cut-out card or photo into a black block."""
    if img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        white = Image.new("RGB", rgba.size, (255, 255, 255))
        white.paste(rgba, mask=rgba.getchannel("A"))
        return white
    return img.convert("RGB")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
