# DJP VMS — Visitor Management System

Visitor management for the DJP data center: a touch kiosk with an ID-card scanner, plus a desk/admin web app.

| Part | What | Docs |
|---|---|---|
| `frontend/` | React + Vite: kiosk (`/`) and admin (`/admin`) | below |
| `backend/` | FastAPI + PostgreSQL 16: API, OCR, legacy import | `backend/README.md` |
| `agent/` | Scanner agent on each kiosk PC (Plustek D600 Plus) | `agent/README.md` |
| `deploy/` | Server (Windows, native) and kiosk (Ubuntu, Windows) installers | `deploy/README.md` |
| `docs/` | Project status and next steps; integration API guide; design spec, plans and review ledgers | `docs/STATUS.md` |

**Where things stand and what is next:** `docs/STATUS.md`. **For other systems registering visitors (the
building-floor VMS):** `docs/integration-api.md`. **Monthly maintenance and security reports:** `docs/operations.md`.

## Branches
`main` is released code and changes only through a pull request. `staging` and `dev` are reserved for site testing
and day-to-day work.

## Run everything locally (dev)
```bash
docker compose -f deploy/dev/compose.yml up -d --wait            # Postgres
cd backend && uv sync && export VMS_JWT_SECRET=$(openssl rand -hex 32)
uv run alembic upgrade head && uv run vms-admin seed
uv run vms-admin create-user --username admin --name Administrator --role SUPER_ADMIN
uv run vms-admin create-kiosk --name "Kiosk Lobi"                 # prints the kiosk token once (or admin → Access Keys)
uv run uvicorn app.main:create_app --factory --port 8000 &
cd ../agent && uv sync && VMS_AGENT_ALLOWED_ORIGINS=http://localhost:5173 uv run vms-agent &
cd ../frontend && npm install && npm run dev                       # http://localhost:5173 (proxies /api)
```
- **Enrol a kiosk once:** open `http://<host>/?kiosk_token=<token>`. The token is stored in the browser and removed
  from the address bar.
- **Admin:** `http://<host>/admin`. Kiosk tokens and integration API keys: Pengguna & Role → Access Keys.
- **Integration API docs:** `http://<host>/api/integration/docs`.
- The kiosk calls the agent at `VITE_AGENT_URL` (default `http://127.0.0.1:8765`).

## Admin UI rules
- Table cells only through `frontend/src/admin/cells.tsx` (`TextCell`, `EntityCell`, `StatusCell`, `EventCell`,
  `DateCell`, `NumberCell`, `EmptyCell`); number and date columns are right-aligned.
- Every code shown to people (activity, status, role) goes through `frontend/src/admin/labels.ts`; unknown codes fall
  back to title case and warn in development. Identity-type names and rules come from the server (`id_type_name`,
  `GET /api/v1/id-types`), never from a frontend list.
- Names and companies are re-cased for display only (`frontend/src/admin/format.ts`); stored values never change.
- Colour on values: five tokens in `admin.css` (`neutral`, `success`, `warning`, `danger`, `info`), one `Badge`.
  Settled states get a dot, states that need action get a badge.
- Admin class names must not reuse kiosk names from `styles.css` (e.g. `.muted` is the kiosk's 24px text).
- Account-menu concept for a top bar: `mockup/admin-account-topbar.html` (the app keeps it in the sidebar).

## Tests
- Backend: `cd backend && uv run pytest`
- Agent: `cd agent && uv run pytest`
- Frontend: `cd frontend && npm run build` (type check + build)
- End-to-end (synthetic data, its own database `vms_e2e`):
  `cd backend && uv run --with playwright python ../scripts/e2e_smoke.py`. Needs `npm run build` first and, once,
  `uv run --with playwright playwright install chromium`.
- Every admin flow end to end (all pages, three roles, database `vms_e2e_admin`):
  `cd backend && uv run --with playwright python ../scripts/e2e_admin.py`. Same requirements as the smoke test.
