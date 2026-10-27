"""Offline OCR (RapidOCR: PaddleOCR models on onnxruntime, bundled in the wheel). ID data never leaves the server."""

import threading
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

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

    return RapidOCR()


def read_lines(image: bytes) -> list[Line]:
    """Text lines top-to-bottom, left-to-right."""
    with _lock:
        result, _ = _engine()(image)
    lines = []
    for points, text, conf in result or []:
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        lines.append(Line(str(text).strip(), float(conf), (min(xs), min(ys), max(xs), max(ys))))
    return sorted((ln for ln in lines if ln.text), key=lambda ln: (round(ln.y / 20), ln.box[0]))
