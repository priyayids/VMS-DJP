# Changelog

## Unreleased
### Added
- Admin lists (Dashboard, Persetujuan, Kunjungan) update live through Server-Sent Events (`/api/v1/events`), fed by
  PostgreSQL triggers (migration 0004).
- Report export as Excel (`/reports/visits.xlsx`, openpyxl) instead of CSV.
- "Ingat saya" on the admin login: a 30-day login kept across browser restarts (`VMS_JWT_REMEMBER_DAYS`).
- Returning visitors: KTP and SIM match by NIK; the form and the face photo are prefilled from the record (retake
  possible).
- Kiosk: new ID-type list with card pictures and "scanned / photographed" tags; scan screen with an animated drawing
  of the Plustek D600 (card into the left slot) and three steps; `*` on required fields.
- Synthetic passport specimen for an end-to-end OCR test.
### Changed
- Name "Visitor Management System" (was "Buku Tamu Digital"); kiosk start screen asks for "kartu identitas:
  KTP / SIM / Paspor"; menu "Pengguna & Role".
- Device form PDF follows the legacy "FORM MEMBAWA BARANG MASUK DATA CENTER" layout (letterhead, 5-row table,
  DISETUJUI / DITOLAK stamps); more than 5 devices are kept, not cut. The full NIK is printed only for staff with
  `visitor.view_id` (audited).
- Returning-visitor contact details are no longer masked on the kiosk (the masked "keep my contact" path is removed).
### Fixed
- OCR glued words together ("BUDISANTOSO"): spaces are restored from the line image.
- Passport MRZ: line 1 found even without its `<` padding; nationality digit misreads (`1DN` → `IDN`).
- Kiosk (dev StrictMode): the scan never started or stayed "busy"; "Mengirim…" hung after a successful registration.

## 0.3.0 — unreleased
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
