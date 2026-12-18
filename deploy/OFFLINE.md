# Deploy plan: site without internet

The server (and the kiosks) at the site have no internet. Everything they need comes on one USB disk: the
**offline bundle**, built beforehand on a PC with internet.

## 1. Before the site visit (office, with internet)
1. All tests pass and the release is tagged (`VERSION`).
2. Build the bundle on a Linux PC with Docker:
   ```bash
   deploy/offline/build-bundle.sh --dry-run        # every download answers?
   deploy/offline/build-bundle.sh                  # -> dist/djp-vms-<version>-offline/  (about 3 GB)
   ```
   Add `--with-docker-desktop` and/or `--with-ubuntu-iso` when the server has no Docker yet (§3).
3. Copy `dist/djp-vms-<version>-offline/` to the USB disk. On site, check it: `sha256sum -c SHA256SUMS` (Linux)
   or compare a few with `Get-FileHash` (Windows).
4. Ask the building vendor in advance (`docs/building-db.md`, "Still to confirm"): database host and port, a
   SELECT-only account, the image URL, and whether port 3306 is open from the VMS server.
5. Rehearse once on a test VM with the same Windows version as the site. The Docker step is the one most likely to
   surprise.

| Bundle folder | What |
|---|---|
| `deploy/server-windows/images/` | The server images (API, web, PostgreSQL): `install.cmd` loads them instead of building |
| `deploy/kiosk-linux/offline/` | Ubuntu 24.04 packages incl. Google Chrome (local apt repo), `uv`, the agent's wheels |
| `deploy/kiosk-windows/offline/` | Python 3.12 installer, the agent's Windows wheels, the Plustek driver |
| `deploy/docker-kit/debs/` | Docker Engine for an Ubuntu 24.04 VM (local apt repo) |
| `deploy/docker-kit/windows/` | Docker Desktop + WSL package (only with `--with-docker-desktop`) |
| `deploy/docker-kit/ubuntu-*.iso` | Ubuntu Server for a Hyper-V VM (only with `--with-ubuntu-iso`) |

## 2. Network checklist (ask the site's IT before the visit)
| From | To | Port | For |
|---|---|---|---|
| Kiosks, desk PCs | VMS server | 443 (and 80) | kiosk and admin |
| VMS server | building database | 3306 | Kartu Visitor lookup |
| VMS server | building web server | 80/443 (their image URL) | Kartu Visitor photos |
| Building VMS (if it uses our integration API) | VMS server | 443 | `/api/integration/v1` |

The VMS server needs a fixed IP. The kiosks find it by IP or by a DNS name the site provides.

## 3. Server: Docker
Which way depends on the server, so check it on the first visit (`winver`):

| Server | Docker | Notes |
|---|---|---|
| Docker already installed (Linux containers) | use it | Nothing to add: `install.cmd` loads the images |
| Windows 10/11, or Server 2022 | **Docker Desktop** from `docker-kit/windows/` | Install the WSL `.msi` first, then Docker Desktop, both offline. Docker Desktop needs a paid subscription for organisations over 250 people or USD 10 M turnover: check DJP's licensing before using it. Docker does not list Windows Server as a supported system for Docker Desktop |
| Server 2019 (no WSL2), or Docker Desktop not allowed | **Hyper-V VM with Ubuntu 24.04** + Docker Engine from `docker-kit/debs/` | Most robust: the VM gets its own LAN IP and runs the same images. The server tools (`vms.ps1`) are Windows-only: in the VM, run the stack with `docker compose` directly (no menu, tasks or backups) |

Docker Engine directly in WSL2 (without Docker Desktop) is not offered: ports inside WSL2 are only reachable from
the Windows host itself, not from the kiosks, without extra port forwarding that has to be redone at every boot.

Docker Engine in the Ubuntu VM, offline:
```bash
# from the bundle copied into the VM (e.g. /opt/djp-vms-offline)
D=/opt/djp-vms-offline/deploy/docker-kit/debs
echo "deb [trusted=yes] file:$D ./" | sudo tee /etc/apt/sources.list.d/djp-docker.list
sudo apt-get update && sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo rm /etc/apt/sources.list.d/djp-docker.list
sudo docker load -i /opt/djp-vms-offline/deploy/server-windows/images/djp-vms-*.tar.gz
```

