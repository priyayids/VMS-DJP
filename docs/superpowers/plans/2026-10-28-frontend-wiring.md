# Frontend Wiring Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** The existing kiosk and admin UI (`frontend/`) run on the real backend instead of the in-browser prototype
store. That includes:
- the real scanner (through the agent), the camera fallback, the returning-visitor fast lane, and manual entry with a
  photo
- in admin: the permission-driven menu, Approve & Check-in, the role matrix, audited ID views, reports/export, the
  device form PDF, and the version footer

**Architecture:**
- `frontend/src/api/`: a fetch client (JWT in sessionStorage for admin; kiosk token in localStorage) plus typed
  endpoint functions.
- Components keep their current look and flow. Only their data source changes: `prototype/` is deleted at the end.
- Missing backend endpoints are added first (dashboard, reports + CSV export, device-form PDF), test-first like
  steps 1–3.

**Tech Stack:** React 19 + Vite 8 + TS (existing), `fpdf2` (backend PDF), Python Playwright with headless Chromium
for the end-to-end smoke test (dev only, not a frontend dependency).

**Spec:** `docs/superpowers/specs/2026-10-28-backend-scanner-design.md` §6, §10 step 4; flow decisions in the
memory notes and the earlier prod analysis.

## Global Constraints

- The kiosk gets its device token once via `/?kiosk_token=...`. The page stores it in `localStorage` and immediately
  removes it from the URL (`history.replaceState`). Without a token, the kiosk shows "Kiosk belum terdaftar" (kiosk not
  registered) and nothing else.
- Admin JWT lives in `sessionStorage` (tab-scoped, like the prototype). A 401 from any call logs out and returns to
  the login page.
- The menu and the action buttons are driven by `permissions` from `/auth/me`, never by role names. The server
  enforces everything anyway.
- API error `detail` codes map to Indonesian messages in one table (`api/errors.ts`). Unknown codes show
  "Terjadi kesalahan" (an error occurred) plus the code.
- The ID number is shown masked. "Tampilkan NIK" (show NIK) calls the audited reveal endpoint, and only appears with
  `visitor.view_id`. The ID image is shown only with `visitor.view_id`.
- The kiosk reaches the agent at `VITE_AGENT_URL` (default `http://127.0.0.1:8765`).
- The scan screen:
  - polls `/status` every 2 s only while it is open
  - starts `/scan` automatically when status is `connected`
  - offers the camera after 2 scan failures, or at once if the agent is unreachable
  - passports go straight to the camera
- Manual entry still requires a camera photo of the ID: `ocr=false` → `entry_mode=MANUAL`.
- `npm run build` (tsc + vite) must pass after every task. The backend suite must stay green.

## Review Focus

1. **Expired admin session mid-work** → a clean return to login, not a stuck spinner or a raw error. Tested in the
   e2e smoke.
2. **The agent is not running** (kiosk PC rebooted) → the scan screen shows "agen tidak berjalan" (agent not running)
   and offers the camera within ~2 s.
3. **Double click on "Daftar" (register) or "Check-in"** → one request. Buttons are disabled while busy.
4. **The kiosk idle reset in the middle of a scan** → `/cancel` is sent to the agent so the scanner doesn't keep
   holding the card.
5. **A returning visitor's prefill** must not show their stored data before the card was read. It comes only from
   `/kiosk/ocr`.

---

### Task 1: Backend: dashboard, reports, CSV export, device form PDF
- `GET /dashboard` (any staff) →
  - `{pending, inside, expected_today, month_visits, last7: [{date, count}], pending_list: [VisitRow ≤ 8]}`
  - "month" is the current Jakarta month; `last7` counts check-ins per Jakarta day
- `GET /reports/visits?from&to&status&q` (`report.export`) → `Page[ReportRow]`, one row per visit: ticket, dates,
  visitor (masked), company, purpose, floor, status, first check-in, last check-out, escort, device count.
