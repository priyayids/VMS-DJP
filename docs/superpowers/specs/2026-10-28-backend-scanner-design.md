# DJP VMS — Backend, scanner and legacy cutover design

Date: 2026-10-28 · Status: awaiting review

## 1. Goal

Replace the prototype in-browser store with a real backend. Connect the Plustek D600 Plus ID scanner, with offline OCR,
to the kiosk. Import the legacy production data with a tool that can be re-run for the real cutover. All of this sits
behind the kiosk and admin UI that already exist in `frontend/`.

Usage facts that drive the design come from the prod dump of 2026-10-21, last 12 months:
- 99.9% same-day walk-ins; 98% one-day visits; 96% of visits have exactly one check-in.
- Approval happens within 2 minutes in 71% of visits, and check-in follows within 1 minute in 83%. Seksi PKL, not
  Security, runs the desk.
- 32 returning visitors produce 49% of all visits; returning visitors produce 91%.
- 96% of visits go to the DC floor. The purpose "Lainnya" is chosen 57% of the time. Company names are messy free text.
  133 visitors use NIP as their ID.

## 2. Decisions

| Topic | Decision |
|---|---|
| Backend | FastAPI, Pydantic v2, SQLAlchemy 2.0, psycopg 3, Alembic, uv, Ruff, pytest |
| Database | PostgreSQL 16 |
| Deployment | Docker on a Windows Server VM: `web` (Caddy serving the built React app and proxying `/api`), `api`, `db`, and a `media` volume |
| Kiosk hardware | Scanner attached to the kiosk PC. A local **scanner agent** drives it; the browser calls the agent on `127.0.0.1` |
| Scanner driver | Pluggable driver interface. The Linux replay driver is built first; a Windows driver can be added later |
| OCR | Offline, on the server. RapidOCR (onnxruntime), confirmed by a benchmark against Tesseract on the local samples |
| Fallback | Kiosk camera photo of the ID → same OCR. Passports always use the camera |
| ID image | Every visit must have one. Only the **data side** is kept, **indefinitely** (legal requirement) |
| ID number | Plain text in the DB, masked in the UI unless the user has `visitor.view_id`; every unmasked view is audited |
| Roles | Permission matrix: permissions are fixed in code; roles and grants are data, editable by a Super Admin |
| Legacy data | Repeatable, idempotent import tool, which is also the real cutover tool, with a reconciliation report |
| TLS | Caddy `tls internal` (local CA) for local/dev. The root cert is installed on kiosk and desk PCs. The prod cert is configured later |
| Flow additions | Returning-visitor fast lane, NIP and LAINNYA ID types, company autocomplete, reject reason, one-click "Approve & Check-in" |

Out of scope: a kiosk/scanner health page in admin, a company-merge admin page, the Windows scanner driver, encryption
of NIK at rest, and automatic ID-image deletion.

## 3. Architecture

```
 KIOSK PC                                     WINDOWS SERVER VM (Docker)
 Browser (kiosk mode) ──HTTPS──────────────►  web: Caddy → React build, /api → api
   │ http://127.0.0.1:8765                    api: FastAPI + OCR
   ▼                                          db:  PostgreSQL 16
 scanner-agent (systemd) → scan.py → USB      volume: media (images)
                                               ▲ admin desk PC: browser over HTTPS
```

Repository layout (`VMS-DJP`):
- `frontend/`: the existing React app, switched from `prototype/` to the API.
- `backend/`: the FastAPI app, Alembic migrations, the import tool, and tests.
- `agent/`: the scanner agent and its drivers. The Linux driver comes from `plustekDocumentScanner`; the `ops/`
  calibration path is configurable per unit.
- `deploy/`: `server-windows/` (compose, Caddyfile, `vms.ps1` installer and runbook), `kiosk-linux/` (agent service and
  kiosk launcher installer), `dev/` (local database).

The browser coordinates the scan. The agent never talks to the backend and holds no credentials.

Browser constraints:
- The camera needs a secure context, so the site must be served over HTTPS.
- Chrome's local-network access check is pre-allowed for our site by policy on kiosk PCs.

## 4. Backend modules

