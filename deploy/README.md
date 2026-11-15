# Deployment

| Folder | For | Start with |
|---|---|---|
| [`server-windows/`](server-windows/README.md) | The server: Windows Server + Docker (database, API, web) | `install.cmd` |
| [`kiosk-linux/`](kiosk-linux/README.md) | Each kiosk PC: Debian/Ubuntu (scanner agent, kiosk browser) | `sudo ./install.sh` |
| `dev/` | Developer machines only: local PostgreSQL | `docker compose -f deploy/dev/compose.yml up -d --wait` |

Order for a new site:
1. Install the server.
2. Create one kiosk token per kiosk on the server.
3. Install each kiosk.

```
 Kiosk PC (Ubuntu)                          Server (Windows + Docker)
 ┌───────────────────────────────┐   HTTPS   ┌──────────────────────────────────┐
 │ Chrome kiosk ─────────────────┼──────────▶│ web (Caddy) ─▶ api ─▶ db         │
 │   │ http://127.0.0.1:8765     │           │ monthly backup ─▶ C:\VMS-Backups │
 │   ▼                           │           └──────────────────────────────────┘
 │ vms-agent ─USB─▶ D600 scanner │
 └───────────────────────────────┘
```

## Integration API through the proxy
Caddy forwards all of `/api/*`, so other systems reach the integration API (`/api/integration/v1`) and its docs
(`/api/integration/docs`) on the same address as the admin. Create their keys in the admin (Pengguna & Role → Access
Keys), ideally limited to their server's IP. To hide the docs page in production, set `VMS_INTEGRATION_DOCS=false` for
the API. Contract: `../docs/integration-api.md`.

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
docker save djp-vms-api:demo djp-vms-web:demo | gzip | ssh root@<host> 'gunzip | docker load'
git archive HEAD deploy | ssh root@<host> 'tar -x -C /srv/demo-vms'   # committed files only, never local ones
```
On the host, from `/srv/demo-vms`:
```bash
C="docker compose -p demo-vms --env-file .env -f deploy/server-windows/compose.yml -f deploy/demo/compose.yml"
$C exec -T db pg_dump -U vms -d vms -Fc > ~/demo-vms-backup-$(date +%F-%H%M).dump   # before any migration
$C up -d --wait --no-build          # the migrate service runs `alembic upgrade head`, then api and web restart
curl -s http://127.0.0.1:8096/api/version                                           # new version and revision
```
Then check from outside: `https://demo-vms.app-cube.tech/api/version`, the admin login, the kiosk, and
`/api/integration/docs`. To roll back: load the previous images (tag them before replacing) and restore the dump
with `pg_restore --clean`.

### Fresh demo data
```bash
DEMO_PASSWORD=<10+ chars> [DEMO_DAYS=180] sh deploy/demo/reseed.sh   # wipes the demo DB; "today" = now
```
The data is invented (`backend/app/demo.py`); `seed-demo` refuses a database with visitors. Reseeding keeps the
`id_type` lookup rows (created by migrations only) and prints a new staff password and kiosk token.
