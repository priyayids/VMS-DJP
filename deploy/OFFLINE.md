# Deploy plan: site without internet

The server (and the kiosks) at the site have no internet. Everything they need comes on one USB disk: the
**offline bundle**, built beforehand on a PC with internet.

## 1. Before the site visit (office, with internet)
1. All tests pass and the release is tagged (`VERSION`).
2. Build the bundle on a Linux PC with Docker (for the Ubuntu kiosk packages), Node and uv:
   ```bash
   deploy/offline/build-bundle.sh --dry-run        # every download answers?
   deploy/offline/build-bundle.sh                  # -> dist/djp-vms-<version>-offline/
   ```
   The server part alone is about 550 MB (`--skip-kiosk-linux --skip-kiosk-windows`).
3. Copy `dist/djp-vms-<version>-offline/` to the USB disk. On site, check it: `sha256sum -c SHA256SUMS` (Linux)
   or compare a few with `Get-FileHash` (Windows).
4. Ask the building vendor in advance (`docs/building-db.md`, "Still to confirm"): database host and port, a
   SELECT-only account, the image URL, and whether port 3306 is open from the VMS server.
5. Rehearse once on a test VM with the same Windows version as the site (`SERVER-2022-CHECKLIST.md` B1).

| Bundle folder | What |
|---|---|
| `deploy/server-windows/offline/` | PostgreSQL 16, Python 3.12 (NuGet zip), the API's Windows wheels, Caddy, WinSW, the Visual C++ runtime, the built web app |
| `deploy/kiosk-linux/offline/` | Ubuntu 24.04 packages incl. Google Chrome (local apt repo), `uv`, the agent's wheels |
| `deploy/kiosk-windows/offline/` | Python 3.12 installer, the agent's Windows wheels, the Plustek driver |

## 2. Network checklist (ask the site's IT before the visit)
| From | To | Port | For |
|---|---|---|---|
| Kiosks, desk PCs | VMS server | 443 (and 80) | kiosk and admin |
| VMS server | building database | 3306 | Kartu Visitor lookup |
| VMS server | building web server | 80/443 (their image URL) | Kartu Visitor photos |
| Building VMS (if it uses our integration API) | VMS server | 443 | `/api/integration/v1` |

The VMS server needs a fixed IP. The kiosks find it by IP or by a DNS name the site provides.

## 3. Server: Windows, native
The server runs PostgreSQL, the API and Caddy directly on Windows as services: no Docker, WSL, Hyper-V or nested
virtualisation, so a Windows Server 2022 VM works as it is (`deploy/server-windows/README.md`). Docker Desktop is
not used: Docker does not support it on Windows Server, and in a VM it needs nested virtualisation.

## 4. Server: install
In `deploy\server-windows`, right-click `install.cmd` → Run as administrator. It installs everything
from `offline\` and needs no internet. It checks the server first and changes nothing if a line says FAIL
(`.\vms.ps1 preflight` runs that check alone). If it cannot be solved there: `.\vms.ps1 support` makes one zip to take home. Note the **kiosk token** and **CA SHA-256** it prints.
The program is then in `C:\Program Files\DJP VMS`; all later commands run there, and the bundle can be deleted from the server.
Copy `.env` from that folder to a safe place: it is not in the backups.

## 5. Integration values (Kartu Visitor)
With the vendor's details at hand, on the server, in an administrator PowerShell:
```powershell
cd 'C:\Program Files\DJP VMS'; Set-ExecutionPolicy -Scope Process Bypass
.\vms.ps1 building-setup     # or tools.cmd -> 12
```
It asks for host, port, database, the SELECT-only user and password, then area, instansi, badge prefix and the image
method, writes them to `.env`, restarts the API and runs the test. When the test passes it also saves their table
layout (column names, no data) to `reports\building-layout-<date>.tsv`: bring that file back to the office. Test again any time with `.\vms.ps1 check-building`
(tools.cmd → 11). The test is read only and shows codes and counts, never a visitor's name:

```
      Database: mysql+pymysql://vms_ro@10.254.10.30:3306/vms_kpdjpnew
      Filters: area=(none) instansi=(none) card prefix='VST-'
OK    Network: port reachable
OK    Login: connected, session is READ ONLY
OK    Account rights: SELECT only
OK    Visits today: area A-0003 / instansi 61: 8, area A-0003 / instansi 64: 3, area A-0001 / instansi 3: 2
      Visitor codes today: 0001, 0002, 0003, 0004, 0005
      visitor_checkOut values: 0000-00-00 00:00:00 (10), 2026-12-11 08:00:00 (1)
OK    Images: sftp: works: sftp://vms_ro@10.254.10.30:8022/mnt/.../vms_kpdjp/dir_uploads/visitor/area_3/webcam/...
```
The site's values (survey 2026-12-11) are already the defaults: press Enter, and type only the two passwords. `-` as the
host turns Kartu Visitor off. How to read the test and tune the values:
1. Run it first with area and instansi **empty**: *Visits today* lists every area/instansi pair in use. Ask the
   building which area is the DJP section and which instansi is DJP, then set them with `building-setup`.
2. *Visitor codes today* shows the real 4-digit codes (`0016`). The prefix (`VST-`) is only the text shown on the
   kiosk before the typed digits. Leading zeros do not matter: `0016` is found when the visitor types `16`.
3. *visitor_checkOut values*: the most common value for people still inside must be `0000-00-00 00:00:00`. If it is
   something else (empty, `NULL`), tell the developers: the lookup's "not checked out" rule must change.
4. *Images*: every method that has its values is tried; set the one marked `works` as the method in use. If none
   works, the kiosk photographs the card instead.
5. *Account rights* FAIL: the account can write. Ask the vendor for a SELECT-only account (the VMS still opens every
   session READ ONLY, but the account is the real guarantee).

## 6. Kiosks
| Kiosk OS | Installer | Offline requirement |
|---|---|---|
| Ubuntu 24.04 (desktop) | `deploy/kiosk-linux/install.sh` | Ubuntu **24.04** exactly: the bundle's packages and its Python 3.12 match it |
| Windows 10/11 | `deploy/kiosk-windows/install.cmd` (Run as administrator) | none; the driver installer and calibration need clicks (README) |

## 7. Acceptance test on site
1. `.\vms.ps1 health` (tools.cmd → 1): all three services running, API version and schema shown, disk OK.
2. Admin: `https://<server>/admin` from a desk PC, log in.
3. Each kiosk: the start screen opens full screen; *Mulai* → card choice shows **Kartu Visitor gedung** when §5 is set.
4. Scan a KTP on each kiosk (Linux: card pulled in by itself; Windows: see its README if the button is needed).
5. Kartu Visitor: a badge handed out by the building lobby today → name confirmation → our form.
6. Register one test visit, approve it in the admin, check in, check out.
7. `.\vms.ps1 backup`, then `.\vms.ps1 report <this month, e.g. 2026-11>` (without a month it takes last month):
   the file opens in Excel.
8. Delete the test visit's data if the site requires it, and note the kiosk tokens in the handover sheet.
