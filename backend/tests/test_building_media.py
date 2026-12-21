"""Kartu Visitor images: every VMS_BUILDING_MEDIA_MODE turns one of their stored values into image bytes."""

import base64
import functools
import http.server
import socket
import threading

import pytest

from app.building import source as building
from app.core.config import get_settings

IMAGE = b"\xff\xd8 mock jpeg bytes"
FACE = "MOCK FACE O'NEIL-6b1ba622b2ef7.jpeg"
VALUE = f"dir_uploads/visitor/area_3/webcam/{FACE}"  # their stored shape: relative, the visitor's name in it
SFTP = ("127.0.0.1", 52222)  # deploy/dev/building-db mock: user vms_ro, password vms_ro, their app folder at /app


@pytest.fixture
def media(tmp_path, monkeypatch):
    """Their media tree in a folder, and settings with no image source configured."""
    (tmp_path / "dir_uploads" / "visitor" / "area_3" / "webcam").mkdir(parents=True)
    (tmp_path / VALUE).write_bytes(IMAGE)
    s = get_settings()
    for name, value in [("building_media_url", None), ("building_media_dir", None), ("building_sftp_user", None),
                        ("building_sftp_host", None), ("building_sftp_host_key", None),
                        ("building_sftp_key_path", None), ("building_media_mode", "http")]:  # fmt: skip
        monkeypatch.setattr(s, name, value)
    return tmp_path


def test_file_mode_reads_below_the_media_dir(media, monkeypatch):
    monkeypatch.setattr(get_settings(), "building_media_dir", str(media))
    assert building.fetch_image(VALUE, "file") == IMAGE
    assert building.fetch_image("dir_uploads/visitor/area_3/webcam/missing.jpeg", "file") is None
    assert building.fetch_image("dir_uploads/../../etc/passwd", "file") is None


def test_file_mode_refuses_files_over_the_limit(media, monkeypatch):
    monkeypatch.setattr(get_settings(), "building_media_dir", str(media))
    (media / "big.jpeg").write_bytes(b"x" * (building.MAX_IMAGE_BYTES + 1))
    assert building.fetch_image("big.jpeg", "file") is None


def test_modes_without_their_setting_get_nothing(media):
    for mode in ("http", "file", "sftp"):
        assert building.fetch_image(VALUE, mode) is None


@pytest.mark.parametrize(
    "value", [base64.b64encode(IMAGE).decode(), "data:image/jpeg;base64," + base64.b64encode(IMAGE).decode()]
)
def test_inline_mode_decodes_base64_and_data_urls(value):
    assert building.fetch_image(value, "inline") == IMAGE
    assert building.fetch_image(value[:20] + "\n" + value[20:], "inline") == IMAGE  # wrapped base64


@pytest.mark.parametrize("value", ["", VALUE, "not base64!", "data:image/jpeg;base64,"])
def test_inline_mode_rejects_what_is_not_base64(value):
    assert building.fetch_image(value, "inline") is None


def test_http_mode_fetches_from_the_media_url(media, monkeypatch):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(media))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        monkeypatch.setattr(get_settings(), "building_media_url", f"http://127.0.0.1:{server.server_port}/")
        assert building.fetch_image(VALUE) == IMAGE  # the mode in use when none is given; spaces URL-encoded
        assert building.fetch_image("dir_uploads/visitor/area_3/webcam/missing.jpeg") is None
    finally:
        server.shutdown()


def test_path_modes_never_connect_for_odd_values(media, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "building_sftp_host", "building.local")
    monkeypatch.setattr(s, "building_sftp_user", "vms_ro")
    monkeypatch.setattr(building.paramiko.SSHClient, "connect", lambda *a, **k: pytest.fail("must not connect"))
    for value in ("../../etc/passwd", "http://evil/x.jpg", "dir_uploads/a\\b.jpg", "dir_uploads/a\x00.jpeg"):
        assert building.fetch_image(value, "sftp") is None


def _sftp_up() -> bool:
    try:
        socket.create_connection(SFTP, timeout=0.5).close()
        return True
    except OSError:
        return False


mock_sftp = pytest.mark.skipif(not _sftp_up(), reason="mock SFTP down: docker compose -f deploy/dev/building-db/...")


@pytest.fixture
def sftp(media, monkeypatch):
    s = get_settings()
    for name, value in [("building_sftp_host", SFTP[0]), ("building_sftp_port", SFTP[1]),
                        ("building_sftp_user", "vms_ro"), ("building_sftp_password", "vms_ro"),
                        ("building_sftp_dir", "/app")]:  # fmt: skip
        monkeypatch.setattr(s, name, value)
    return s


@mock_sftp
def test_sftp_mode_reads_from_the_mock(sftp, monkeypatch):
    assert building.fetch_image(VALUE, "sftp")
    assert building.fetch_image("dir_uploads/visitor/area_3/webcam/missing.jpeg", "sftp") is None
    monkeypatch.setattr(sftp, "building_sftp_password", "wrong")
    assert building.fetch_image(VALUE, "sftp") is None


@mock_sftp
def test_sftp_host_key_pin(sftp, monkeypatch):
    key = building.sftp_host_key()
    assert key and key.startswith("SHA256:")
    monkeypatch.setattr(sftp, "building_sftp_host_key", key)
    assert building.fetch_image(VALUE, "sftp")
    monkeypatch.setattr(sftp, "building_sftp_host_key", "SHA256:someoneelse")
    assert building.fetch_image(VALUE, "sftp") is None


@pytest.mark.parametrize(("pin", "passed", "says"), [
    (None, None, "to pin it"), ("SHA256:same", None, "(pinned)"), ("SHA256:other", False, "NOT the pinned"),
])  # fmt: skip
def test_diagnosis_names_a_changed_host_key(media, monkeypatch, pin, passed, says):
    monkeypatch.setattr(get_settings(), "building_sftp_user", "vms_ro")
    monkeypatch.setattr(get_settings(), "building_sftp_host_key", pin)
    monkeypatch.setattr(building, "sftp_host_key", lambda: "SHA256:same")
    steps = {what: (ok, detail) for ok, what, detail in building._diagnose_images(VALUE)}
    assert steps["SFTP host key"][0] is passed and says in steps["SFTP host key"][1]


def test_diagnosis_tries_every_mode_and_names_the_one_that_works(media, monkeypatch):
    monkeypatch.setattr(get_settings(), "building_media_dir", str(media))
    steps = {what: (ok, detail) for ok, what, detail in building._diagnose_images(VALUE)}
    assert steps["Images: http (in use)"] == (None, "not set up (VMS_BUILDING_MEDIA_URL empty)")
    assert steps["Images: file"][0] is True
    assert steps["Images: inline"][0] is None
    assert steps["Images"] == (None, "the mode in use gets nothing: set VMS_BUILDING_MEDIA_MODE=file")
