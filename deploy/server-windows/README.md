# Server: Windows Server + Docker

One script, `vms.ps1`, installs and runs the whole server. The stack is `db` (PostgreSQL 16) → `migrate` (one-off schema
upgrade) → `api` (FastAPI + OCR) → `web` (Caddy: HTTPS, the kiosk/admin UI, `/api` proxy).

## 1. Requirements
- Windows 10/11 or Windows Server 2022, 4 vCPU, 8 GB RAM, 50 GB disk (plus room for backups).
- **Docker with Linux containers**: Docker Desktop with the WSL2 backend. Windows Server 2019 has no WSL2, and Docker
  does not list Windows Server as supported for Docker Desktop (licence: paid for large organisations). For those
  cases see `deploy/OFFLINE.md` §3 (Hyper-V Ubuntu VM, without the vms.ps1 tools).
  - Docker must start by itself after a reboot. Docker Desktop runs only inside a logged-on session: enable
    *Settings → General → Start Docker Desktop when you sign in* **and Windows auto-logon** for the account that
    installs VMS (a dedicated local account; lock the console with a screen-lock policy).
  - The Windows account that runs Docker must be in the `docker-users` group.
- A fixed IP address (or DNS name) for the server. Kiosks and the HTTPS certificate use it.
- The repository on the server, for example `C:\DJP-VMS` (`git clone`, or copy the folder). Without internet: the
  offline bundle instead (`deploy/OFFLINE.md`); `install.cmd` then loads the images from `images\`.

## 2. Install
1. Open `C:\DJP-VMS\deploy\server-windows`.
2. Right-click **`install.cmd` → Run as administrator**. It asks for:

| Question | Answer |
|---|---|
| Server address | Every name/IP kiosks and desk PCs use, comma separated, e.g. `vms.djp.local, 10.10.1.20` |
| Backup folder | Default `C:\VMS-Backups`; best on a second disk |
| Admin username / password | The first super admin (min. 10 characters) |
| Kiosk name | Creates a kiosk token now; Enter skips (add later with `add-kiosk`) |
| Windows account | Only with Docker Engine as a service (no Docker Desktop): the account the tasks run as |

3. Write down the **kiosk token** and the **CA SHA-256** it prints at the end.

What the installer does:
- creates `.env` with three random secrets, readable only by Administrators and the installing/task account. The
  backup folder gets the same restriction;
- sets `VMS_VERSION` in `.env` from the release's `VERSION` file, then loads the images from `images\` (offline
  bundle) or builds them (needs internet), starts the stack and runs the database migrations;
- creates the roles and the admin user;
- registers two scheduled tasks:
  - **DJP VMS - Start at boot**: starts the stack. With Docker Desktop it runs one minute after the auto-logon,
    otherwise one minute after boot;
  - **DJP VMS - Monthly backup**: runs daily at 02:00 and makes one backup per month.

If `.env` is lost while the database volume still exists, install stops instead of creating new secrets (they would
not match the database). Put the old `.env` back, from a backup copy, then run install again.

Running `install.cmd` again is safe. It keeps `.env` and existing users, rebuilds and restarts the stack, and
re-registers the tasks.

Check: open `https://<server address>/admin` and log in.

## 3. Daily operation
Double-click **`start.cmd`** or **`stop.cmd`**. Double-click **`tools.cmd`** for a numbered menu: health check, live
log, errors only, save logs, backup now, both monthly reports, open the reports or backup folder, restart. Every
menu item is also a command, run from PowerShell in this folder:

