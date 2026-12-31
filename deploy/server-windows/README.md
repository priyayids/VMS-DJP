# Server: Windows Server (native)

One script, `vms.ps1`, installs and runs the whole server. No Docker: three Windows services run it, in this order:
`djp-vms-db` (PostgreSQL 16) → `djp-vms-api` (FastAPI + OCR, localhost only) → `djp-vms-web` (Caddy: HTTPS, the
kiosk/admin UI, `/api` proxy). They start at boot, without anyone logged on, and restart when they stop.

The install puts the program in **`C:\Program Files\DJP VMS`** (below: the program folder) and everything runs from
there. The bundle is only the installer: delete it from the server afterwards, and keep the USB disk for updates.
The API is installed as compiled Python, without its source. That hides the code; it does not protect it (bytecode can
be read back, and the site's administrators own the server).

The Linux demo still runs the Docker files in this folder (`compose.yml`, `*.Dockerfile`, `db-init/`); `vms.ps1` does
not use them.

## 1. Requirements
- Windows Server 2022 (tested on a Windows 11 rehearsal machine first), 4 vCPU, 8 GB RAM, 50 GB disk plus room for
  backups. A VM is fine: no Hyper-V, WSL or nested virtualisation.
- A fixed IP address (or DNS name) for the server. Kiosks and the HTTPS certificate use it.
- The **offline bundle** (`deploy/OFFLINE.md`), unpacked on the server, e.g. `D:\djp-vms-0.4.0-offline`. Its
  `deploy\server-windows\offline\` folder holds everything the install needs: PostgreSQL, Python, the API's packages,
  Caddy, WinSW, the Visual C++ runtime and the built web app. A plain `git clone` lacks these.

## 2. Install
1. Open `<bundle>\deploy\server-windows`.
2. Right-click **`install.cmd` → Run as administrator**. It asks for:

| Question | Answer |
|---|---|
| Server address | Every name/IP kiosks and desk PCs use, comma separated, e.g. `vms.djp.local, 10.10.1.20`. The default is the address on the adapter with the default gateway |
| Data folder | Database, ID images, photos, local CA. Default `D:\VMS-Data` when D: is a fixed disk |
| Backup folder | Default `D:\VMS-Backups` (or C:) |
| Admin username / password | The first super admin (min. 10 characters) |
| Kiosk name | Creates a kiosk token now; Enter skips (add later with `add-kiosk`) |

3. Write down the **kiosk token** and the **CA SHA-256** it prints at the end.

What the installer does:
- copies the program to the program folder, readable by Administrators, SYSTEM and the installing account only;
- creates `.env` there with random secrets (signing key, settings key, two database passwords), readable only by
  Administrators, SYSTEM and the installing account. The data and backup folders get the same restriction (plus
  NetworkService on the data folder, which runs PostgreSQL);
- installs the Visual C++ runtime if missing, unpacks PostgreSQL, Python and Caddy into `runtime\`, installs the API's
  packages from `offline\wheels` and checks that the OCR loads;
- creates the database (first install only), registers the three services, opens TCP 80 and 443 (incoming) in the Windows
  firewall, runs the schema migrations and starts everything;
- creates the roles and the admin user;
- registers **DJP VMS - Nightly backup** (as SYSTEM, every night at 02:00).

If `.env` is lost while the database still exists, install stops instead of creating new secrets (they would not
match the database). Put the old `.env` back, from a backup copy, then run install again.

Running `install.cmd` again is safe. It keeps `.env`, the data and existing users, and re-registers the services.

Check: open `https://<server address>/admin` and log in.

The launchers run `vms.ps1` with `powershell -Command`, not `-File`: under `-File`, Windows refused to create the
services (error 1783) on the rehearsal machine. Run commands the same way, or from an open PowerShell window.

## 3. Daily operation
Double-click **`start.cmd`** or **`stop.cmd`**. Double-click **`tools.cmd`** for a numbered menu: health check, live
log, errors only, save logs, backup now, both monthly reports, open the reports or backup folder, restart. Every
menu item is also a command, run from an administrator PowerShell in the program folder:

| Command | Does |
|---|---|
| `.\vms.ps1 menu` | The same menu as `tools.cmd` |
| `.\vms.ps1 status` | Services, API version, the backup task, last backups |
| `.\vms.ps1 health` | Status plus free disk, database size, newest backup age (red after 2 days), last health check, server errors and failed logins in the last 24 h, visits today, each kiosk's last connection |
| `.\vms.ps1 start` / `stop` / `restart` | Start or stop the services. `start` also brings the schema up to date. Data is kept |
| `.\vms.ps1 live` | Follow the API log as readable lines in local time: status, path, duration, IP, request ID. Errors red, 4xx yellow |
| `.\vms.ps1 errors` | Follow only server errors (status 5xx and logged errors, with traceback) |
| `.\vms.ps1 save-logs [24]` | Save the logs changed in the last N hours (default 24) to `logs\export\` for a ticket |
| `.\vms.ps1 logs [api\|web\|db]` | Follow one service's raw log (Ctrl+C to leave) |
| `.\vms.ps1 add-kiosk "Kiosk Lobi 2"` | New kiosk token (shown once) |
| `.\vms.ps1 preflight` | Check the server before an install (files, disk, memory, ports, time zone); changes nothing. `install` runs it first |
| `.\vms.ps1 support` | One zip in `logs\` to take home after a problem: logs, Windows events, settings with passwords masked |
| `.\vms.ps1 building-setup` | Kartu Visitor: set the building database connection in `.env`, open those ports outgoing in the Windows firewall, restart, test. The site's values are filled in: only the two passwords are typed (`deploy/OFFLINE.md` §5) |
| `.\vms.ps1 check-building` | Kartu Visitor: test the connection, list the area/instansi codes and visitor codes seen today, and save their table layout to `reports\building-layout-<date>.tsv` |
| `.\vms.ps1 backup` | Full backup now, separate from the nightly schedule: `<VMS_BACKUP_DIR>\<date>_<time>_manual\` |
| `.\vms.ps1 restore <backup folder>` | Restore a backup |
| `.\vms.ps1 report [2026-11]` | Monthly maintenance report (PM/CM) to `reports\`; see `docs/operations.md` |
| `.\vms.ps1 security-report [2026-11]` | Monthly security report to `reports\` |
| `.\vms.ps1 uninstall` | Remove the services, firewall rules and backup task. Data stays |

The services also appear in *Services* (`services.msc`) as "DJP VMS ...".

## Where the data lives
| What | Where |
|---|---|
| Database (visitors, visits, users, Log Aktivitas, health checks) | `<DATA_DIR>\pgdata` |
| ID card images, face photos, profile photos | `<DATA_DIR>\media` (`VMS_MEDIA_DIR`) |
| Local certificate authority | `<DATA_DIR>\caddy\pki` |
| Backups | `VMS_BACKUP_DIR` (default `D:\VMS-Backups`) |
| Settings and secrets | `.env` in the program folder: **not in the backups**, keep a copy off the server |
| Reports | `reports\` in the program folder |
| Programs (PostgreSQL, Python, Caddy, the service wrappers) | `runtime\` in the program folder; install recreates it |
| Script logs | `logs\vms.log` (every action), `logs\task.log` (backup task) |
| Service logs | `logs\djp-vms-api.out.log` / `.err.log`, `logs\djp-vms-web.*.log`, rolled at 10 MB x 10 files; database: `<DATA_DIR>\pgdata\log`, one file per weekday |

## 4. Backups
- **When:** every night at 02:00, by the scheduled task. The month's first is kept as the monthly one. A
  backup also works while the API is stopped (it starts only the database). A failed backup is deleted and retried
  the next night; see `logs\vms.log`.
- **Where:** `VMS_BACKUP_DIR` in `.env`, one folder per backup: `2026-11-01_0200_monthly\`, `..._manual\`,
  `..._pre-restore\`.
- **Contents:**
  - `db.dump`: the database (`pg_dump`). Every backup checks that the dump can be read back.
  - `media.tgz`: ID images and face photos. Not in daily backups: only monthly, manual and pre-restore ones.
  - `caddy-ca.tgz`: the local certificate authority.
  - `SHA256SUMS`: checksums, verified before a restore.
- **Retention:** the last `BACKUP_KEEP_DAILY` (default 14) daily and `BACKUP_KEEP` (default 12) monthly backups, each a
  full database dump; photos are in the 12 monthly ones only, so plan disk space for about 13 times the photo
  folder. A disk failure can lose up to a month of photos (the database keeps every visit). Manual and pre-restore backups are never
  deleted automatically.
- **Restore:** `.\vms.ps1 restore D:\VMS-Backups\2026-11-01_0200_monthly`. You must type `RESTORE` to confirm. It
  first makes a `pre-restore` backup, then replaces the database and media. An older backup is migrated to the
  current version. The services are started again even if the restore fails.
- **Keep a copy off this server** (NAS, tape, another site), and a copy of `.env`: without it the database cannot
  be opened by a new install.
- Backups and the data folder hold personal data (UU PDP). Put them on an encrypted disk (BitLocker) and limit who
  can log in to the server.

## 5. Certificates
Caddy issues the HTTPS certificate from its own local CA. Every PC that opens the site must trust that CA root once.
- **Kiosks:** the kiosk installers do it automatically.
- **Windows desk PCs:** download `https://<server>/vms-root.crt` (accept the warning once), then in an admin
  shell: `certutil -addstore -f Root vms-root.crt`. Or deploy it by Group Policy (*Trusted Root Certification
  Authorities*).
- To use a real certificate: copy `vms.crt` and `vms.key` into a `certs\` folder here, and in `Caddyfile` replace
  `tls internal` with `tls <full path>/certs/vms.crt <full path>/certs/vms.key` (forward slashes). Then
  `.\vms.ps1 restart`.
- To add a server address later: edit `VMS_SITE_ADDRESS` in `.env`, then run `install.cmd` from the bundle again (the web service
  takes the address when it is registered). Kiosks that open the server by IP must use the IP in `VMS_DEFAULT_SNI`
  (browsers send no name for an IP).

## 6. Upgrade and rollback
- **Upgrade:**
  1. `.\vms.ps1 backup`.
  2. Run `install.cmd` from the new offline bundle. It stops the services, replaces the program, keeps `.env`, logs,
     reports and the data folder, and migrates the schema. An install from before 2026-12-20 ran inside its bundle
     folder: its `.env` is copied over, and that folder can be deleted once the new version works.
- **Rollback:**
  1. Run the previous bundle's `install.cmd`.
  2. `.\vms.ps1 restore <the backup made before the upgrade>`. Downgrade migrations are not relied on.

## 7. Legacy cutover (import the old system, once)
The old MySQL data is converted on an office Linux PC by `deploy/legacy/migrate.sh` into a folder that
`.\vms.ps1 restore` loads here. Steps, and what to copy from the old server: `deploy/legacy/README.md`.

## 8. Troubleshooting
| Symptom | Check |
|---|---|
| A service is stopped | `.\vms.ps1 status`; `logs\djp-vms-api.err.log` (API), `logs\djp-vms-web.err.log` (Caddy), `<DATA_DIR>\pgdata\log` (database) |
| `502` in the browser | The API is starting (about a minute after boot) or failing: `logs\djp-vms-api.err.log` |
| Certificate error on every PC at once | The server's clock: set it right, then `.\vms.ps1 restart` (issues a new certificate) |
| Browser certificate warning | The PC does not trust the CA (§5), or the address is missing from `VMS_SITE_ADDRESS` |
| Kiosk "not enrolled" | Token revoked or mistyped: `add-kiosk`, then re-run the kiosk installer |
| Nightly backup missing | `.\vms.ps1 status` (task result), `logs\task.log`, `logs\vms.log` |
| Install: error 1783 creating a service | The script was started with `-File`: use `install.cmd`, or `powershell -Command "& '.\vms.ps1' install"` |

The admin pages keep a Server-Sent Events stream open (`/api/v1/events`). A proxy placed in front of Caddy must not
buffer it or time it out. The server sends a keep-alive every 25 s.

## Files
| File | Purpose |
|---|---|
| `vms.ps1` | The control script (all commands above) |
| `install.cmd`, `start.cmd`, `stop.cmd`, `tools.cmd` | Double-click shortcuts (`tools.cmd`: the menu) |
| `.env.example` → `.env` | Settings and secrets (never commit `.env`); the API reads it too |
| `Caddyfile` | Web server (shared with the Docker demo; `vms.ps1` sets its paths) |
| `offline\` | Bundle only: the Windows downloads `install` uses |
| `compose.yml`, `api.Dockerfile`, `web.Dockerfile`, `db-init/` | The Linux demo (Docker), not used here |
