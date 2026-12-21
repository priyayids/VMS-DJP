# Deployment

| Folder | For | Start with |
|---|---|---|
| [`server-windows/`](server-windows/README.md) | The server: Windows Server, native services (database, API, web) | `install.cmd` |
| [`kiosk-linux/`](kiosk-linux/README.md) | Each kiosk PC: Debian/Ubuntu (scanner agent, kiosk browser) | `sudo ./install.sh` |
| [`kiosk-windows/`](kiosk-windows/README.md) | A kiosk PC on Windows 10/11 (scanner agent over the official driver) | `install.cmd` |
| [`offline/`](OFFLINE.md) | The offline bundle for sites without internet, and the deploy plan | `deploy/OFFLINE.md` |
| [`legacy/`](legacy/README.md) | Moving the old system's data to the new server (once, on an office Linux PC) | `migrate.sh` |
| `dev/` | Developer machines only: local PostgreSQL | `docker compose -f deploy/dev/compose.yml up -d --wait` |

Order for a new site (no internet on site: build the bundle first, `OFFLINE.md`):
1. Install the server.
2. Create one kiosk token per kiosk on the server.
3. Install each kiosk.

```
 Kiosk PC (Ubuntu)                          Server (Windows services)
 ┌───────────────────────────────┐   HTTPS   ┌──────────────────────────────────┐
 │ Chrome kiosk ─────────────────┼──────────▶│ web (Caddy) ─▶ api ─▶ db         │
 │   │ http://127.0.0.1:8765     │           │ nightly backup ─▶ D:\VMS-Backups │
 │   ▼                           │           └──────────────────────────────────┘
 │ vms-agent ─USB─▶ D600 scanner │
 └───────────────────────────────┘
```

## Integration API through the proxy
Caddy forwards all of `/api/*`, so other systems reach the integration API (`/api/integration/v1`) and its docs
(`/api/integration/docs`) on the same address as the admin. Create their keys in the admin (Pengguna & Role → Access
Keys), ideally limited to their server's IP. To hide the docs page in production, set `VMS_INTEGRATION_DOCS=false` in
the server's `.env` and restart. Contract: `../docs/integration-api.md`.

## Demo instance (shared Linux host behind nginx)
`deploy/demo/` layers on the production compose file: plain-HTTP Caddy on `127.0.0.1:8096`, the host's nginx holds the
certificate (`deploy/demo/nginx.conf`). Live at `https://demo-vms.app-cube.tech` (`/srv/demo-vms` on the app-cube VPS).
The host is shared with other services: never build there and never touch other nginx sites. `/srv/demo-vms` holds
only `deploy/` and `.env` (`POSTGRES_PASSWORD`, `VMS_APP_DB_PASSWORD`, `VMS_JWT_SECRET`,
`HTTP_PORT=127.0.0.1:8096`, `HTTPS_PORT=127.0.0.1:8097`, `VMS_VERSION=demo`).

### Releasing a new version to the demo
On the build machine, from the repo root, after every test has passed and the release is committed:
```bash
docker build -f deploy/server-windows/api.Dockerfile -t djp-vms-api:demo .
docker build -f deploy/server-windows/web.Dockerfile -t djp-vms-web:demo \
  --build-arg VITE_DEMO_LOGIN="<demo user>:<demo password>" .          # login placeholders, demo only
ssh root@<host> 'docker tag djp-vms-api:demo djp-vms-api:demo-<old version> &&
                 docker tag djp-vms-web:demo djp-vms-web:demo-<old version>'   # rollback copies, before loading
docker save djp-vms-api:demo djp-vms-web:demo | gzip -1 | ssh root@<host> 'gunzip | docker load'   # ~0.5 GB compressed, ~10 min
git archive HEAD deploy | ssh root@<host> 'tar -x -C /srv/demo-vms'   # committed files only, never local ones
```
On the host, from `/srv/demo-vms`:
```bash
C="docker compose -p demo-vms --env-file .env -f deploy/server-windows/compose.yml -f deploy/demo/compose.yml"
$C exec -T db pg_dump -U vms -d vms -Fc > /root/demo-vms-backup-$(date +%F-%H%M)-before-<new version>.dump
$C up -d --wait --no-build          # the migrate service runs `alembic upgrade head`, then api and web restart
curl -s http://127.0.0.1:8096/api/version                                           # new version and revision
```
Then check:
- From outside: `https://demo-vms.app-cube.tech/api/version`, the admin login, the kiosk (enrol a temporary kiosk
  token from Access Keys, then delete it), `/api/integration/docs`, and an API call with a temporary API key.
- On the host: `sh /root/demo-vms-hostcheck.sh` and compare with `/root/demo-vms-hostcheck.after`. Every other site on
  the host must answer as before.

Cloudflare in front of the demo rejects some scripted clients (Python's default user agent gets 403); use curl or a
browser for checks. To roll back: `docker tag djp-vms-api:demo-<old version> djp-vms-api:demo` (and web), restore
the dump with `pg_restore --clean -U vms -d vms`, then `up -d --wait --no-build` with the previous `deploy/` folder.

Deploy log:
- 2026-11-13: first deploy, 0.3.0 at schema 0005.
- 2026-11-15: 0.4.0 at schema 0013. Rollback copies: images `demo-0.3.0`, dump
  `/root/demo-vms-backup-2026-11-15-1314-before-0.4.0.dump`, old files `/root/demo-vms-deploy-before-0.4.0/`.

### Fresh demo data
```bash
DEMO_PASSWORD=<10+ chars> [DEMO_DAYS=180] sh deploy/demo/reseed.sh   # wipes the demo DB; "today" = now
```
The data is invented (`backend/app/demo.py`); `seed-demo` refuses a database with visitors. Reseeding keeps the
`id_type` lookup rows (created by migrations only) and prints a new staff password and kiosk token.