| Command | Does |
|---|---|
| `.\vms.ps1 menu` | The same menu as `tools.cmd` |
| `.\vms.ps1 status` | Containers, API version, scheduled tasks, last backups |
| `.\vms.ps1 health` | Status plus free disk, database size, newest backup age (red after 35 days), last health check, server errors and failed logins in the last 24 h, visits today, each kiosk's last connection |
| `.\vms.ps1 start` / `stop` / `restart` | Start or stop the stack. Data is kept |
| `.\vms.ps1 live` | Follow the API log as readable lines in local time: status, path, duration, IP, request ID. Errors red, 4xx yellow |
| `.\vms.ps1 errors` | Follow only server errors (status 5xx and logged errors, with traceback) |
| `.\vms.ps1 save-logs [24]` | Save the last N hours (default 24) of all logs to `logs\export\` for a ticket |
| `.\vms.ps1 logs [api\|web\|db]` | Follow the raw logs (Ctrl+C to leave) |
| `.\vms.ps1 add-kiosk "Kiosk Lobi 2"` | New kiosk token (shown once) |
| `.\vms.ps1 building-setup` | Kartu Visitor: set the building database connection in `.env`, restart, test (`deploy/OFFLINE.md` §5) |
| `.\vms.ps1 check-building` | Kartu Visitor: test the connection and list the area/instansi codes and badge numbers seen today |
| `.\vms.ps1 backup` | Full backup now, separate from the monthly schedule: `<BACKUP_DIR>\<date>_<time>_manual\` |
| `.\vms.ps1 restore <backup folder>` | Restore a backup |
| `.\vms.ps1 report [2026-11]` | Monthly maintenance report (PM/CM) to `reports\`; see `docs/operations.md` |
| `.\vms.ps1 security-report [2026-11]` | Monthly security report to `reports\` |
| `.\vms.ps1 uninstall` | Remove the scheduled tasks and stop. Data stays |

Script logs: `logs\vms.log` (every action) and `logs\task.log` (scheduled task output).

## Where the data lives
| What | Where | Visible in Windows? |
|---|---|---|
| Database (visitors, visits, users, Log Aktivitas, health checks) | Docker volume `djp-vms_pgdata` | No: inside Docker Desktop's WSL2 disk |
| ID card images, face photos, profile photos | Docker volume `djp-vms_media` (`/data/media` in the API) | No: same; a backup copies them out as `media.tgz` |
| Local certificate authority | Docker volume `djp-vms_caddy_data` | No; backed up as `caddy-ca.tgz` |
| Backups | `BACKUP_DIR` (default `C:\VMS-Backups`), plain Windows folders | Yes |
| Reports | `reports\` next to this file | Yes |
| Script logs and saved logs | `logs\` and `logs\export\` next to this file | Yes |
| Container logs | Docker, rotated at 10 MB x 10 files per service | Through `live`, `errors`, `logs`, `save-logs` |

Docker Desktop keeps its WSL2 disk on C: by default (*Settings → Resources → Advanced → Disk image location* moves
it). Media stays in a Docker volume on purpose: a Windows folder mounted into the container is much slower and breaks
the Linux file permissions the API relies on.

## 4. Backups
- **When:** monthly, by the scheduled task. If the server was off on the 1st, the backup runs the next night. A
  backup also works while the stack is stopped (it starts only the database). A failed backup is deleted and retried
  the next night; see `logs\vms.log`.
- **Where:** `BACKUP_DIR` in `.env` (default `C:\VMS-Backups`), one folder per backup:
  `2026-11-01_0200_monthly\`, `..._manual\`, `..._pre-restore\`.
- **Contents:**
  - `db.dump`: the database (`pg_dump`). Every backup checks that the dump can be read back.
  - `media.tgz`: ID images and face photos.
  - `caddy-ca.tgz`: the local certificate authority.
  - `SHA256SUMS`: checksums, verified before a restore.
- **Retention:** the last `BACKUP_KEEP` (default 12) monthly backups. Manual and pre-restore backups are never
  deleted automatically.
- **Restore:** `.\vms.ps1 restore C:\VMS-Backups\2026-11-01_0200_monthly`. You must type `RESTORE` to confirm. It
  first makes a `pre-restore` backup, then replaces the database and media. An older backup is migrated to the
  current version. The stack is started again even if the restore fails.
- **Keep a copy off this server** (NAS, tape, another site). A backup on the same disk does not survive a disk
  failure.
- Backups hold personal data (UU PDP). Put `BACKUP_DIR` and the Docker data on an encrypted disk (BitLocker) and
  limit who can log in to the server.

## 5. Certificates
Caddy issues the HTTPS certificate from its own local CA. Every PC that opens the site must trust that CA root once.
- **Linux kiosks:** the kiosk installer does it automatically.
- **Windows desk PCs:** download `https://<server>/vms-root.crt` (accept the warning once), then in an admin
  shell: `certutil -addstore -f Root vms-root.crt`. Or deploy it by Group Policy (*Trusted Root Certification
  Authorities*).
