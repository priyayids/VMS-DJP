# VMS scanner agent (kiosk PC)

A small localhost service that drives the Plustek MobileOffice D600 Plus. The kiosk page calls it at
`http://127.0.0.1:8765`; it never talks to the server and holds no credentials.

| Endpoint | Result |
|---|---|
| `GET /status` | `{"state": "connected" \| "disconnected" \| "busy", "version"}` |
| `POST /scan {"timeout": 60}` | `{"faces": [base64 JPEG, base64 JPEG]}`, or an error `{"detail": {"code", "reason"}}` |
| `POST /cancel` | 204; a running scan ends with 499 `cancelled` |

Scan errors:

| HTTP | reason | Kiosk shows |
|---|---|---|
| 503 | `scanner_off` | turn it on: hold the button 3 s until the light is green |
| 408 | `no_card` | insert the card |
| 409 | `busy` | another scan is running, or there is no USB permission |
| 502 | `scan_failed` | take the card out and try again |

## Driver
`driver_linux/` is the replay driver from `plustekDocumentScanner` (`scan.py`, `replay.py`). Its calibration is in
`driver_linux/ops/*.jsonl` and **belongs to one scanner unit**. When the unit changes, recalibrate it as described
in that project's `docs/LINUX.md` §6 and copy the new `ops/` here. Each scan runs in a subprocess inside a temp dir.
The temp dir, including the raw scan, is deleted after every scan, whatever the outcome.

## Install (Linux kiosk)
Use `deploy/kiosk-linux/install.sh`: it installs this agent as the `vms-agent` systemd service, with the udev rule,
the allowed origin and the kiosk browser. See `deploy/kiosk-linux/README.md`.

## Test
`uv run pytest`: the tests use `tests/fake_scan.py` and need no scanner.
