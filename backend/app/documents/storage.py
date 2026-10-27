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
    """Base64 image from the kiosk → re-encoded JPEG (drops EXIF/GPS metadata). 413 too big, 422 not an image."""
    if len(b64) * 3 // 4 > max_bytes:
        raise HTTPException(413, "image_too_large")
    try:
        raw = base64.b64decode(b64, validate=True)
        img = Image.open(io.BytesIO(raw))
        img.load()
    except (binascii.Error, ValueError, UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(422, "invalid_image") from None
    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=90)
    return out.getvalue(), img.width, img.height


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
