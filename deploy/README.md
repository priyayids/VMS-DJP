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
