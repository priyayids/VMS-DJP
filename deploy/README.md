# Deployment: Windows Server VM (Docker)

The stack is `db` (PostgreSQL 16) → `migrate` (one-off schema upgrade) → `api` (FastAPI + OCR) → `web` (Caddy: TLS,
the kiosk/admin UI, `/api` proxy). It needs Docker with **Linux containers** (Docker Desktop with WSL2, or Docker
Engine in a Linux VM). Kiosk PCs additionally run the scanner agent (`agent/README.md`).

## 1. First install
```powershell
cd deploy
copy .env.example .env      # fill in: VMS_SITE_ADDRESS, three different secrets (openssl rand -hex 32)
docker compose build
docker compose up -d --wait
docker compose exec api vms-admin seed
docker compose exec api vms-admin create-user --username admin --name Administrator --role SUPER_ADMIN
docker compose exec api vms-admin create-kiosk --name "Kiosk Lobi"     # token shown once
```
Check: `https://<VMS_SITE_ADDRESS>/api/version` → `{"version": "...", "schema_revision": "..."}`.

## 2. Certificates (local CA)
Caddy issues the site certificate from its own local CA (`tls internal`). Every kiosk and desk PC must trust that
root **once**. Without it, the browser blocks the camera and shows warnings.
```powershell
docker compose cp web:/data/caddy/pki/authorities/local/root.crt .\vms-root.crt
certutil -addstore -f Root vms-root.crt                      # on each Windows kiosk/desk PC (admin shell)
# Linux kiosk: sudo cp vms-root.crt /usr/local/share/ca-certificates/vms-root.crt && sudo update-ca-certificates
```
The CA lives in the `caddy_data` volume. **Back it up**: if it is lost, every PC must trust a new root.

For a real certificate, mount it and replace `tls internal` in `Caddyfile` with `tls /certs/vms.crt /certs/vms.key`.

## 3. Kiosk PC
1. Install the scanner agent (`agent/README.md`). Set `VMS_AGENT_ALLOWED_ORIGINS=https://<VMS_SITE_ADDRESS>`.
2. Chrome in kiosk mode on `https://<VMS_SITE_ADDRESS>/?kiosk_token=<token>`, once. The token is then stored and
   removed from the URL; afterwards start Chrome on `https://<VMS_SITE_ADDRESS>/`.
3. Chrome policies, so the kiosk never shows a prompt:
   - `VideoCaptureAllowedUrls`: the site
   - local network access to `127.0.0.1` allowed for the site (the agent answers the preflight)

## 4. Legacy cutover (import the old system)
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
- The import is idempotent: rerun it with a newer dump at go-live. Changes made in the new system are kept: passwords,
  roles, check-outs.
- Delete `legacy\dump.sql` afterwards: it holds personal data.

## 5. Backups
```powershell
docker compose exec db pg_dump -U vms -Fc vms > backups\vms-%DATE%.dump
docker run --rm -v djp-vms_media:/m -v ${PWD}\backups:/b alpine tar czf /b/media-%DATE%.tgz -C /m .
```
Back up both: the database and the `media` volume (ID images and face photos), at the same time and as a pair: the
files are only reachable through their database rows. Keep them as confidential as the system itself (UU PDP): put
the Docker data and the backups on an encrypted disk (e.g. BitLocker on the host) and limit who can log in to the
server, since files on disk bypass the app's permissions.

## 6. Upgrade and rollback
- **Upgrade:**
  1. Back up (§5).
  2. Set the new `VMS_VERSION` in `.env`.
  3. `docker compose build && docker compose up -d --wait`.
  4. `migrate` brings the schema to the new head before `api` starts. The API refuses to run on an older schema.
- **Rollback:**
  1. Set the previous `VMS_VERSION`.
  2. Restore the database backup: `pg_restore --clean -d vms`.
  3. `docker compose up -d`.

  Downgrade migrations are not relied on to protect data.

Images are tagged with `VMS_VERSION`, never only `latest`.

The admin pages keep a Server-Sent Events stream open (`/api/v1/events`) for live lists. Caddy passes
`text/event-stream` through unbuffered; any other proxy in front must not buffer or time it out (the server sends a
keep-alive comment every 25 s).
