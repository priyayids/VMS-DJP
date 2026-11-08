#!/usr/bin/env python3
"""Scan an ID card on Linux with the D600 Plus: replay captured driver traffic, decode, crop.

    sudo .venv/bin/python tools/scan.py out/ktp [--timeout 60]   # -> out/ktp_up.png, out/ktp_down.png
    sudo .venv/bin/python tools/scan.py --decode out/ktp1.raw out/ktp   # decode an existing raw dump

Profile: 300 dpi, 24-bit color, duplex (captured from the Windows driver, ops/*.jsonl).
Raw layout: rows of 7440 B = blocks A|B, each 1240 px x RGB. Green is crossed between blocks:
  face down (toward block B) = (B.R, A.G, B.B);  face up = (A.R, B.G, A.B) mirrored horizontally.
"""
import os
import sys

import numpy as np
from PIL import Image

from replay import WAIT_PAPER, run

WIDTH, ROW = 1240, 7440
OPS = ["ops/init.jsonl", WAIT_PAPER, "ops/prefeed.jsonl", "ops/scan_ktp_300c_duplex.jsonl"]


def decode(raw):
    d = np.frombuffer(raw[: len(raw) // ROW * ROW], np.uint8).reshape(-1, ROW)
    a = d[:, : ROW // 2].reshape(-1, WIDTH, 3)
    b = d[:, ROW // 2 :].reshape(-1, WIDTH, 3)
    down = np.dstack([b[..., 0], a[..., 1], b[..., 2]])
    up = np.dstack([a[..., 0], b[..., 1], a[..., 2]])[:, ::-1]
    return up, down


def crop(img, thresh=60, fill=0.6):
    # card is bright on the scanner's black backing; noise rows at the end of the stream are only partly bright
    mask = img.max(axis=2) > thresh
    rows = np.flatnonzero(mask.mean(axis=1) > fill)
    if rows.size == 0:
        return img
    r0, r1 = rows[0], rows[-1] + 1
    cols = np.flatnonzero(mask[r0:r1].mean(axis=0) > fill)
    # shortcut: no deskew; cards fed against the left guide come out within ~1 degree, add deskew if OCR suffers
    return img[r0:r1, cols[0] : cols[-1] + 1]


def save(raw, prefix):
    for name, img in zip(("up", "down"), decode(raw)):
        img = crop(img)
        Image.fromarray(np.ascontiguousarray(img)).save(f"{prefix}_{name}.png", dpi=(300, 300))
        print(f"{prefix}_{name}.png {img.shape[1]}x{img.shape[0]}")


MIN_ROWS = 700  # a 54 mm card is ~640 rows at 300 dpi; captured scans returned 894-926 rows
RECOVER = "pull the card out, hold the button 3 s (off), 3 s again (on), then retry"
# exit codes for callers: 0 ok, 2 scanner off/unplugged, 3 no card in time, 4 no access, 5 scan failed
ERRORS = {
    2: "scanner not found: plug in USB and hold Scan/Power 3 s until the LED is green",
    3: "no card inserted within the timeout",
    4: "cannot access scanner: run with sudo (or install tools/99-plustek-d600plus.rules); "
    "if the Windows sandbox is running it holds the device: docker compose -f sandbox/compose.yml stop",
    5: "scan failed: " + RECOVER,
}


def main(argv):
    if argv[1] == "--decode":
        save(open(argv[2], "rb").read(), argv[3])
        return 0
    import usb.core

    timeout = float(argv[argv.index("--timeout") + 1]) if "--timeout" in argv else None
    prefix, raw_path = argv[1], argv[1] + ".raw"
    try:
        got = run(OPS, raw_path, card_timeout=timeout)
    except LookupError:
        return 2
    except TimeoutError:
        return 3
    except usb.core.USBError as e:
        print(f"USB error: {e}", file=sys.stderr)
        return 4 if e.errno in (13, 16) else 5  # EACCES / EBUSY
    if got % ROW or got // ROW < MIN_ROWS:
        print(f"incomplete image: {got} bytes ({got / ROW:.1f} rows, need >= {MIN_ROWS} whole rows)", file=sys.stderr)
        return 5
    save(open(raw_path, "rb").read(), prefix)
    return 0


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))  # vms-DJP/agent: ops/ sits next to this script
    code = main(sys.argv)
    if code:
        print(f"ERROR {code}: {ERRORS[code]}", file=sys.stderr)
    sys.exit(code)
