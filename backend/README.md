# DJP VMS backend

FastAPI + PostgreSQL 16. Design: `../docs/superpowers/specs/2026-10-28-backend-scanner-design.md`.

## Setup (dev)
```bash
docker compose -f ../deploy/compose.dev.yml up -d --wait   # Postgres on 127.0.0.1:55432 (creates role vms_app)
cd backend && uv sync
export VMS_JWT_SECRET=$(openssl rand -hex 32)               # required, at least 32 chars
uv run alembic upgrade head                                # schema (runs as owner role `vms`)
uv run vms-admin seed                                      # default roles + permissions (idempotent)
uv run vms-admin create-user --username admin --name Administrator --role SUPER_ADMIN
uv run vms-admin create-kiosk --name "Kiosk Lobi"          # prints the kiosk token once
uv run uvicorn app.main:create_app --factory --reload
```
The API refuses to start if the database is not at the latest migration. Run `alembic upgrade head` first.

## Settings (env, prefix `VMS_`)
| Variable | Default | Notes |
|---|---|---|
| `VMS_JWT_SECRET` | none | required |
| `VMS_DATABASE_URL` | `postgresql+psycopg://vms_app:vms_app@127.0.0.1:55432/vms` | runtime role: no UPDATE/DELETE on `audit_event` |
| `VMS_MIGRATION_DATABASE_URL` | `postgresql+psycopg://vms:vms@127.0.0.1:55432/vms` | owner role, Alembic only |
| `VMS_JWT_TTL_MINUTES` | `480` | one desk shift |
| `VMS_JWT_REMEMBER_DAYS` | `30` | login lifetime when "Ingat saya" is ticked |
| `VMS_TIMEZONE` | `Asia/Jakarta` | "today" and visit dates |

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
- Parsers live in `app/ocr/parse.py` and are tested on synthetic text only.
- To measure on real scans **on this machine**: `uv run python scripts/ocr_benchmark.py KTP front.png back.png`. It
  prints booleans and timings, never card text.
- About 5 s per card (two faces) on CPU.
- The NIP parser is generic (no sample card yet), so its confidence is capped at 0.5.
- The Chinese recognition model drops the spaces between Latin words. `engine.py` puts them back from the gaps in the
  line image (`_respace`).
- Passports: the MRZ gives name, number, birth date, sex and nationality. `tests/ocr/conftest.py::render_passport`
  draws a synthetic SPECIMEN data page with a valid MRZ for an end-to-end OCR test (no real passport needed).

## Returning visitors
- KTP and SIM are one identity: a SIM renewed since 2024 carries the holder's NIK, so `find_visitor` matches either
  card type on the number. Other ID types match only their own type.
- When the scanned number reads cleanly and exists, `/kiosk/ocr` returns the stored name, phone, email, company, last
  visit and latest face photo **unmasked** (owner's decision, 2026-10-28). Every lookup is audited.
- A face photo kept on the kiosk is not uploaded again; the visit falls back to the visitor's latest photo.

## Live updates (admin)
`GET /api/v1/events` is a Server-Sent Events stream for signed-in staff. Statement-level triggers on `visit_request`
and `attendance` (migration 0004) `pg_notify('vms_changes', <table>)` on commit; the stream forwards only the table
names, and the admin lists reload through the normal API. Each open admin tab holds one database connection.

## Images
ID images and face photos are files under `VMS_MEDIA_DIR` (`visitors/<id>/id_card|face_photo/<doc>.jpg`, a Docker
volume in production). The database keeps only the metadata (owner, visit, kind, sha256, OCR). Images are served only
through the API, with a permission check and an audit row. Back up the database and the media volume together.

## Test and check
```bash
uv run pytest            # needs the dev Postgres; creates and uses database vms_test
uv run ruff check . && uv run ruff format --check . && uv run pyright app
```

## Schema changes
Only through Alembic: `uv run alembic revision -m "..." --autogenerate`, then **review the file**. Autogenerate
once turned `func.lower("username")` into an index on a constant. Bump `VERSION` and `CHANGELOG.md`.

## API
Everything is under `/api/v1`, except `GET /api/version` (`{version, schema_revision}`). Errors are
`{"detail": "<code>"}`. OpenAPI docs: `/docs`.