- `GET /reports/visits.csv` (same filters, `report.export`) → `text/csv` with a UTF-8 BOM (Excel), audited `EXPORT`
  with the filter in `detail`. The ID number stays masked in the export.
- `GET /visits/{id}/device-form.pdf` (any staff; 404 when the visit has no devices). Generated on demand with fpdf2:
  - title "Formulir Membawa Barang" (equipment declaration form)
  - visitor, company, date, device table, escort, Seksi PKL
  - signature boxes: Pemohon (applicant), Pendamping (escort), Seksi PKL; once the visit is APPROVED, the Seksi PKL
    box shows "DISETUJUI" (approved) with the decider and time
- Tests:
  - `test_dashboard_counts_in_jakarta_time`
  - `test_report_filters_and_requires_permission`
  - `test_csv_export_masked_bom_and_audited`
  - `test_device_form_pdf` (starts with `%PDF`; 404 without devices)

### Task 2: API client, kiosk token, dev proxy
- `frontend/vite.config.ts`: proxy `/api` → `http://127.0.0.1:8000`.
- `src/api/client.ts`:
  - `request<T>(method, path, body?, auth: "staff"|"kiosk"|"none")` → `T`; throws `ApiError {status, code}`
  - `onUnauthorized` hook
- `src/api/kiosk.ts` (options, ocr, register, companies), `src/api/admin.ts` (all admin endpoints), `src/api/agent.ts`
  (status, scan, cancel with AbortController), `src/api/errors.ts` (code → message), `src/api/types.ts` (response
  types mirroring the backend models).
- Kiosk token bootstrap in `main.tsx`.

### Task 3: Kiosk flow on the API
- `IdType`: adds NIP and Lainnya.
- `Scan`:
  - live agent status badge (ready / off + power hint / agent not running)
  - auto scan → `/kiosk/ocr` → prefill
  - retry rules; camera mode (getUserMedia, card guide frame, capture → `/kiosk/ocr` with source CAMERA)
  - manual link → camera photo with `ocr=false`
  - cancel on unmount
- `Personal`:
  - low-confidence fields highlighted (confidence < 0.8)
  - OCR warnings shown as "periksa" (check)
  - returning visitor → **fast lane** card "Sama seperti kunjungan terakhir?" (same as your last visit?): fills
    visit + devices from `last_visit` and goes to Review
- `Visit`/`Devices`: options from `/kiosk/options`; company autocomplete from `/companies` (datalist).
- `Review` → `POST /kiosk/visits` (document_token, face_photo, entry_mode). `Ticket` shows the real ticket.
- `validation.ts`: NIP 18 digits, LAINNYA 3–30.
- Idle reset cancels a running scan.

### Task 4: Admin on the API
- `AdminApp`: login via `/auth/login`, session restore via `/auth/me`, permission-based nav, logout on 401, and the
  version from `/api/version` in the sidebar footer.
- Pages:
  - `Dashboard`: `/dashboard`.
  - `Requests`: list PENDING/all; approve, reject with reason, **Approve & Check-in** (escort picker), device form PDF
    link.
  - `Visits`: ticket lookup (typed or QR) via `/visits/by-ticket`; check-in/out; inside / left today.
  - `Visitors`: search, detail, edit, "Tampilkan NIK", documents (photo, ID image when permitted).
  - `Master`: CRUD by kind.
  - `Users`: CRUD + reset password + **Roles tab** (permission matrix with checkboxes).
  - `Log`: `/audit`.
  - `Report`: filters + table + CSV export.

### Task 5: Remove prototype, e2e smoke, docs
- Delete `src/prototype/`; no imports remain.
- `scripts/e2e_smoke.py` (Python Playwright, headless Chromium `--no-sandbox`), against uvicorn and `vite preview`
  with a fake agent (the agent app with a fake driver):
  1. kiosk registers via the scanner path
  2. admin approves & checks in
  3. check-out
  4. an expired session returns to login (Review Focus 1)
- README (frontend run + kiosk token), CHANGELOG 0.3.0, `VERSION` 0.3.0.
