# Server: Windows Server + Docker

One script, `vms.ps1`, installs and runs the whole server. The stack is `db` (PostgreSQL 16) → `migrate` (one-off schema
upgrade) → `api` (FastAPI + OCR) → `web` (Caddy: HTTPS, the kiosk/admin UI, `/api` proxy).

## 1. Requirements
- Windows Server 2019 or newer, 4 vCPU, 8 GB RAM, 50 GB disk (plus room for backups).
- **Docker with Linux containers**: Docker Desktop with the WSL2 backend (or Docker Engine in WSL2/a Linux VM).
  - Docker must start by itself after a reboot. Docker Desktop runs only inside a logged-on session: enable
    *Settings → General → Start Docker Desktop when you sign in* **and Windows auto-logon** for the account that
    installs VMS (a dedicated local account; lock the console with a screen-lock policy).
  - The Windows account that runs Docker must be in the `docker-users` group.
- A fixed IP address (or DNS name) for the server. Kiosks and the HTTPS certificate use it.
- The repository on the server, for example `C:\DJP-VMS` (`git clone`, or copy the folder).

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
- builds the images, starts the stack and runs the database migrations;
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
Double-click **`start.cmd`** or **`stop.cmd`**. Everything else runs from PowerShell in this folder:

| Command | Does |
|---|---|
| `.\vms.ps1 status` | Containers, API version, scheduled tasks, last backups |
| `.\vms.ps1 start` / `stop` / `restart` | Start or stop the stack. Data is kept |
| `.\vms.ps1 logs [api\|web\|db]` | Follow the logs (Ctrl+C to leave) |
| `.\vms.ps1 add-kiosk "Kiosk Lobi 2"` | New kiosk token (shown once) |
| `.\vms.ps1 backup` | Back up now |
| `.\vms.ps1 restore <backup folder>` | Restore a backup |
| `.\vms.ps1 uninstall` | Remove the scheduled tasks and stop. Data stays |

Script logs: `logs\vms.log` (every action) and `logs\task.log` (scheduled task output).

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
  2. Update the code (`git pull`, or copy the new release).
  3. Set the new `VMS_VERSION` in `.env`.
  4. Run `install.cmd` again. `migrate` upgrades the schema before the API starts.
- **Rollback:**
  1. Set the previous `VMS_VERSION` and check out the matching code.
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
| `install.cmd`, `start.cmd`, `stop.cmd` | Double-click shortcuts |
| `compose.yml` | The stack |
| `.env.example` → `.env` | Settings and secrets (never commit `.env`) |
| `api.Dockerfile`, `web.Dockerfile`, `Caddyfile` | Images and web server |
| `db-init/` | Creates the database role the API uses (first start only) |
