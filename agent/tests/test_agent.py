import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vms_agent import driver
from vms_agent.main import create_app

FAKE = Path(__file__).with_name("fake_scan.py")


@pytest.fixture
def scanner(tmp_path, monkeypatch):
    monkeypatch.setattr(driver.tempfile, "tempdir", str(tmp_path))  # temp dirs land where we can inspect them
    d = driver.LinuxReplayDriver(script=FAKE, python=sys.executable)
    monkeypatch.setattr(driver, "_find_device", lambda: object())
    return d


@pytest.fixture
def client(scanner):
    with TestClient(
        create_app(scanner, allowed_origins=["https://vms.local"], allowed_hosts=("127.0.0.1", "testserver"))
    ) as c:
        yield c


def test_status_connected_and_disconnected(client, monkeypatch):
    body = client.get("/status").json()
    assert body["state"] == "connected" and body["version"] == "0.2.0"
    monkeypatch.setattr(driver, "_find_device", lambda: None)
    assert client.get("/status").json()["state"] == "disconnected"


def test_scan_returns_two_jpegs(client):
    import base64

    r = client.post("/scan", json={"timeout": 5})
    assert r.status_code == 200
    faces = [base64.b64decode(f) for f in r.json()["faces"]]
    assert len(faces) == 2 and all(f[:2] == b"\xff\xd8" for f in faces)  # JPEG magic


@pytest.mark.parametrize(
    ("code", "status", "reason"),
    [(2, 503, "scanner_off"), (3, 408, "no_card"), (4, 409, "busy"), (5, 502, "scan_failed")],
)
def test_exit_codes_map_to_http(client, monkeypatch, code, status, reason):
    monkeypatch.setenv("FAKE_SCAN_EXIT", str(code))
    r = client.post("/scan", json={"timeout": 5})
    assert (r.status_code, r.json()["detail"]["reason"], r.json()["detail"]["code"]) == (status, reason, code)


def test_second_scan_while_busy_409(client, monkeypatch):
    monkeypatch.setenv("FAKE_SCAN_SLEEP", "1.5")
    first = threading.Thread(target=lambda: client.post("/scan", json={"timeout": 5}))
    first.start()
    time.sleep(0.4)
    assert client.get("/status").json()["state"] == "busy"
    r = client.post("/scan", json={"timeout": 5})
    assert (r.status_code, r.json()["detail"]["reason"]) == (409, "busy")
    first.join()


def test_cancel_kills_scan(client, monkeypatch):
    monkeypatch.setenv("FAKE_SCAN_SLEEP", "5")
    result = {}
    t = threading.Thread(target=lambda: result.update(r=client.post("/scan", json={"timeout": 10})))
    t.start()
    time.sleep(0.4)
    started = time.monotonic()
    assert client.post("/cancel").status_code == 204
    t.join()
    assert time.monotonic() - started < 2
    assert (result["r"].status_code, result["r"].json()["detail"]["reason"]) == (499, "cancelled")


def test_temp_dir_removed_after_failure(client, monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_SCAN_EXIT", "5")
    client.post("/scan", json={"timeout": 5})
    assert list(tmp_path.rglob("*.raw")) == [] and list(tmp_path.iterdir()) == []


def test_temp_dir_removed_after_success(client, tmp_path):
    client.post("/scan", json={"timeout": 5})
    assert list(tmp_path.iterdir()) == []


def test_cors_preflight_allows_private_network(client):
    r = client.options(
        "/scan",
        headers={
            "Origin": "https://vms.local",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Private-Network": "true",
        },
    )
    assert r.headers["access-control-allow-origin"] == "https://vms.local"
    assert r.headers["access-control-allow-private-network"] == "true"
    other = client.options("/scan", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in other.headers


def test_timeout_bounds_validated(client):
    assert client.post("/scan", json={"timeout": 0}).status_code == 422
    assert client.post("/scan", json={"timeout": 601}).status_code == 422


def test_foreign_host_header_rejected(client):
    """DNS rebinding: a page whose hostname resolves to 127.0.0.1 must not reach the agent."""
    assert client.get("/status", headers={"host": "evil.example:8765"}).status_code == 400
    assert client.get("/status", headers={"host": "127.0.0.1:8765"}).status_code == 200
