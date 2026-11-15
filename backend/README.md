# DJP VMS backend

FastAPI + PostgreSQL 16. Design: `../docs/superpowers/specs/2026-10-28-backend-scanner-design.md`.

## Setup (dev)
```bash
docker compose -f ../deploy/dev/compose.yml up -d --wait   # Postgres on 127.0.0.1:55432 (creates role vms_app)
cd backend && uv sync
export VMS_JWT_SECRET=$(openssl rand -hex 32)               # required, at least 32 chars
uv run alembic upgrade head                                # schema (runs as owner role `vms`)
uv run vms-admin seed                                      # default roles + permissions (idempotent)
uv run vms-admin create-user --username admin --name Administrator --role SUPER_ADMIN
uv run vms-admin create-kiosk --name "Kiosk Lobi"          # prints the kiosk token once (also: admin → Access Keys)
uv run uvicorn app.main:create_app --factory --reload
```
The API refuses to start if the database is not at the latest migration. Run `alembic upgrade head` first.

## Settings (env, prefix `VMS_`)
| Variable | Default | Notes |
|---|---|---|
| `VMS_JWT_SECRET` | none | required |
| `VMS_DATABASE_URL` | `postgresql+psycopg://vms_app:vms_app@127.0.0.1:55432/vms` | runtime role: no UPDATE/DELETE on `audit_event` |
| `VMS_MIGRATION_DATABASE_URL` | `postgresql+psycopg://vms:vms@127.0.0.1:55432/vms` | owner role, Alembic only |
| `VMS_JWT_TTL_MINUTES` | `240` | staff session; the admin logs out and shows a notice when it ends |
| `VMS_JWT_REMEMBER_DAYS` | `30` | login lifetime when "Ingat saya" is ticked |
| `VMS_TIMEZONE` | `Asia/Jakarta` | "today" and visit dates |
| `VMS_INTEGRATION_DOCS` | `true` | serve `/api/integration/docs` (reachable through the proxy); `false` hides it |
| `VMS_MAX_BODY_BYTES` | `8388608` | request bodies above this get 413 before they are read |

## Legacy import (cutover tool)
```bash
uv run vms-import --dump backup_djp_YYYY_MM_DD.sql --media <legacy>/public/images/visitor [--dry-run]
```
- Loads the dump into a throwaway `mysql:5.7` container (tmpfs, removed afterwards). Use `--mysql-url` to read an
  existing server instead.
- Runs everything in one transaction. The import refuses to commit unless every source row is accounted for:
  imported, merged, archived or rejected.
- Safe to rerun: rows are upserted by `legacy_id`, audit rows are insert-only, and images are deduplicated by sha256.
- The report goes to `media/import-reports/<timestamp>/`:
  - `summary.md`
  - `rows.csv` (legacy ids and reasons only)
  - `company_merges.csv`
- Legacy entry rows that can't link to a visit (the 2018–2020 system, orphan tickets) are kept in
  `legacy_attendance_archive`.
- Legacy bcrypt passwords keep working and are upgraded to argon2 on first login.

## OCR
- Engine: RapidOCR (PaddleOCR models on onnxruntime, shipped inside the wheel). It runs offline on the server; card
  images never leave it.
- Parsers live in `app/ocr/parse.py`, one template per public card format (`KTP-el`, `SIM-2024`, `SIM-legacy`,
  `NIP`, `PASPOR-TD3`). Which field each reads, from where, and how it is checked: `../docs/ocr-card-templates.md`.
  Tested on synthetic text only.
- To measure on real scans **on this machine**: `uv run python scripts/ocr_benchmark.py KTP front.png back.png`. It
  prints booleans and timings, never card text.
- About 5 s per card (two faces) on CPU.
- The NIP is checked against its own structure (birth date, CPNS start, sex digit); the name next to it is a guess
  (no sample card yet), so it stays highlighted.
- The Chinese recognition model drops the spaces between Latin words. `engine.py` puts them back from the gaps in the
  line image (`_respace`).
- Passports: the MRZ gives name, number, birth date, sex and nationality. `tests/ocr/conftest.py::render_passport`
  draws a synthetic SPECIMEN data page with a valid MRZ for an end-to-end OCR test (no real passport needed).

## Identity types
`id_type` is a table (migration 0012): `id`, `name`, sort order and an internal `code` (`KTP`, `SIM`, `NIP`, `PASPOR`,
`LAINNYA`). The code drives the number rules (`app/visitors/validation.py`) and card reading; it is never sent by the
API, except to the kiosk in `/kiosk/options` (its texts and scanner choice are keyed by it). Every request and response
uses `id_type_id`; responses add `id_type_name`. Clients build the ID-number field from the type's rule data
(`format`, `min_length`, `max_length`, `charset`): admin `GET /api/v1/id-types`, integration `GET /options`. Rows are
created by the migration only; there is no admin screen, because a new type needs its own rule and card reader.

