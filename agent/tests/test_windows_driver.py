"""Windows driver logic with a fake WIA backend and a temp ScanDoc folder: runs on any OS, no scanner needed."""

import io
import threading

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from vms_agent import driver_windows as w
from vms_agent.driver import CANCELLED, ScanError
from vms_agent.main import create_app


def _jpeg(color: str) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 25), color).save(out, "JPEG")
    return out.getvalue()


class ComError(Exception):
    """Shaped like pywin32's com_error: (hresult, text, excepinfo with the scode at [5], argerr)."""

    def __init__(self, scode: int):
        super().__init__(-2147352567, "Exception occurred.", (0, "WIA", "", None, 0, scode), None)


class FakeWia:
    def __init__(self, results: list, present: bool = True):
        self.results, self.present, self.calls = results, present, 0

    def find(self):
        return object() if self.present else None

    def scan_duplex(self):
        self.calls += 1
        r = self.results.pop(0)
        if isinstance(r, BaseException):
            raise r
        return r


class Clock:
    def __init__(self):
        self.t = 0.0

    def now(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.t += s


def make(results=None, mode="auto", tmp=None, present=True, backend=None):
    clock = Clock()
    fake = FakeWia(results or [], present)
    d = w.WindowsDriver(mode, tmp, backend=backend or (lambda: fake), clock=clock.now, sleep=clock.sleep)
    return d, fake, clock


def test_wia_scan_waits_for_the_card_then_returns_both_faces(tmp_path):
    d, fake, clock = make([ComError(w.ERR_PAPER_EMPTY), ComError(w.ERR_PAPER_EMPTY), [_jpeg("red"), _jpeg("blue")]],
                          tmp=tmp_path)  # fmt: skip
    faces = d.scan(timeout=10)
    assert len(faces) == 2 and all(f[:2] == b"\xff\xd8" for f in faces) and fake.calls == 3
    assert d.active_mode() == "wia"


@pytest.mark.parametrize(("scode", "code"), [(w.ERR_OFFLINE, 2), (w.ERR_DISCONNECTED, 2), (w.ERR_BUSY, 4)])
def test_wia_errors_map_to_agent_codes(tmp_path, scode, code):
    d, _, _ = make([ComError(scode)], tmp=tmp_path)
    with pytest.raises(ScanError) as e:
        d.scan(timeout=5)
    assert e.value.code == code and d.active_mode() == "wia"  # known conditions keep WIA


def test_no_card_before_timeout(tmp_path):
    d, _, _ = make([ComError(w.ERR_PAPER_EMPTY)] * 100, tmp=tmp_path)
    with pytest.raises(ScanError) as e:
        d.scan(timeout=3)
    assert e.value.code == 3


def test_unexpected_wia_error_switches_auto_to_the_button(tmp_path):
    d, _, _ = make([ComError(-1)], tmp=tmp_path)
    with pytest.raises(ScanError) as e:
        d.scan(timeout=5)
    assert e.value.code == 5 and d.active_mode() == "button"
    fixed, _, _ = make([ComError(-1)], mode="wia", tmp=tmp_path)
    with pytest.raises(ScanError):
        fixed.scan(timeout=5)
    assert fixed.active_mode() == "wia"  # mode wia never falls back


def test_without_wia_auto_uses_the_button(tmp_path):
    def no_wia():
        raise ImportError("pywin32 missing")

    d, _, _ = make(tmp=tmp_path, backend=no_wia)
    assert d.active_mode() == "button" and d.status() == "connected"  # ScanDoc exists
    d2, _, _ = make(tmp=tmp_path / "missing", backend=no_wia)
    assert d2.status() == "disconnected"


def test_button_scan_takes_the_new_pair_deletes_it_and_old_ones(tmp_path):
    (tmp_path / "2026-11-28-09-00-00-01.jpg").write_bytes(_jpeg("gray"))  # an earlier visitor's card
    (tmp_path / "2026-11-28-09-00-00-02.jpg").write_bytes(_jpeg("gray"))
    clock = Clock()

    def sleep(s: float) -> None:
        clock.sleep(s)
        if clock.t > 2 and not list(tmp_path.glob("*10-00-00*")):  # the visitor presses the button
            (tmp_path / "2026-11-28-10-00-00-01.jpg").write_bytes(_jpeg("red"))
            (tmp_path / "2026-11-28-10-00-00-02.jpg").write_bytes(_jpeg("blue"))

    d = w.WindowsDriver("button", tmp_path, backend=lambda: FakeWia([]), clock=clock.now, sleep=sleep)
    faces = d.scan(timeout=30)
    assert len(faces) == 2
    red, blue = (Image.open(io.BytesIO(f)).getpixel((5, 5)) for f in faces)
    assert red[0] > 200 and blue[2] > 200  # -01 (face up) first, -02 second
    assert list(tmp_path.iterdir()) == []  # nothing left behind, old pair included


def test_button_times_out_without_a_card_and_needs_docaction(tmp_path):
    d, _, _ = make(mode="button", tmp=tmp_path)
    with pytest.raises(ScanError) as e:
        d.scan(timeout=2)
    assert e.value.code == 3
    gone, _, _ = make(mode="button", tmp=tmp_path / "missing")
    with pytest.raises(ScanError) as e:
        gone.scan(timeout=2)
    assert e.value.code == 2


def test_cancel_and_busy(tmp_path):
    started = threading.Event()

    class Slow(FakeWia):
        def scan_duplex(self):
            started.set()
            raise ComError(w.ERR_PAPER_EMPTY)

    d = w.WindowsDriver("wia", tmp_path, backend=lambda: Slow([]), sleep=lambda s: threading.Event().wait(0.05))
    result: list = []
    t = threading.Thread(target=lambda: result.append(pytest.raises(ScanError, d.scan, 30)))
    t.start()
    started.wait(2)
    assert d.status() == "busy"
    with pytest.raises(ScanError) as busy:
        d.scan(5)
    assert busy.value.code == 4
    d.cancel()
    t.join(3)
    assert result and result[0].value.code == CANCELLED


def test_status_endpoint_reports_button_mode(tmp_path):
    d, _, _ = make(mode="button", tmp=tmp_path)
    with TestClient(create_app(d, ["https://vms.local"], ("127.0.0.1", "testserver"))) as c:
        body = c.get("/status").json()
    assert body["mode"] == "button" and body["state"] == "connected"


def test_auto_uses_the_button_when_wia_does_not_list_the_scanner(tmp_path):
    d, _, _ = make(tmp=tmp_path, present=False)  # WIA loads, but the D600 is not among its devices
    assert d.active_mode() == "button" and d.status() == "connected"
    no_docaction, _, _ = make(tmp=tmp_path / "missing", present=False)
    assert no_docaction.active_mode() == "wia" and no_docaction.status() == "disconnected"  # scanner off


def test_scandoc_is_emptied_at_start_and_after_a_timeout(tmp_path):
    (tmp_path / "old-01.jpg").write_bytes(b"x")
    (tmp_path / "old.pdf").write_bytes(b"x")
    d, _, _ = make(mode="button", tmp=tmp_path)
    assert list(tmp_path.iterdir()) == []  # cleared when the agent starts
    late = tmp_path / "late-01.jpg"

    def sleep(s: float) -> None:
        clock.sleep(s)
        late.write_bytes(b"x")  # a lone face arriving while waiting

    clock = Clock()
    d = w.WindowsDriver("button", tmp_path, backend=lambda: FakeWia([]), clock=clock.now, sleep=sleep)
    with pytest.raises(ScanError):
        d.scan(timeout=2)
    assert list(tmp_path.iterdir()) == []


class _Prop:
    def __init__(self, pid, value=None):
        self.PropertyID, self.Value = pid, value


class _Image:
    def __init__(self, data: bytes):
        self.FileData = type("FD", (), {"BinaryData": data})()


class _Item:
    def __init__(self, faces: list):
        self.Properties = [_Prop(w.PROP_COLOR_INTENT), _Prop(w.PROP_X_DPI), _Prop(w.PROP_Y_DPI)]
        self.faces = faces

    def Transfer(self, fmt):  # noqa: N802  (WIA's name)
        assert fmt == w.FORMAT_BMP  # the D600 driver rejects JPEG
        r = self.faces.pop(0)
        if isinstance(r, BaseException):
            raise r
        return _Image(r)


class _Device:
    def __init__(self, item):
        self.Properties = [_Prop(w.PROP_DOCUMENT_HANDLING_SELECT), _Prop(w.PROP_PAGES)]
        self.item = item

    def Items(self, i):  # noqa: N802
        return self.item


def _backend(faces: list):
    item = _Item(faces)
    device = _Device(item)
    name = _Prop(0, "Plustek MobileOffice D600 Plus")
    info = type("Info", (), {"Type": w.WIA_DEVICE_TYPE_SCANNER, "Connect": lambda self: device,
                             "Properties": lambda self, key: name})()  # fmt: skip
    b = object.__new__(w.WiaBackend)
    b.find = lambda: info  # type: ignore[method-assign]
    return b, device


def test_wia_backend_sets_feeder_duplex_all_pages_and_returns_both_sides():
    b, device = _backend([_jpeg("red"), _jpeg("blue")])
    faces = b.scan_duplex()
    props = {p.PropertyID: p.Value for p in device.Properties}
    assert len(faces) == 2 and props == {w.PROP_DOCUMENT_HANDLING_SELECT: w.FEEDER | w.DUPLEX, w.PROP_PAGES: 1}


def test_missing_back_side_is_a_wia_failure_not_no_card(tmp_path):
    b, _ = _backend([_jpeg("red"), ComError(w.ERR_PAPER_EMPTY)])
    d = w.WindowsDriver("auto", tmp_path, backend=lambda: b, sleep=lambda s: None)
    with pytest.raises(ScanError) as e:
        d.scan(timeout=30)
    assert e.value.code == 5 and d.active_mode() == "button"


def _info(**props):
    def get(self, key):
        if key not in props:
            raise KeyError(key)  # like a COM error for a property the driver does not report
        return _Prop(0, props[key])

    return type("Info", (), {"Properties": get})()


def test_d600_is_found_by_usb_vendor_when_wia_names_it_generically():
    # seen on the unit 2026-12-21: WIA lists the D600 Plus as "Sheetfed Scanner(7C8)"
    assert w.is_d600(_info(**{"Name": "Sheetfed Scanner(7C8)",
                              "PnP ID String": r"\\?\usb#vid_07b3&pid_1808#1#{6bdd1fc6}"}))  # fmt: skip
    assert w.is_d600(_info(Name="Plustek MobileOffice D600 Plus"))
    assert not w.is_d600(_info(**{"Name": "HP ScanJet", "PnP ID String": r"\\?\usb#vid_03f0&pid_1234"}))


def test_windows_replay_mode_runs_the_replay_driver_through_win_scan(monkeypatch):
    import sys

    import uvicorn

    from vms_agent import main

    seen = {}
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("VMS_AGENT_WINDOWS_MODE", "replay")
    monkeypatch.setattr(main, "create_app", lambda driver, origins: seen.setdefault("driver", driver))
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: None)
    main.run()
    d = seen["driver"]
    assert isinstance(d, main.LinuxReplayDriver) and d.script == main.WIN_SCAN and d.script.is_file()
