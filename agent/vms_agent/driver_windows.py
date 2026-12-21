"""Windows driver for the Plustek D600 Plus via the official Plustek driver (plustekDocumentScanner docs/WINDOWS.md).

Two ways, chosen per scan:
- **WIA** (default): the agent starts a duplex feeder scan itself, so the kiosk flow is the same as on Linux.
  Written from the WIA automation API without the scanner at hand: confirm on the unit (docs: deploy/kiosk-windows).
- **Button**: the verified path. The visitor presses the scanner's button, DocAction writes
  `<ScanDoc>\\<timestamp>-01.jpg` (face up) and `-02.jpg` (face down); the agent takes that pair and deletes it.

`auto` uses WIA while the scanner is listed there and has not failed; after an unexpected WIA error it switches to
the button for the rest of the agent's life, and `/status` says so, so the kiosk can tell the visitor to press it.
"""

import contextlib
import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from vms_agent.driver import CANCELLED, ScanError, State, to_jpeg

Mode = Literal["wia", "button", "auto"]
DEFAULT_SCANDOC = Path(r"C:\Users\Public\Documents\ScanDoc")

# WIA constants (wia.h / WIA automation library)
WIA_DEVICE_TYPE_SCANNER = 1
# BMP: the D600 driver offers only BMP (JPEG fails with E_INVALIDARG, seen 2026-12-21); to_jpeg converts it
FORMAT_BMP = "{B96B3CAB-0728-11D3-9D7B-0000F81EF32E}"
PROP_DOCUMENT_HANDLING_SELECT = 3088
PROP_PAGES = 3096
PROP_COLOR_INTENT = 6146
PROP_X_DPI, PROP_Y_DPI = 6147, 6148
FEEDER, DUPLEX = 0x001, 0x004
INTENT_COLOR = 0x001
ERR_PAPER_EMPTY = -2145320957  # 0x80210003 WIA_ERROR_PAPER_EMPTY: no card in the slot (yet)
ERR_BUSY = -2145320954  # 0x80210006 WIA_ERROR_BUSY
ERR_OFFLINE = -2145320955  # 0x80210005 WIA_ERROR_OFFLINE
ERR_DISCONNECTED = -2145320939  # 0x80210015 WIA_S_NO_DEVICE_AVAILABLE
NAME_HINTS = ("d600", "plustek", "mobileoffice", "a6 duplex")
# Plustek's USB vendor id, in WIA's "PnP ID String": the driver names the D600 "Sheetfed Scanner(7C8)", no hint above
USB_VENDOR = "vid_07b3"
POLL_SECONDS = 1.0
log = logging.getLogger(__name__)


def _hresult(e: BaseException) -> int | None:
    """The WIA error code inside a pywin32 COM error (excepinfo[5] is the scode)."""
    args = getattr(e, "args", ())
    if len(args) >= 3 and isinstance(args[2], tuple) and len(args[2]) >= 6 and isinstance(args[2][5], int):
        return args[2][5]
    return args[0] if args and isinstance(args[0], int) else None


class WiaBackend:
    """The real WIA calls (pywin32 COM). Kept small so tests can replace it with a fake."""

    def __init__(self) -> None:
        import pythoncom  # pyright: ignore[reportMissingModuleSource]  # pywin32, Windows only
        import win32com.client  # pyright: ignore[reportMissingModuleSource]

        self._com, self._client = pythoncom, win32com.client

    def _manager(self) -> Any:
        self._com.CoInitialize()  # each FastAPI worker thread needs COM initialised
        return self._client.Dispatch("WIA.DeviceManager")

    def find(self) -> Any | None:
        """The D600's DeviceInfo, or None when it is off or not installed."""
        for info in self._manager().DeviceInfos:
            if info.Type == WIA_DEVICE_TYPE_SCANNER and is_d600(info):
                return info
        return None

    def scan_duplex(self) -> list[bytes]:
        """One duplex feeder pass at 300 dpi colour: [face up, face down] as BMP. Raises the COM error as is."""
        info = self.find()
        if info is None:
            raise ScanError(2)
        device = info.Connect()
        # Pages 1: the D600 driver rejects 0 ("all") with E_INVALIDARG (seen 2026-12-21); one duplex card is one page
        for pid, value in ((PROP_DOCUMENT_HANDLING_SELECT, FEEDER | DUPLEX), (PROP_PAGES, 1)):
            _set(device.Properties, pid, value)
        item = device.Items(1)
        for pid, value in ((PROP_COLOR_INTENT, INTENT_COLOR), (PROP_X_DPI, 300), (PROP_Y_DPI, 300)):
            _set(item.Properties, pid, value)
        faces = [bytes(item.Transfer(FORMAT_BMP).FileData.BinaryData)]  # front; raises PAPER_EMPTY with no card
        try:
            faces.append(bytes(item.Transfer(FORMAT_BMP).FileData.BinaryData))  # back, from the same pass
        except Exception as e:
            # The card went through but no back side came: not "no card yet". A plain error marks WIA as failing.
            raise RuntimeError(f"WIA gave no back side (HRESULT {_hresult(e)})") from e
        return faces


def is_d600(info: Any) -> bool:
    """By USB vendor id, or by name for drivers that report one."""
    text = []
    for key in ("PnP ID String", "Name"):
        with contextlib.suppress(Exception):  # a driver may not report the property at all
            text.append(str(info.Properties(key).Value).lower())
    joined = " ".join(text)
    return USB_VENDOR in joined or any(h in joined for h in NAME_HINTS)


