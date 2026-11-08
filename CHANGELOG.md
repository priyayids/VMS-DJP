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
### Changed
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
### Fixed
- OCR glued words together ("BUDISANTOSO"): spaces are restored from the line image.
- Passport MRZ: line 1 found even without its `<` padding; nationality digit misreads (`1DN` → `IDN`).
- Kiosk (dev StrictMode): the scan never started or stayed "busy"; "Mengirim…" hung after a successful registration.
- Editing a visitor never cleared "Perlu ditinjau": a staff edit now clears it unless the ID number still breaks its
  format.
- Admin text styled `muted` picked up the kiosk's 24px `.muted` rule (report "Belum keluar" rendered oversized).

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