## Returning visitors
- KTP and SIM are one identity: a SIM renewed since 2024 carries the holder's NIK, so `find_visitor` matches either
  card type on the number. Other ID types match only their own type.
- When the scanned number reads cleanly and exists, `/kiosk/ocr` returns the stored name, phone, email, company, last
  visit and latest face photo **unmasked** (owner's decision, 2026-10-28). Every lookup is audited.
- A face photo kept on the kiosk is not uploaded again; the visit falls back to the visitor's latest photo.

## Visitors flagged for review
`visitor.needs_review` marks a record a person must check. Two causes:
- The ID number breaks its format (`app/visitors/validation.py` `_ID_RULES`): mostly legacy imports (KTP numbers
  of 18 digits, which look like a NIP, or empty / wrong-length numbers).
- The kiosk received a different name for a known ID number.

`VisitorOut.review` explains the flag as `{field: "id_number" | "name", problem, expected}`; `expected` comes from
`ID_FORMAT`, the plain-language version of the rules. A staff edit clears the flag unless the number still breaks
its rule.

## Audit log
`audit_event` is insert-only for the runtime role. Every row records the caller's IP address (`ip`) and who acted:
a staff account, a kiosk, or an integration API key (`api_key_id`). `GET /api/v1/audit` adds `entity_name` per row (visitor, user,
role, or the visitor of a visit; one query per type on the page), so the admin log reads as sentences. Details hold
field names, never values.

## Live updates (admin)
`GET /api/v1/events` is a Server-Sent Events stream for signed-in staff. Statement-level triggers on `visit_request`
and `attendance` (migration 0004) `pg_notify('vms_changes', <table>)` on commit; the stream forwards only the table
names, and the admin lists reload through the normal API. Each open admin tab holds one database connection.

## Images
ID images and face photos are files under `VMS_MEDIA_DIR` (`visitors/<id>/id_card|face_photo/<doc>.jpg`, a Docker
volume in production). The database keeps only the metadata (owner, visit, kind, source, sha256, OCR). Images are
served only through the API, with a permission check and an audit row. Back up the database and the media volume
together.

Every incoming image (kiosk scan or camera, Daftarkan Tamu, integration upload) goes through
`app/documents/storage.py`: size limit first (413), then it must open as an image (422 for PDFs, broken files and
decompression bombs), then it is re-encoded as a fresh JPEG, which drops EXIF/GPS and anything hidden in the file.
Transparent images are laid on white.

Temporary images (kiosk scans never registered, integration uploads never used) live under `pending/` for an hour.
`app/documents/cleanup.py` removes expired ones every 15 minutes, rows and files; with several API workers a
Postgres advisory lock lets only one of them clean per run.

## Integration API
`/api/integration/v1` for other systems (the building-floor VMS); contract and examples in
`../docs/integration-api.md`. Code: `app/integration/` (router, `responses.py` envelope, `keys.py` admin endpoints,
models `api_key` and `api_upload`).
- Auth: `X-Api-Key`, hashed in `api_key`, optionally limited to IPs / CIDR ranges. Kiosk tokens and API keys never
  open each other's endpoints.
- Every integration answer, success or error, is the envelope `success`, `code`, `message`, `data` / `error`,
  `timestamp`, `request_id` (exception handlers wrap only `/api/integration/*`; the admin and kiosk API keep
  FastAPI's `{"detail": ...}`, which our frontend reads).
- Images arrive through `POST /uploads` (multipart) as single-use ids that `POST /visits` references.
- Own OpenAPI document and Swagger page at `/api/integration/openapi.json` and `/api/integration/docs`; the
  internal `/docs` leaves these routes out.

## Access keys and rate limits
- Kiosk tokens and API keys: admin **Pengguna & Role → Access Keys** (`user.manage`), or the CLI
  (`create-kiosk`, `create-api-key`). Only a sha256 of a token is stored; it is shown once. Deleting clears
  `active` (refused at once, history kept).
- Limits are counters in the `rate_limit` table (`app/core/ratelimit.py`), shared by every worker: failed logins
  (5 per username + IP and 30 per IP per 15 minutes), ID-number lookups (30 per minute per kiosk / staff / key), and
  per API key 60 requests per minute, 1,000 uploads and 500 visits per day. The client IP comes from uvicorn's
  `--proxy-headers` behind Caddy.

## Test and check
```bash
uv run pytest            # needs the dev Postgres; creates and uses database vms_test
uv run ruff check . && uv run ruff format --check . && uv run pyright app
```

## Schema changes
Only through Alembic: `uv run alembic revision -m "..." --autogenerate`, then **review the file**. Autogenerate
once turned `func.lower("username")` into an index on a constant. Bump `VERSION` and `CHANGELOG.md`.

## API
Everything is under `/api/v1`, except `GET /api/version` (`{version, schema_revision}`) and the integration API
(`/api/integration/v1`, above). Errors are `{"detail": "<code>"}`. OpenAPI docs: `/docs` and `/redoc` (internal: not
proxied by Caddy).
