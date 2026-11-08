"""Benchmark OCR + parsing on real card scans, ON THIS MACHINE ONLY. Prints booleans and timings, never card text.

uv run python scripts/ocr_benchmark.py KTP front.png back.png
"""

import sys
import time
from pathlib import Path

from app.ocr.engine import read_lines
from app.ocr.parse import nik_info, parse, pick_data_side


def main(id_type: str, paths: list[str]) -> None:
    t0 = time.monotonic()
    faces = [read_lines(Path(p).read_bytes()) for p in paths]
    ocr_s = time.monotonic() - t0
    side = pick_data_side(faces, id_type)
    p = parse(id_type, faces[side]) if side is not None else None
    f = p.fields if p else {}
    nik = f.get("id_number", "")
    print(
        {
            "id_type": id_type,
            "ocr_seconds": round(ocr_s, 2),
            "picked_face": side,
            "id_found": bool(nik),
            "id_len": len(nik),
            "nik_decodes": bool(nik_info(nik)) if id_type in ("KTP", "SIM") else None,
            "name_found": len(f.get("name", "")) >= 3,
            "birth_found": "birth_date" in f,
            "sex_found": "sex" in f,
            "confidence": p.confidence if p else {},
            "warnings": p.warnings if p else ["no_data_side"],
        }
    )


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
