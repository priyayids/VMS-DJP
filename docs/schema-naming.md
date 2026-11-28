# Schema naming review

Review of every table and column name at revision `0015` (2026-11-28). **Done:** the owner approved every row;
migration `0016` renames them (plus `attendance.escort_staff_id`, see row 6). It was run on a copy of the real dev
data (0014 → 0016 → 0014 → 0016): row counts in all 22 tables unchanged.

API field names did not change: `/masters/escort-staff`, the check-in body's `escort_staff_id`, and the JSON fields
`decided_by`, `registered_by`, `at`, `kind` and device `type`/`brand` stay as the admin, kiosk and integration
clients know them. Past audit rows keep `master:escort-staff` as their entity type, and new rows use it too.

## Conventions the schema already follows
These hold for every table, so they need no change:
- Lowercase `snake_case`, English, singular table names (`visitor`, `visit_request`, `app_user`).
- Primary key `id` (bigint identity). Foreign keys end in `_id` and name the target (`visitor_id`, `floor_id`).
- Times end in `_at` and are stored with a time zone (`created_at`, `checked_in_at`, `decided_at`).
- Every changeable table has `created_at` and `updated_at`. Data imported from the old system keeps its old key in
  `legacy_id`.
- Constraint and index names follow `ck_<table>_<column>`, `ix_<table>_<column>`, `uq_<table>_<column>`.

## Renames (migration `0016`)
Risk: **low** = a metadata-only rename in PostgreSQL, plus code and tests in this repo. **Medium** = it also touches
the legacy importer or a field another system reads.

| # | Now | Proposed | Why | Touches | Risk |
|---|---|---|---|---|---|
| 1 | `escort_staff` (table) | `seksi_staff` | It holds Seksi PERKASA staff (Master Data "Seksi PERKASA"), not escorts. Since 2026-11 the escort is a visitor (`escort_visitor_id`), so the old name now points at the wrong concept | model, masters router path `escort-staff`, admin page, audit `entity_type` `master:escort-staff` on past rows, legacy importer | medium |
| 2 | `visit_request.decided_by` | `decided_by_user_id` | Every other foreign key ends in `_id`; `_by` hides that it is a user id | desk approval (`visits/desk.py`), visit detail, demo seed | low |
| 3 | `visit_request.registered_by` | `registered_by_user_id` | Same as 2 | Daftarkan Tamu (`visits/service.py`), visit detail | low |
| 4 | `attendance.checked_in_by`, `attendance.checked_out_by` | `checked_in_by_user_id`, `checked_out_by_user_id` | Same as 2 | desk check-in/out, visits service, demo seed | low |
| 5 | `visit_request.seksi_pkl_user_id` | `legacy_seksi_user_id` | Only visits from the old system fill it (the importer); new visits use `seksi_staff_id`. "PKL" is the old unit name | visit detail, legacy importer | medium |
| 6 | `visit_request.escort_staff_id` | `legacy_escort_staff_id` | Same: old visits' escort; new visits use `escort_visitor_id` | visit detail, reports, desk, demo seed, legacy importer. Also renamed: `attendance.escort_staff_id` → `seksi_staff_id` (the Seksi PERKASA picked at check-in), since its table is now `seksi_staff` | medium |
| 7 | `audit_event.at` | `occurred_at` | One-word `at` breaks the `_at` pattern and is hard to search for; `server_error.occurred_at` already uses the longer form | audit router, Log Aktivitas export, security report, tests | low |
| 8 | `visit_device.type`, `visit_device.brand` | `device_type`, `device_brand` | `type` is a reserved word in many tools and reads as the row's type, not the device's | visits service, device form PDF, reports | low |
| 9 | `visitor_document.kind` | `document_type` | Plain English for the same idea; `kind` sits next to `source` and the two are easy to mix up | OCR router, visits service, legacy importer | medium |

Not proposed, on purpose:
- `app_user` stays: `user` is a reserved word in PostgreSQL.
- `visit_request` stays even though a request becomes a visit: renaming the central table touches almost every
  module for a cosmetic gain.
- `server_error.request_id` stays: it is the `X-Request-ID` trace value (text), not a foreign key; the name matches
  the header the vendor and the logs use.
- `api_key.allowed_ips`, `kiosk_device`, `pending_document`, `legacy_attendance_archive`: clear as they are.

## How the rename migration works
- `ALTER TABLE ... RENAME` (no data copy), constraints and indexes renamed with it so names keep the convention.
- Keep API field names stable where another system reads them (integration API, the building-floor vendor). Rename
  the database column only and map it in the code.
- Past audit rows keep their old `entity_type` text (the audit table cannot be updated); `describe.py` maps both.
- Downgrade renames back. Run on a copy of the real data first, then in a quiet moment after a backup.
