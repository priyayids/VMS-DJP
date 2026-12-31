# Service server on Windows Server 2022 (VM): requirements and post-deploy settings

Target: the VMS runs directly on Windows (PostgreSQL service, Python API, Caddy), no Docker, no Hyper-V.
The building database is reachable only from this server, so every integration test runs on it.

## A. Ask the site's IT before the visit

### The VM
| Item | Value |
|---|---|
| OS | Windows Server 2022 Standard, patched, English or Indonesian |
| CPU / RAM | 4 vCPU, 8 GB RAM (OCR and PostgreSQL share it) |
| Disk | C: 80 GB; a second disk D: 100 GB for data and backups |
| Nested virtualisation | Not needed |
| Network | Fixed IP, and a DNS name if they have one (e.g. `vms.djp.local`) |
| Account | A local administrator account for the install |
| Time | Time zone (UTC+07:00) Jakarta and NTP sync on: "visits today" and the reports depend on it |
| Antivirus | Exclude the PostgreSQL data folder from real-time scanning |
| Disk encryption | BitLocker on D: (personal data, UU PDP) |
| Windows Update | An agreed reboot window; the VMS starts again by itself |
| File transfer | How the offline bundle gets onto the VM (USB is often blocked: ask for a share or ISO mount instead) |

### Firewall
| From | To | Port | For |
|---|---|---|---|
| Kiosks, desk PCs | VMS server | 443, 80 | kiosk and admin |
| VMS server | building database | 3306 | Kartu Visitor lookup |
| VMS server | building images | 80/443, 22 (SFTP) or 445 (share), whichever they offer | Kartu Visitor photos |
| Building VMS (if it calls our API) | VMS server | 443 | `/api/integration/v1` |
| VMS server | NAS / backup share | 445 | off-server backup copy |

### From the building vendor
- Database host, port, database name.
- A **SELECT-only** account (user and password).
- How their images are reached: HTTP URL, shared folder, SFTP, or stored in the database.
- The area ID of the DJP section and the instansi ID of DJP (or find them with `check-building`, step C5).
- The badge number format (e.g. `T-12`).

## B. Before leaving the office
1. Rehearse on a Server 2022 VM against the mock building database (`deploy/dev/building-db`). Done on 2026-12-19
   (`docs/STATUS.md`); `scripts/check_rehearsal.py` repeats the visitor flow against a rehearsal server.
2. Bring the offline bundle, checked with `SHA256SUMS`.
3. Bring this checklist and an empty handover sheet.

## C0. On site, offline and without remote help
1. `.\vms.ps1 preflight` on the server: bundle files, disk, memory, ports, time zone. It changes nothing;
   `install.cmd` runs it first and stops before any change if a line says FAIL.
2. On the building server, with their IT's permission: `sudo bash building-fix-sftp.sh` (in `deploy/`). It checks
   their SSH settings, adds the read-only SFTP rule for `vms_ro`, and puts the original back if anything fails.
   `--undo` removes it later.
3. Something fails and cannot be solved there: `.\vms.ps1 support` writes one zip in `logs\` (logs, settings without
   passwords, Windows events) to take back to the office.
4. After the acceptance test, delete the bundle from the server: the program runs from `C:\Program Files\DJP VMS`.

## C. After the install, set these in order

| # | Where | What |
|---|---|---|
| 1 | Installer output | Write down the **kiosk token** and the **CA SHA-256** |
| 2 | Off the server | Copy `C:\Program Files\DJP VMS\.env` to a safe place (sealed USB or the company vault). Without it, the database cannot be opened and saved Kartu Visitor passwords are lost |
| 3 | Desk PCs | Trust the CA: download `https://<server>/vms-root.crt`, then `certutil -addstore -f Root vms-root.crt`, or push it by Group Policy |
| 4 | Admin → Pengguna & Role | Create staff accounts and roles; the installer's super admin is for setup only |
| 5 | `.\vms.ps1 building-setup` | Enter the vendor's values with area and instansi **empty**; run `.\vms.ps1 check-building`; read the area/instansi pairs, badge numbers and image test; set area, instansi, badge prefix and image method; check again until all lines are OK |
| 6 | `check-building` | Once it passes, it saves their table layout to `reports\building-layout-<date>.tsv` (column names only, no data): take that file back to the office |
| 7 | Admin → Master | Floors and visit purposes |
| 8 | `.\vms.ps1 add-kiosk "<name>"` | One token per kiosk; install each kiosk |
| 9 | Admin → Access Keys | Only if the building calls our API: a key limited to their server's IP; set `VMS_INTEGRATION_DOCS=false` |
| 10 | `.env` | `VMS_BACKUP_DIR` (install asked, default `D:\VMS-Backups`); arrange a copy to the NAS |
| 11 | `.\vms.ps1 backup` | First backup (then one every night); check the folder has `db.dump`, `media.tgz`, `caddy-ca.tgz`, `SHA256SUMS` (nightly dailies have no `media.tgz`) |
| 12 | Legacy cutover | Only if the old data is moved now (`legacy/README.md`) |
| 13 | Acceptance test | `OFFLINE.md` §7, including a real lobby badge from today through the kiosk |
| 14 | Handover sheet | Kiosk names and tokens, CA SHA-256, admin account owner, where `.env` is kept, server IP/DNS, vendor contact |