| Module | Responsibility |
|---|---|
| `auth` | Staff login (argon2 + JWT access token); kiosk login with a per-device token |
| `rbac` | Permission check on **every** endpoint (server-side). Permissions: `visit.approve`, `visit.checkin`, `visit.checkout`, `visitor.edit`, `visitor.view_id`, `master.manage`, `user.manage`, `role.manage`, `report.export`, `audit.view` |
| `masters` | Floors, purposes, escort staff, device types and brands (deactivate, never delete) |
| `visitors` | Search, edit, returning-visitor lookup, company autocomplete |
| `visits` | Kiosk registration, approve/reject (with reason), approve-and-check-in, check-in/out |
| `documents` | Store images, serve them through authenticated endpoints, audit views |
| `ocr` | Pick the data side, run OCR, parse fields, validate |
| `reports` | Report queries and export; device form PDF generated on demand |
| `audit` | Append-only event log |

Seeded role defaults:
- Super Admin: all permissions.
- Seksi PKL: approve, check-in, check-out, visitor edit, export.
- Security: check-in and check-out.

Lockout guard: the system Super Admin role cannot lose `user.manage` or `role.manage`.

## 5. Data model

General rules:
- `bigint` identity primary keys. A visit is identified outside the system only by its `ticket_code`.
- `timestamptz` everywhere. Legacy naive datetimes are read as Asia/Jakarta.
- Imported rows carry a `legacy_id` with a unique index.

| Table | Columns (main) | Constraints / indexes |
|---|---|---|
| `role` | code, name, is_system | unique code |
| `role_permission` | role_id, permission_code | PK (role_id, permission_code) |
| `app_user` | username, name, password_hash, role_id, active, last_login_at | unique lower(username) |
| `kiosk_device` | name, token_hash, active, last_seen_at | |
| `company` | name, normalized_name | unique normalized_name; trigram on name |
| `visitor` | id_type (KTP/SIM/NIP/PASPOR/LAINNYA), id_number, name, phone, email, company_id, needs_review, deleted_at | partial unique (id_type, id_number) where id_number not null and deleted_at null; trigram on name |
| `visitor_document` | visitor_id, visit_request_id, kind (ID_CARD/FACE_PHOTO), source (SCANNER/CAMERA/LEGACY/MANUAL), storage_key, sha256, mime, width, height, ocr jsonb, captured_at | index (visitor_id, kind, captured_at desc) |
| `floor`, `visit_purpose`, `escort_staff`, `device_type`, `device_brand` | name, description, active, sort_order | |
| `visit_request` | ticket_code, visitor_id, company_id, purpose_id, floor_id, start_date, end_date, details, document_number, status (PENDING/APPROVED/REJECTED/CANCELLED), decided_by, decided_at, reject_reason, escort_staff_id, seksi_pkl_user_id, kiosk_id, entry_mode (SCAN/CAMERA/MANUAL) | unique ticket_code; (status, start_date); (visitor_id, created_at desc); check end_date >= start_date |
| `visit_device` | visit_request_id, type, brand, purpose | index visit_request_id |
| `attendance` | visit_request_id, checked_in_at/by, checked_out_at/by, escort_staff_id | **partial unique (visit_request_id) where checked_out_at is null**; index checked_in_at |
| `audit_event` | at, actor_user_id, actor_name, kiosk_id, action, entity_type, entity_id, detail jsonb, ip | (at desc); (entity_type, entity_id). The app DB role has INSERT/SELECT only |

Media path: `visitors/{visitor_id}/{id_card|face_photo}/{document_id}.jpg` on the `media` volume. The sha256 is stored
so tampering can be detected. Unclaimed OCR uploads go to `pending/` and are purged after 1 hour.

## 6. Kiosk scan / OCR flow

Agent API (localhost only):
- `GET /status` → `{state: connected|disconnected|busy, version}`
- `POST /scan {timeout}` → both faces as JPEG
- `POST /cancel`

The agent runs `scan.py` as a subprocess and maps its exit codes.

Flow:
1. Choose the ID type. A passport goes straight to the camera.
2. The scan screen polls `/status` every 2 s and shows a badge: ready / off ("tekan tombol 3 detik") / agent not
   running. While the scanner is connected, the screen waits on `/scan` (60 s).
3. The browser sends the faces to `POST /api/v1/kiosk/ocr {id_type, source, images[]}`. The server:
   - picks the data side and discards the other
   - runs OCR, parses, validates
   - stores the image as pending
   - returns `{fields, confidence, document_token, returning?}`
4. If the visitor is returning, the fast lane offers "Sama seperti kunjungan terakhir?" and skips to Review.
5. On submit, `document_token` attaches the image to the visitor and the visit.

| Failure | Kiosk behaviour |
|---|---|
| Exit 2 (scanner off) | Show the power-on hint; retry when the status is connected |
| Exit 3 (no card in 60 s) | Wait again |
| Exit 4 (busy) | Retry once, then offer the camera |
| Exit 5 (scan failed) | "Ambil kartu, coba lagi"; after 2 failures, suggest the camera |
| OCR finds no data side | Rescan or camera |
| Visitor types manually | A camera photo of the ID is still required (no OCR); the visit is marked `entry_mode=MANUAL` |