## 4. Server: install
`deploy\server-windows\README.md` §2: right-click `install.cmd` → Run as administrator. With `images\` present it
loads them, starts the stack without building or pulling, and sets `VMS_VERSION` to this release. Note the **kiosk
token** and **CA SHA-256** it prints.

## 5. Integration values (Kartu Visitor)
With the vendor's details at hand, on the server:
```powershell
.\vms.ps1 building-setup     # or tools.cmd -> 12
```
It asks for host, port, database, the SELECT-only user and password, then area, instansi, badge prefix and image URL,
writes them to `.env`, restarts the API and runs the test. Test again any time with `.\vms.ps1 check-building`
(tools.cmd → 11). The test is read only and shows codes and counts, never a visitor's name:

```
      Database: mysql+pymysql://vms_ro@10.254.10.30:3306/vms_kpdjpnew
      Filters: area=(none) instansi=(none) badge prefix='VST-'
OK    Network: port reachable
OK    Login: connected, session is READ ONLY
OK    Account rights: SELECT only
OK    Visits today: area A-0003 / instansi 61: 8, area A-0003 / instansi 64: 3, area A-0001 / instansi 3: 2
      Badge numbers today: VST-0007, VST-0008, VST-0009, VST-0010, VST-0011
      visitor_checkOut values: 0000-00-00 00:00:00 (10), 2026-12-11 08:00:00 (1)
OK    Images: sftp: works: sftp://vms_ro@10.254.10.30:8022/mnt/.../vms_kpdjp/dir_uploads/visitor/area_3/webcam/...
```
How to read it and tune the values:
1. Run it first with area and instansi **empty**: *Visits today* lists every area/instansi pair in use. Ask the
   building which area is the DJP section and which instansi is DJP, then set them with `building-setup`.
2. *Badge numbers today* shows the real badge format: set the prefix (`VST-`) to what comes before the number.
   Leading zeros do not matter: `VST-0016` is found when the visitor types `16`.
3. *visitor_checkOut values*: the most common value for people still inside must be `0000-00-00 00:00:00`. If it is
   something else (empty, `NULL`), tell the developers: the lookup's "not checked out" rule must change.
4. *Images* FAIL: their image paths are not served over HTTP. Leave the image URL empty (the kiosk photographs the
   card) and ask the vendor about a read-only file share.
5. *Account rights* FAIL: the account can write. Ask the vendor for a SELECT-only account (the VMS still opens every
   session READ ONLY, but the account is the real guarantee).

## 6. Kiosks
| Kiosk OS | Installer | Offline requirement |
|---|---|---|
| Ubuntu 24.04 (desktop) | `deploy/kiosk-linux/install.sh` | Ubuntu **24.04** exactly: the bundle's packages and its Python 3.12 match it |
| Windows 10/11 | `deploy/kiosk-windows/install.cmd` (Run as administrator) | none; the driver installer and calibration need clicks (README) |

## 7. Acceptance test on site
1. `.\vms.ps1 health` (tools.cmd → 1): all containers up, API version and schema shown, disk OK.
2. Admin: `https://<server>/admin` from a desk PC, log in.
3. Each kiosk: the start screen opens full screen; *Mulai* → card choice shows **Kartu Visitor gedung** when §5 is set.
4. Scan a KTP on each kiosk (Linux: card pulled in by itself; Windows: see its README if the button is needed).
5. Kartu Visitor: a badge handed out by the building lobby today → name confirmation → our form.
6. Register one test visit, approve it in the admin, check in, check out.
7. `.\vms.ps1 backup`, then `.\vms.ps1 report <this month, e.g. 2026-11>` (without a month it takes last month):
   the file opens in Excel.
8. Delete the test visit's data if the site requires it, and note the kiosk tokens in the handover sheet.
