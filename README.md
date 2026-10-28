# DJP VMS — Visitor Management System

Visitor management for the DJP data center: a touch kiosk with an ID-card scanner, plus a desk/admin web app.

| Part | What | Docs |
|---|---|---|
| `frontend/` | React + Vite: kiosk (`/`) and admin (`/admin`) | below |
| `backend/` | FastAPI + PostgreSQL 16: API, OCR, legacy import | `backend/README.md` |
| `agent/` | Scanner agent on each kiosk PC (Plustek D600 Plus) | `agent/README.md` |
| `deploy/` | Docker Compose files | `deploy/` |
| `docs/superpowers/` | Design spec and implementation plans | |

## Run everything locally (dev)
```bash
docker compose -f deploy/compose.dev.yml up -d --wait            # Postgres
cd backend && uv sync && export VMS_JWT_SECRET=$(openssl rand -hex 32)
uv run alembic upgrade head && uv run vms-admin seed
uv run vms-admin create-user --username admin --name Administrator --role SUPER_ADMIN
uv run vms-admin create-kiosk --name "Kiosk Lobi"                 # prints the kiosk token once
uv run uvicorn app.main:create_app --factory --port 8000 &
cd ../agent && uv sync && VMS_AGENT_ALLOWED_ORIGINS=http://localhost:5173 uv run vms-agent &
cd ../frontend && npm install && npm run dev                       # http://localhost:5173 (proxies /api)
```
- **Enrol a kiosk once:** open `http://<host>/?kiosk_token=<token>`. The token is stored in the browser and removed
  from the address bar.
- **Admin:** `http://<host>/admin`.
- The kiosk calls the agent at `VITE_AGENT_URL` (default `http://127.0.0.1:8765`).

## Tests
- Backend: `cd backend && uv run pytest`
- Agent: `cd agent && uv run pytest`
- Frontend: `cd frontend && npm run build` (type check + build)
- End-to-end (synthetic data, its own database `vms_e2e`):
  `cd backend && uv run --with playwright python ../scripts/e2e_smoke.py`. Needs `npm run build` first and, once,
  `uv run --with playwright playwright install chromium`.