Parsers:
- KTP: label anchors + regex. The NIK must agree with birth date and sex.
- SIM: the 16-digit NIK under the title, plus the name.
- PASPOR: TD3 machine-readable zone with check digits.
- NIP: 18 digits + name. Generic rules until a sample card is available.
- LAINNYA: photo only.

Low-confidence fields are highlighted, and every field stays editable.

## 7. Legacy import (cutover tool)

`uv run vms-import --dump <file.sql> --media <legacy public/images>`:
- Loads the dump into a throwaway `mysql:5.7` container (tmpfs), reads it, upserts into Postgres by `legacy_id`, then
  removes the container.
- Never modifies the source data.

Mapping:
- `tbl_user` → `app_user`, with `usergroup` mapped to a role. If the legacy hashes are bcrypt they are kept and
  rehashed to argon2 on next login; otherwise users get a forced reset.
- `tbl_visitor` → `visitor`:
  - ID types are mapped, including PASSPORT→PASPOR and Others/Lainnya→LAINNYA.
  - Duplicate (type, number) groups are merged, keeping the newest details.
  - Visitors with no number are kept with `needs_review`.
- Company text is normalized (case, punctuation, `PT`/`CV` prefixes) into `company`. Merges are listed in the report.
- `tbl_visit_request` → `visit_request` + `visit_device`:
  - Legacy `New` becomes PENDING.
  - Seksi PKL names are matched to users with whitespace normalized; if there is no match, the field is null and the
    original text goes into the report.
- `tbl_visitor_check` → `attendance`, linked by ticket number.
- `tbl_user_log` → `audit_event`.
- Legacy `picture`/`ktp` images → `visitor_document` with source LEGACY, renamed to the new path, sha256 recorded.
- Legacy device-form PDFs are not imported.

Reconciliation report: per table, rows in / imported / merged / rejected, plus a CSV of every rejected row and its
reason. The test asserts that `in = imported + merged + rejected`.

## 8. Versioning and upgrades

- One product version, SemVer, in a `VERSION` file. Git tags `vX.Y.Z` and a `CHANGELOG.md`.
- `GET /api/version` → `{version, schema_revision}`. The agent reports its version in `/status`. The admin footer
  shows the version.
- Docker images are tagged with the version, never only with `latest`.
- Schema changes go only through Alembic. A one-off `migrate` service runs `alembic upgrade head` before the API
  starts. The API refuses to start if the DB revision is not the expected head.
- The API lives under `/api/v1`. A breaking change adds `/api/v2` while `/v1` keeps working until clients move. The
  kiosk checks the agent's minimum version.
- Upgrade: DB backup (`pg_dump`) → pull the new image tag → `migrate` → start. Rollback: restore the backup and the
  previous image tag. Downgrade migrations are not relied on to protect data.

## 9. Testing

- Backend:
  - pytest on a real Postgres 16 container, with transaction rollback per test.
  - Each endpoint is tested for the happy path, a missing permission, and invalid input.
  - `ruff`, a type check, and an Alembic upgrade → downgrade → upgrade check.
- OCR: parser unit tests on synthetic text, so no real PII is committed. The real-sample benchmark runs on this PC only.
- Agent: tests against a fake `scan.py` for each exit code, plus a manual hardware checklist on this PC.
- Import: run on the 2026-10-21 dump with reconciliation assertions.
- Frontend: `tsc` + build, plus a headless-Chrome end-to-end smoke test: kiosk registration → desk approve and
  check-in → check-out.
- Real ID data (dumps, scans, media) is git-ignored and never committed.

## 10. Delivery order

Each step gets its own implementation plan and review:
1. Backend foundation: compose `db`, Alembic schema, auth + RBAC, masters, visitors, visits, attendance, audit,
   versioning.
2. Legacy import tool, run on the real dump.
3. Scanner agent (Linux driver) + OCR + `/kiosk/ocr` + documents.
4. Frontend wiring:
   - kiosk: scanner status, camera, fast lane, manual-with-photo
   - admin: permission matrix, Approve & Check-in, audited ID view, version footer
5. Deployment: compose for the Windows Server VM, Caddy local CA, upgrade runbook.

## 11. Open items

- An NIP card sample is needed to harden the NIP parser.
- Legacy password hash format: checked in step 2.
- The prod TLS certificate: configured by the user later.
