"""Stands in for driver_linux/scan.py in tests: same argv and exit codes, synthetic images."""

import os
import sys
import time
from pathlib import Path

from PIL import Image

time.sleep(float(os.environ.get("FAKE_SCAN_SLEEP", "0")))
prefix = sys.argv[1]
Path(prefix + ".raw").write_bytes(b"raw")
code = int(os.environ.get("FAKE_SCAN_EXIT", "0"))
if code:
    sys.exit(code)
for face, color in (("up", "white"), ("down", "gray")):
    Image.new("RGB", (100, 63), color).save(f"{prefix}_{face}.png")
