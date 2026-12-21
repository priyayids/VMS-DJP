"""Scanner drivers. The agent talks to a ScanDriver; Linux uses the replay driver, Windows can add its own."""

import io
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Literal, Protocol

from PIL import Image

VENDOR, PRODUCT = 0x07B3, 0x1808  # Plustek MobileOffice D600 Plus
KNOWN_CODES = (2, 3, 4, 5)  # scan.py: off, no card, busy/no access, failed
CANCELLED = 499

State = Literal["connected", "disconnected", "busy"]


class ScanError(Exception):
    def __init__(self, code: int):
        super().__init__(f"scan failed with code {code}")
        self.code = code


class ScanDriver(Protocol):
    def status(self) -> State: ...
    def scan(self, timeout: int) -> list[bytes]: ...
    def cancel(self) -> None: ...


def _find_device() -> object | None:
    import usb.core

    try:
        backend = None
        if sys.platform == "win32":  # no libusb on Windows' PATH: the one shipped in libusb_package (win_scan.py)
            import libusb_package

            backend = libusb_package.get_libusb1_backend()
        return usb.core.find(idVendor=VENDOR, idProduct=PRODUCT, backend=backend)
    except (usb.core.NoBackendError, ImportError):
        return None


def to_jpeg(png: bytes) -> bytes:
    out = io.BytesIO()
    Image.open(io.BytesIO(png)).convert("RGB").save(out, "JPEG", quality=90)
    return out.getvalue()


class LinuxReplayDriver:
    """Runs scan.py (USB replay of the Windows driver) in a subprocess: a USB crash can't take the agent down."""

    def __init__(self, script: Path, python: str = sys.executable):
        self.script, self.python = script, python
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[bytes] | None = None
        self._cancelled = False

    def status(self) -> State:
        if self._lock.locked():
            return "busy"
        return "connected" if _find_device() is not None else "disconnected"

    def scan(self, timeout: int) -> list[bytes]:
        if not self._lock.acquire(blocking=False):
            raise ScanError(4)
        try:
            self._cancelled = False
            # The temp dir holds the raw scan and both faces (personal data): it is removed on every path out.
            with tempfile.TemporaryDirectory(prefix="vms-scan-") as tmp:
                prefix = str(Path(tmp) / "card")
                self._proc = subprocess.Popen(
                    [self.python, str(self.script), prefix, "--timeout", str(timeout)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                try:
                    code = self._proc.wait(timeout=timeout + 60)  # scan itself takes ~6 s after the card is grabbed
                except subprocess.TimeoutExpired:
                    self._proc.kill()
                    self._proc.wait()
                    code = 5
                if self._cancelled:
                    raise ScanError(CANCELLED)
                if code != 0:
                    raise ScanError(code if code in KNOWN_CODES else 5)
                return [to_jpeg((Path(tmp) / f"card_{face}.png").read_bytes()) for face in ("up", "down")]
        finally:
            self._proc = None
            self._lock.release()

    def cancel(self) -> None:
        proc = self._proc
        if proc is not None:
            self._cancelled = True
            proc.kill()