def _set(props: Any, pid: int, value: int) -> None:
    for p in props:
        if p.PropertyID == pid:
            p.Value = value
            return


class WindowsDriver:
    def __init__(
        self,
        mode: Mode = "auto",
        scandoc: Path = DEFAULT_SCANDOC,
        backend: Callable[[], Any] = WiaBackend,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.mode, self.scandoc = mode, scandoc
        self._backend_factory, self._backend, self._no_wia = backend, None, False
        self._clock, self._sleep = clock, sleep
        self._lock = threading.Lock()
        self._cancelled = False
        self._wia_failed = False
        self._clear_scandoc()  # whatever DocAction left there before the agent started

    # --- what the kiosk sees ---------------------------------------------------------------------------------
    def active_mode(self) -> Literal["wia", "button"]:
        if self.mode == "button":
            return "button"
        if self.mode == "auto" and (self._wia_failed or not self._wia_lists_scanner()):
            # WIA missing, failing, or not listing the D600 (feature deselected, TWAIN only): the button if DocAction
            # is there; otherwise stay on WIA so the kiosk reports the scanner as off.
            return "button" if self.scandoc.is_dir() or self._wia() is None else "wia"
        return "wia"

    def _wia_lists_scanner(self) -> bool:
        wia = self._wia()
        try:
            return wia is not None and wia.find() is not None
        except Exception:
            return False

    def status(self) -> State:
        if self._lock.locked():
            return "busy"
        if self._wia_lists_scanner():
            return "connected"
        # In button mode presence can't be checked (DocAction only writes files): ready whenever its folder exists.
        return "connected" if self.active_mode() == "button" and self.scandoc.is_dir() else "disconnected"

    def scan(self, timeout: int) -> list[bytes]:
        if not self._lock.acquire(blocking=False):
            raise ScanError(4)
        try:
            self._cancelled = False
            if self.active_mode() == "wia":
                return self._scan_wia(timeout)
            return self._scan_button(timeout)
        finally:
            self._lock.release()

    def cancel(self) -> None:
        self._cancelled = True

    def _clear_scandoc(self) -> None:
        """Scans are personal data: nothing stays in ScanDoc (DocAction's output folder, readable by every user)."""
        try:
            for f in self.scandoc.iterdir():
                if f.is_file():
                    f.unlink(missing_ok=True)
        except OSError:
            pass

    # --- WIA ---------------------------------------------------------------------------------------------------
    def _wia(self) -> Any | None:
        if self._backend is None and not self._no_wia:
            try:
                self._backend = self._backend_factory()
            except Exception:  # pywin32 missing or WIA not available
                self._no_wia = True
        return self._backend

    def _scan_wia(self, timeout: int) -> list[bytes]:
        """Retries while the slot is empty (WIA has no 'wait for card'), like the Linux driver waits for a card."""
        wia = self._wia()
        assert wia is not None
        deadline = self._clock() + timeout
        while True:
            if self._cancelled:
                raise ScanError(CANCELLED)
            try:
                return [to_jpeg(f) for f in wia.scan_duplex()]
            except ScanError:
                raise
            except Exception as e:
                code = _hresult(e)
                if code == ERR_PAPER_EMPTY:
                    if self._clock() >= deadline:
                        raise ScanError(3) from None
                    self._sleep(POLL_SECONDS)
                    continue
                if code in (ERR_OFFLINE, ERR_DISCONNECTED):
                    raise ScanError(2) from None
                if code == ERR_BUSY:
                    raise ScanError(4) from None
                log.warning("WIA scan failed: HRESULT %s (%s)", hex((code or 0) & 0xFFFFFFFF), e)  # no image data in e
                if self.mode == "auto":
                    self._wia_failed = True  # from now on the button; /status tells the kiosk
                raise ScanError(5) from None

    # --- Button (DocAction) ------------------------------------------------------------------------------------
    def _pairs(self) -> dict[str, dict[str, Path]]:
        found: dict[str, dict[str, Path]] = {}
        if self.scandoc.is_dir():
            for f in self.scandoc.glob("*-0[12].jp*g"):
                stem, side = f.stem.rsplit("-", 1)
                found.setdefault(stem, {})[side] = f
        return found

    def _scan_button(self, timeout: int) -> list[bytes]:
        if not self.scandoc.is_dir():
            raise ScanError(2)  # DocAction not installed or never ran
        self._clear_scandoc()  # an earlier visitor's card must not be handed to this one
        deadline = self._clock() + timeout
        while True:
            if self._cancelled:
                self._clear_scandoc()  # a pair arriving as the visitor left
                raise ScanError(CANCELLED)
            for sides in self._pairs().values():
                if {"01", "02"} - set(sides):
                    continue
                files = [sides["01"], sides["02"]]
                if not _settled(files, self._sleep):
                    continue
                try:
                    return [to_jpeg(f.read_bytes()) for f in files]
                except OSError:
                    raise ScanError(5) from None
                finally:
                    for f in files:  # personal data: never left behind in ScanDoc
                        f.unlink(missing_ok=True)
            if self._clock() >= deadline:
                self._clear_scandoc()
                raise ScanError(3)
            self._sleep(POLL_SECONDS)


def _settled(files: list[Path], sleep: Callable[[float], None]) -> bool:
    """True once DocAction has finished writing both files (sizes unchanged across a short wait)."""
    try:
        sizes = [f.stat().st_size for f in files]
        sleep(0.3)
        return all(s > 0 for s in sizes) and sizes == [f.stat().st_size for f in files]
    except OSError:
        return False
