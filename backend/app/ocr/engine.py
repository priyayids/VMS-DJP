"""Offline OCR (RapidOCR: PaddleOCR models on onnxruntime, bundled in the wheel). ID data never leaves the server."""

import logging
import os
import threading
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import cv2
import numpy as np

log = logging.getLogger(__name__)
_lock = threading.Lock()  # one inference at a time: kiosk traffic is low and this caps memory use


@dataclass(frozen=True)
class Line:
    text: str
    conf: float
    box: tuple[float, float, float, float]  # x0, y0, x1, y1

    @property
    def y(self) -> float:
        return (self.box[1] + self.box[3]) / 2


@lru_cache
def _engine() -> Any:
    from rapidocr_onnxruntime import RapidOCR

    # Half the cores: one scan used every core, and the single API process must keep answering other requests meanwhile.
    n = max(1, (os.cpu_count() or 2) // 2)
    return RapidOCR(intra_op_num_threads=n, inter_op_num_threads=n)  # global keys: RapidOCR copies them to each model


def _respace(gray: Any, box: tuple[float, float, float, float], text: str, chars: list, char_boxes: list) -> str:
    """The Chinese recognition model glues Latin words together ("BUDISANTOSO"). Put a space back wherever the line
    image has a blank gap wider than a quarter of the line height: letters sit 1-4 px apart, words 8+ px (300 dpi)."""
    if " " in text or len(chars) < 2 or len(chars) != len(char_boxes) or "".join(chars) != text:
        return text
    x0, y0, x1, y1 = (round(v) for v in box)
    crop = gray[max(y0, 0) : y1, max(x0, 0) : x1]
    if crop.size == 0:
        return text
    threshold, _ = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    ink = (crop < threshold).any(axis=0)
    gaps, start = [], None  # x centre of each wide blank run between two inked columns
    for x, inked in enumerate(ink):
        if not inked and start is None:
            start = x
        elif inked and start is not None:
            if x - start >= (y1 - y0) / 4:
                gaps.append(max(x0, 0) + (start + x) / 2)
            start = None
    centres = [(min(p[0] for p in q) + max(p[0] for p in q)) / 2 for q in char_boxes]
    out = [chars[0]]
    for i in range(1, len(chars)):
        a, b = sorted((centres[i - 1], centres[i]))  # sorted: a line read upside down comes back right to left
        if any(a < g < b for g in gaps):
            out.append(" ")
        out.append(chars[i])
    return "".join(out)


def read_lines(image: bytes) -> list[Line]:
    """Text lines top-to-bottom, left-to-right."""
    try:
        with _lock:
            result, _ = _engine()(image, return_word_box=True)
    except Exception as e:  # odd shapes (e.g. 8000x4) make the engine raise; unreadable is not a server error
        log.warning("OCR engine failed: %s", type(e).__name__)  # type only: never the image or its text
        return []
    gray = cv2.imdecode(np.frombuffer(image, np.uint8), cv2.IMREAD_GRAYSCALE) if result else None
    lines = []
    for points, text, conf, *words in result or []:
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        box = (min(xs), min(ys), max(xs), max(ys))
        text = str(text).strip()
        if gray is not None and len(words) >= 2:
            text = _respace(gray, box, text, words[1], words[0])
        lines.append(Line(text, float(conf), box))
    return sorted((ln for ln in lines if ln.text), key=lambda ln: (round(ln.y / 20), ln.box[0]))