- To use a real certificate: copy it into this folder, mount it in `compose.yml` (`./certs:/certs:ro` under
  `web`), and in `Caddyfile` replace `tls internal` with `tls /certs/vms.crt /certs/vms.key`. Then run
  `install.cmd` again.
- To add a server address later: edit `VMS_SITE_ADDRESS` in `.env`, then `.\vms.ps1 restart`. Kiosks that open the
  server by IP must use the IP in `VMS_DEFAULT_SNI` (browsers send no name for an IP).

## 6. Upgrade and rollback
- **Upgrade:**
  1. `.\vms.ps1 backup`.
  2. Update the code (`git pull`), or unpack the new offline bundle. A new bundle folder: copy the old `.env` into its
     `deploy\server-windows\` first (install stops without it while the database exists, by design).
  3. Run `install.cmd` again. It sets `VMS_VERSION` from the new `VERSION`; `migrate` upgrades the schema before the
     API starts.
- **Rollback:**
  1. Go back to the previous release's folder or bundle (its `VERSION` is the old one), with the same `.env`.
  2. Run `install.cmd`.
  3. `.\vms.ps1 restore <the backup made before the upgrade>`. Downgrade migrations are not relied on.

## 7. Legacy cutover (import the old system, once)
```powershell
mkdir legacy; copy <path>\backup_djp_YYYY_MM_DD.sql legacy\dump.sql
docker compose --profile legacy up -d legacy-mysql     # loads the dump into RAM (tmpfs); wait ~2 min
docker compose run --rm -v <path>\public\images\visitor:/legacy-images:ro api `
  vms-import --mysql-url mysql+pymysql://root:legacy@legacy-mysql:3306/legacy --media /legacy-images --dry-run
# read the printed reconciliation, then run again without --dry-run
docker compose --profile legacy down legacy-mysql      # the RAM copy is gone with the container
```
- The report (`summary.md`, `rows.csv`, `company_merges.csv`) is written to the `media` volume under
  `import-reports/`. It contains ids and reasons only.
- The import is idempotent: rerun it with a newer dump at go-live. Changes made in the new system are kept.
- Delete `legacy\dump.sql` afterwards: it holds personal data.

## 8. Troubleshooting
| Symptom | Check |
|---|---|
| `Docker is not running` | Start Docker Desktop and check it uses Linux containers (`docker info` → `OSType: linux`) |
| Stack not up after reboot | `logs\task.log`; with Docker Desktop, auto-logon must be enabled |
| Browser certificate warning | The PC does not trust the CA (§5), or the address is missing from `VMS_SITE_ADDRESS` |
| Kiosk "not enrolled" | Token revoked or mistyped: `add-kiosk`, then re-run the kiosk installer |
| Monthly backup missing | `.\vms.ps1 status` (task result), `logs\vms.log` |

The admin pages keep a Server-Sent Events stream open (`/api/v1/events`). A proxy placed in front of Caddy must not
buffer it or time it out. The server sends a keep-alive every 25 s.

## Files
| File | Purpose |
|---|---|
| `vms.ps1` | The control script (all commands above) |
| `install.cmd`, `start.cmd`, `stop.cmd`, `tools.cmd` | Double-click shortcuts (`tools.cmd`: the menu) |
| `compose.yml` | The stack |
| `.env.example` → `.env` | Settings and secrets (never commit `.env`) |
| `api.Dockerfile`, `web.Dockerfile`, `Caddyfile` | Images and web server |
| `db-init/` | Creates the database role the API uses (first start only) |
