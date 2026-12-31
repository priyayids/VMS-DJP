# Changelog

## Unreleased
### Fixed
- Daftarkan Tamu: a returning guest's stored ID card photo is filled in with their details (the server already sent
  it; the page only used the face photo).
- `vms.ps1 backup`: a second backup in the same minute no longer reuses the first one's folder (its clean-up could
  delete the first backup).
- Legacy import reports are written as UTF-8 (Windows' default encoding crashed on some company names).

### Added
- Old VMS cutover in the 2026-12-31 server update: `collect-old.cmd` on the old server, the old tables converted to
  a PostgreSQL schema, `vms-import --source-schema --clear-transactions`; accounts and masters made on the new
  server are kept.
- Site tools in `deploy/update-2026-12-31/`: take over the old server's IP (`change-ip.cmd`), web-only updates,
  building `/etc/hosts` fix, Kartu Visitor visit check, desk PC hosts + CA install, kiosk installer from `url.txt`.

## 0.4.0 — 2026-11-15
### Added
- **Integration API** for other systems (the building-floor VMS), `/api/integration/v1`, behind an API key
  (`X-Api-Key`): `GET /options` (identity types with their rules, visit purposes, floors), `POST /uploads` (one image
  as a file → a short single-use `upload_id`, valid 1 hour, for the key that uploaded it), `POST /visitors/lookup`
  (a returning visitor by ID number, audited) and `POST /visits` (registers a visit as PENDING; images referenced by
  upload id). Every answer uses one envelope: `success`, `code`, `message`, `data` or `error {type, details}`,
  `timestamp`, `request_id` (also the `X-Request-ID` header, kept when the caller sends one). Own Swagger docs at
  `/api/integration/docs` with editable sample bodies; switch them off with `VMS_INTEGRATION_DOCS=false`. Guide for
  the vendor: `docs/integration-api.md`.
- **Daftarkan Tamu**: an employee registers their guest from the admin on one screen (ID card and face photo from
  files, optional devices with pendamping and Seksi PERKASA); still PENDING for Seksi PERKASA. Permission
  `visit.invite`; Persetujuan shows "Didaftarkan oleh <name>".
- **Access Keys** (Pengguna & Role): kiosk tokens and API keys created in the admin (shown once; kiosk tokens with a
  ready setup link), renamed and deleted. Deleting removes access at once and keeps the history. API keys can be
  limited to IP addresses / ranges. CLI: `vms-admin create-api-key --name ...`.
- **Rate limits**, kept in PostgreSQL (shared by all API workers, no Redis): 5 failed logins per username + IP and 30
  per IP per 15 minutes (`429 too_many_attempts`); 30 ID-number lookups per minute per kiosk / staff account / API key;
  per API key 60 requests per minute, 1,000 uploads and 500 visits per day.
- **Scheduled cleanup** every 15 minutes of temporary images (kiosk scans never registered, integration uploads never
  used) after their hour: rows and files.
- Every audit row records the caller's IP address.
- Admin:
  - Users and Master Data items can be deleted (soft delete: hidden everywhere, kept in reports and history).
  - Server-side paging on every table (10 / 25 / 50 per page, numbered pages) and a "No." column.
  - Persetujuan: Perangkat column with the device-form PDF; Tiket and Didaftarkan hidden by default with a column
    picker.
  - Pengunjung: "Detail" on each visit in the history opens it in place.
  - Laporan: one row per check-in ("Masuk ke-"), the legacy report's default columns, an Instansi column, and the
    Excel file holds exactly the visible columns in the same order.
  - Kunjungan Hari Ini: "Check-in ulang" for a same-day re-entry.
- Kiosk:
  - Length limits and cleaning on every field (phone `+62` → `0`, ID number by type), the same rules as the server.
  - Keperluan as a dropdown ("Lainnya" always last); device type and brand with suggestions.
  - Pendamping picked from visitor data (masked ID, search by name or full NIK); Seksi PERKASA from Master Data.
  - A typed ID number fills a returning visitor's details like a scanned card, with "Bukan saya — kosongkan".
  - Crash screen that restarts itself; "Ganti kamera" when the PC has more than one camera.
  - Ticket page: thank-you and the ticket number only, back to the start after 10 s.
- `scripts/e2e_admin.py` covers Daftarkan Tamu and Access Keys; dependency `python-multipart` (file uploads).
### Changed
- **Identity types are a table** (`id_type`, migration 0012). Every request and response uses `id_type_id` (plus
  `id_type_name` for display); the type code stays inside the backend, except in the kiosk's own `/kiosk/options`.
  Clients get each type's rules as data (`format`, `min_length`, `max_length`, `charset`, admin: `GET /id-types`).
- Integration keys live in their own `api_key` table; visits and audit rows they create point to it (`api_key_id`).
- "Seksi PKL" is "Seksi PERKASA" everywhere (migration 0007); the Master Data list "Staf pendamping" is the
  Seksi PERKASA list.
- Device form PDF: long values wrap inside their cell, row numbers never break, a long table continues on a new page
  under a repeated heading.
- Shorter page subtitles; the account menu no longer shows the session line.
- The internal `/docs` no longer lists the integration endpoints; all docs pages carry the DJP icon.
- Indexes on the foreign keys used by reports and visitor history.
### Fixed
- A transparent PNG (ID card or photo) could be stored as a black block: transparent images are laid on white.
- An API key's "last used" time was not saved after `GET /options`.
- Demo `reseed.sh` keeps the `id_type` lookup rows.
### Migrations
`0006` live-username uniqueness · `0007` Seksi PERKASA · `0008` pendamping from visitor data · `0009` employee
registration · `0010` integration entry mode · `0011` rate limits · `0012` identity-type table, `api_key` table,
foreign-key indexes · `0013` integration uploads. `0012` rewrites every visitor row: run it in a quiet moment.

### Earlier in this cycle (2026-10-28 to 2026-11-13)
#### Added
- Demo instance: `vms-admin seed-demo [--days 180]` (invented staff, masters, kiosk and visit history; refuses a database with
  visitors), `deploy/demo/` (compose override, HTTP Caddyfile, nginx vhost, `reseed.sh`).
- Show/hide button on every admin password field (login, change password, new user, password reset).
- Staff sessions last 4 hours (`VMS_JWT_TTL_MINUTES=240`, was 8). When a session ends, the admin returns to the login
  page with "Sesi Anda telah berakhir", whether the page sat idle or was reloaded. "Ingat saya" still keeps 30 days.
- Server-down screens. Admin: "Server tidak dapat dihubungi" over the open page (typed input kept) or as a full page on
  load; it keeps the session and reconnects by itself every 5 s. Kiosk: a branded "Layanan sedang tidak tersedia"
  screen that also blocks the screensaver, so no visitor starts a form that can't be sent. Proxy 502/503/504 now
  reads as "no connection" everywhere instead of `http_502`.
- Admin lists (Dashboard, Persetujuan, Kunjungan) update live through Server-Sent Events (`/api/v1/events`), fed by
  PostgreSQL triggers (migration 0004).
- Report export as Excel (`/reports/visits.xlsx`, openpyxl) instead of CSV.
- "Ingat saya" on the admin login: a 30-day login kept across browser restarts (`VMS_JWT_REMEMBER_DAYS`).
- Returning visitors: KTP and SIM match by NIK; the form and the face photo are prefilled from the record (retake
  possible).
- Kiosk: new ID-type list with card pictures and "scanned / photographed" tags; scan screen with an animated drawing
  of the Plustek D600 (card into the left slot) and three steps; `*` on required fields.
- Synthetic passport specimen for an end-to-end OCR test.
- Staff profile: own photo (upload, replace, remove; migration 0005 `app_user.photo_key`), password change, last
  login; opened from the account menu at the foot of the sidebar.
- OCR: one template per card format (`KTP-el`, `SIM-2024`, `SIM-legacy`, `NIP`, `PASPOR-TD3`), documented in
  `docs/ocr-card-templates.md`; the NIP is checked against its own structure.
- Visitors flagged "Perlu ditinjau" now say why: `VisitorOut.review` = `{field, problem, expected}` (e.g. "KTP with
  18 digits: probably a NIP; expected NIK 16 digits", or "a different name was typed at the kiosk for this number").
- Audit log rows carry `entity_name` (visitor, user or role name), so the log reads as sentences instead of ids.
- Admin: shared table cells (`admin/cells.tsx`), one label map for every code shown (`admin/labels.ts`), display-only
  name and company casing (`admin/format.ts`), five semantic colour tokens and one badge.
- Report: column picker for the export columns the table hides (ticket, end date, ID number, floor, escort, devices);
  a success / failure dialog after "Export to Excel".
- Visitor face photos open full size on click (Pengunjung, Pendaftaran, Kunjungan Hari Ini); the desk lookup panel
  now shows the face.
- Deployment per target (`deploy/README.md`):
  - `deploy/server-windows/vms.ps1`: one-script install on Windows Server + Docker (generated secrets, admin user,
    kiosk token), start/stop/status/logs, Task Scheduler start task and monthly backup (database, media, local CA,
    checksums, 12 kept), restore with a pre-restore backup, `add-kiosk`, `uninstall`; `install.cmd`, `start.cmd`,
    `stop.cmd` for double-click use.
  - `deploy/kiosk-linux/install.sh`: Debian/Ubuntu kiosk setup: scanner agent as the `vms-agent` systemd service,
    server discovery on the LAN, CA trust with fingerprint check, Chrome policies, launcher `open-kiosk.sh` with a
    desktop icon and autostart.
  - Caddy serves the local CA root at `/vms-root.crt`; the API container has a healthcheck.
- `scripts/e2e_admin.py`: end-to-end test of every admin flow (all pages, Super Admin / Seksi PKL / Security / a
  custom role).
#### Changed
- Name "Visitor Management System" (was "Buku Tamu Digital"); kiosk start screen asks for "kartu identitas:
  KTP / SIM / Paspor"; menu "Pengguna & Role".
- Device form PDF follows the legacy "FORM MEMBAWA BARANG MASUK DATA CENTER" layout (letterhead, 5-row table,
  DISETUJUI / DITOLAK stamps); more than 5 devices are kept, not cut. The full NIK is printed only for staff with
  `visitor.view_id` (audited).
- Returning-visitor contact details are no longer masked on the kiosk (the masked "keep my contact" path is removed).
- QR code removed: the kiosk ticket shows only the ticket number; the desk looks tickets up by typing (camera QR
  scanner and the `qrcode` / `jsqr` packages are gone).
- Kiosk ticket screen uses the standard form shell (header, completed step bar, cards, footer) with three numbered
  next steps; no check-mark animation.
- Admin look: status as a dot (settled) or a soft badge (needs action), activity as icon + label (sensitive actions
  in the warning colour), no initials avatars in lists, sentence-case table headers, dates as `29 Okt 2026, 09:08`.
- Dashboard: one row of figures (only a waiting approval is coloured), flat 7-day chart with a total; title
  "Dashboard".
- Account menu redesigned (frameless row, photo or neutral icon, role and session in the menu); the app version is
  no longer shown in the sidebar.
- Log Aktivitas: plain Indonesian sentences with names; the Keterangan column wraps instead of being cut.
- Kunjungan Hari Ini: ticket field at the standard input size.
- `deploy/` reorganised into `server-windows/`, `kiosk-linux/` and `dev/` (dev compose: `deploy/dev/compose.yml`).
- `.gitattributes`: LF for shell scripts, Caddyfile and Dockerfiles, CRLF for `.ps1`/`.cmd`.
#### Fixed
- OCR glued words together ("BUDISANTOSO"): spaces are restored from the line image.
- Passport MRZ: line 1 found even without its `<` padding; nationality digit misreads (`1DN` → `IDN`).
- Kiosk (dev StrictMode): the scan never started or stayed "busy"; "Mengirim…" hung after a successful registration.
- Editing a visitor never cleared "Perlu ditinjau": a staff edit now clears it unless the ID number still breaks its
  format.
- Admin text styled `muted` picked up the kiosk's 24px `.muted` rule (report "Belum keluar" rendered oversized).
- Visitors without phone, email or company (common in imported records) could not be edited: blank fields are now
  accepted on a staff edit and stored as empty.
- HTTPS by IP address failed (browsers send no server name for an IP): Caddy `default_sni` (`VMS_DEFAULT_SNI`).
- Deploy review findings (10): see `docs/superpowers/ledgers/2026-11-09-deploy.md`.

## 0.3.0 — 2026-11-09
### Added
- The kiosk and admin UI now run on the real API; the in-browser prototype store is removed.
- Kiosk:
  - real scanner through the agent: live status, automatic scan, retry, camera fallback
  - camera-only path for passports and other IDs
  - manual entry still photographs the ID
  - "same as last visit" fast lane, with the contact details masked
  - company autocomplete and low-confidence highlighting
  - enrolment via `?kiosk_token=`
- Admin:
  - menu driven by permissions
  - Approve & Check-in, audited NIK and ID-image view, device form PDF
  - roles permission matrix, audit log, report + audited CSV export, version in the footer
- Backend: `/dashboard`, `/reports/visits` (+ `.csv`), `/visits/{id}/device-form.pdf`; visitor edit no longer needs
  the NIK.
- `scripts/e2e_smoke.py`: browser end-to-end smoke test (kiosk → approve & check-in → check-out → expired session).

## 0.2.0 — unreleased
### Added
- Scanner agent (`agent/`): a localhost service on the kiosk PC that drives the Plustek D600 Plus through the Linux
  replay driver.
  - Endpoints: `/status` (connected / disconnected / busy), `/scan` (both faces as JPEG), `/cancel`.
  - It deletes its temp files after every scan. CORS and Chrome's local-network preflight are answered only for the
    kiosk site.
- Offline OCR (RapidOCR, bundled models):
  - Parsers for KTP, SIM, NIP and passport MRZ (with ICAO check digits).
  - NIK ↔ birth-date cross-check.
  - Picks the data side of the card automatically.
- `POST /kiosk/ocr`: stores only the data side as a pending document (single use, bound to its kiosk, 1 h) and
  returns the parsed fields, a confidence per field, warnings, and a returning-visitor prefill. Photo-only mode is
  used for manual entry.
- Registration requires `document_token`, so every visit has an ID image. Optional kiosk face photo.
- `GET /visitors/{id}/documents`, `GET /documents/{id}/file`: an ID card image needs `visitor.view_id`, and every
  view is audited.
- Migration `0003` (`pending_document`).

## 0.1.0 — unreleased
### Added
- Backend foundation (FastAPI + PostgreSQL 16, Alembic schema `0001`):
  - Staff login (argon2 + JWT) and kiosk device tokens.
  - Role permission matrix with a lockout guard, enforced server-side on every endpoint.
  - Append-only audit log (the DB role cannot update or delete it); viewing a full ID number is audited.
  - Masters (deactivate, never delete), kiosk options, company autocomplete with name normalisation.
  - Visitors: masked ID numbers, search, edit.
  - Kiosk registration that returns only the ticket.
  - Desk workflow: approve, reject with reason, approve & check-in, check-in/out with re-entry and overnight
    check-out. One open entry per visit is enforced by the database.
  - `/api/version` and a startup guard that refuses to run on an outdated schema.
- Dev Postgres compose file (`deploy/compose.dev.yml`).
- `vms-import` legacy cutover tool and migration `0002` (`legacy_attendance_archive`). On the 2026-10-21 prod dump:
  - 3,263 visitors (59 duplicates merged)
  - 11,939 visits (28 rejected: their visitor was deleted in the legacy system)
  - 6,772 attendance rows, plus 19,936 archived legacy entry rows
  - 19,949 audit rows and 1,247 images
  - The reconciliation holds, and the run is idempotent.
- Legacy bcrypt passwords are accepted and rehashed to argon2 on login.
