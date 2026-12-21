"""Runs the replay driver (driver_linux/scan.py) on Windows, with the same arguments and exit codes.

libusb comes from libusb_package. The Plustek driver keeps the D600 bound, so libusb opens it through UsbDk (Red Hat's
USB redirection driver, installed by deploy/kiosk-windows), switched on in pyusb's libusb context.
Kept outside driver_linux, which stays byte-identical to plustekDocumentScanner.
"""

import ctypes
import os
import runpy
import sys
from pathlib import Path

LIBUSB_OPTION_USE_USBDK = 1
USBDK_DIR = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "UsbDk Runtime Library"
SCAN = Path(__file__).resolve().parents[1] / "driver_linux" / "scan.py"


def use_usbdk() -> None:
    import libusb_package

    # libusb loads UsbDkHelper.dll by name, and UsbDk's MSI leaves it in Program Files, off the PATH
    os.environ["PATH"] = f"{USBDK_DIR};{os.environ.get('PATH', '')}"

    backend = libusb_package.get_libusb1_backend()  # pyusb's singleton: scan.py's plain usb.core.find() reuses it
    if backend is None:
        raise SystemExit(2)  # scan.py's "scanner not found"
    # On pyusb's own context: set as a default before libusb_init it fails ("UsbDk backend not available")
    if backend.lib.libusb_set_option(backend.ctx, ctypes.c_int(LIBUSB_OPTION_USE_USBDK)):
        print("UsbDk not available (is the UsbDk service installed?)", file=sys.stderr)
        raise SystemExit(4)


def main() -> None:
    use_usbdk()
    sys.path.insert(0, str(SCAN.parent))  # scan.py imports replay from its own folder
    sys.argv = [str(SCAN), *sys.argv[1:]]
    runpy.run_path(str(SCAN), run_name="__main__")


if __name__ == "__main__":
    main()
