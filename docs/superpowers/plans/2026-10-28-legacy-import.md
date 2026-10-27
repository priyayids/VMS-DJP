# Legacy Import (Cutover Tool) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.
> Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `vms-import` loads the legacy MySQL dump and the legacy image folder into the new schema. It is repeatable
(idempotent), all-or-nothing, and leaves a reconciliation report in which every source row is accounted for.

**Architecture:** A package `backend/app/legacy/` with four parts:
- `source.py`: a MySQL source, either a throwaway `mysql:5.7` container loaded from the dump, or an existing URL.
- `transform.py`: pure mapping functions, unit-tested without any database.
- `importer.py`: one function per entity, all inside a single Postgres transaction. Upserts are keyed on `legacy_id`.
- `report.py`: counters plus a rejects CSV.

Images are copied after the commit, keyed by sha256, so a rerun only copies what is missing. Rows the new model can't
represent go to an archive table, never to the bin.

**Tech Stack:** existing backend + `pymysql` (MySQL driver) + `bcrypt` (verify legacy password hashes).

**Spec:** `docs/superpowers/specs/2026-10-28-backend-scanner-design.md` §7 (legacy import), §5 (data model).

## Global Constraints

- The importer connects with the **owner** URL (`VMS_MIGRATION_DATABASE_URL`). It is an admin tool.
- Audit rows are only ever inserted: `ON CONFLICT (legacy_id) DO NOTHING`, never updated.
- Legacy datetimes are naive WIB. Convert them with `ZoneInfo("Asia/Jakarta")`. Legacy dates → `date` taken from the
  WIB value.
- Never write real PII into tests, fixtures, logs, or the report CSV. The CSV holds `table, legacy_id, reason` only.
  Company merges list company names, which are not personal data.
- The source dump is never modified. The throwaway container uses tmpfs and is removed in `finally`.
- Reconciliation: for every source table, `in == imported + merged + archived + rejected`.
- Facts from the real dump (2026-10-21) that this tool must handle:

  | Fact | Handling |
  |---|---|
  | Passwords are bcrypt `$2a$10$` | Keep the hash; rehash to argon2 on the next successful login |
  | Tickets are mixed case; no uppercase collisions | Store uppercased |
  | 1 visit with NULL `end_date`, 1 with `end < start` | Set `end = start`; count as `repaired` |
  | Master references are a uuid, or a numeric legacy id (`"22"`, `"1"`) | Match uuid first, then numeric id; otherwise NULL + report `missing_master` |
  | `seksi_pkl` holds a person's name | Match Seksi PKL users by normalized name: case, spaces, `` ` `` / `'` punctuation, single-letter initials (`M Yusuf Arief` = `Mohammad Yusuf Arief`) |
  | `tbl_visitor_check`: about 20k old-system rows with no ticket; 7 orphan tickets; 8,882 with NULL check-in; 3 tickets with more than one open row | Archive into `legacy_attendance_archive` with a reason. Only the newest open row per visit stays open; older open rows are archived as `extra_open` |
  | ID types `KTP, SIM, NIP, PASSPORT, Lainnya, Others` | Map to `KTP, SIM, NIP, PASPOR, LAINNYA, LAINNYA` |
  | 277 visitors with NULL id, 12 duplicate (type, number) groups | NULL id → `needs_review`. Duplicates are merged into the most recently updated row; the others count as `merged` |
  | Legacy ID numbers that break today's format rules | Import as-is (normalized) + `needs_review`; never reject a person |
  | Image paths `(/api)?/images/visitor/<dir>/<picture\|ktp>/<file>` | Copied if the file exists under `--media`, else `missing_file`. `public_files/…`, `public/doc/…` and `http…` are `unavailable_legacy_path` (older systems, not in the backup) |
  | Visit status `Approved`, `Rejected` (`New` possible) | `APPROVED`, `REJECTED`, `PENDING` |

## Review Focus

1. **Rerun:** importing the same source twice leaves every count unchanged and creates no duplicate audit rows or
   files. Test in Task 5.
2. **A merged duplicate visitor's visits** end up on the surviving visitor, not orphaned or rejected. Test in Task 3.
3. **A failed import** (e.g. an exception halfway) leaves the target database exactly as before. Test in Task 5.
4. **A legacy user logs in with their old password** and the stored hash becomes argon2. Test in Task 1.
5. **Day boundary:** a legacy check-in at `2026-10-21 00:30` (WIB) is stored as `2026-10-20T17:30Z`, not shifted
   twice. Test in Task 2.

---

### Task 1: Legacy bcrypt passwords

**Files:** Modify `backend/app/auth/security.py`, `backend/app/auth/router.py`. Test `backend/tests/test_auth.py`.
- `verify_password(hash, p)` also accepts `$2a$`/`$2b$`/`$2y$` bcrypt hashes. Add
  `needs_rehash(hash) -> bool`: true for bcrypt, or when argon2 parameters are outdated.
- On a successful login, if `needs_rehash`, store `hash_password(p)`.
- Tests:
  - `test_legacy_bcrypt_login_rehashes_to_argon2`: a user with `bcrypt.hashpw(b"old-pass-123", gensalt(10))` logs in
    → 200, and the stored hash starts with `$argon2`.
  - `test_legacy_bcrypt_wrong_password_401`.

### Task 2: Source, fixture, pure transforms

**Files:** Create `backend/app/legacy/{__init__,source,transform}.py`, `backend/tests/fixtures/legacy_small.sql`
(synthetic data only; `.gitignore` exception), `backend/tests/legacy/conftest.py` (session fixture `legacy_engine`:
starts `mysql:5.7` on tmpfs, loads the fixture). Test `backend/tests/legacy/test_transform.py`.
- `open_source(dump: Path | None, mysql_url: str | None) -> ContextManager[Engine]`.
- `transform.py` signatures:
  - `id_type(raw) -> str`
  - `wib(naive: datetime | None) -> datetime | None`
  - `wib_date(naive) -> date | None`
  - `person_key(name) -> str`
  - `match_person(name, candidates: dict[str, int]) -> int | None` (exact key first, then an initials match that is
    unique)
  - `image_ref(path) -> tuple[str, str, str] | str` → `(dir, "picture"|"ktp", filename)` or a reason code
  - `status(raw) -> str`
  - `devices(json_value) -> list[dict]` (keys `type, brand, purpose`; rows with every field empty are dropped)
  - `master_ref(raw, by_uuid, by_id) -> int | None`
- Tests: parametrized for each function, with the Global Constraints values. Includes the day-boundary case
  (Review Focus 5), the `M Yusuf Arief` case, and the backtick name.

### Task 3: Import users, masters, companies, visitors

**Files:** Create `backend/app/legacy/{importer,report}.py`. Test `backend/tests/legacy/test_import_people.py`.
- `Report`: `count(table, outcome)`, with outcome one of `imported|merged|archived|rejected|repaired`;
  `reject(table, legacy_id, reason)`; `write(dir)` writes `summary.md`, `rejects.csv`, `company_merges.csv`;
  `check()` raises if any table breaks the reconciliation identity.
- `import_all(src: Engine, db: Session, report: Report) -> None` calls, in order: `users`, `masters`, `visitors`
  (companies are resolved inside), then the steps added by Task 4.
- Visitor survivor rule: the newest `updated_at`, ties broken by the highest id. Every legacy visitor uuid maps to its
  survivor's new id, in memory (`ctx.visitor_by_uuid`).
- Tests (on the synthetic fixture):
  - `test_users_keep_bcrypt_and_role`
  - `test_unknown_usergroup_rejected`
  - `test_masters_imported_once`
  - `test_duplicate_visitors_merged_and_counted`
  - `test_null_id_visitor_flagged`
  - `test_company_spellings_merged`

### Task 4: Visits, devices, attendance, archive, audit

**Files:** Create migration `0002_legacy_archive.py` (table `legacy_attendance_archive`: `id`, `legacy_id` unique,
`visitor_id` nullable FK, `visitor_ref`, `ticket`, `company`, `purpose`, `escort`, `checked_in_at`, `checked_out_at`,
`reason`, timestamps) and its model in `app/legacy/models.py` (registered in `app/models.py`). Modify `importer.py`.
Test `backend/tests/legacy/test_import_visits.py`.
- Visits:
  - the visitor comes from the uuid map; if missing → reject `missing_visitor`
  - devices are replaced on every run (delete + insert for that visit)
  - an unmatched seksi_pkl name → NULL + reject-row note `seksi_unmatched` (the visit itself is still imported;
    counted as `repaired`)
- Attendance: only rows with a ticket that resolves to a visit and a non-null check-in. Everything else is archived
  with reason `no_ticket | orphan_ticket | no_checkin | extra_open`. Old-system rows resolve `visitor_id` by visitor
  uuid or by the id number (old rows used the NIK as the uuid).
- `check_out < check_in` → `checked_out_at = NULL`, repaired.
- Audit: `tbl_user_log` → `audit_event(action=activity, entity_type="legacy:"+environment, description,
  actor_name=username, actor_user_id by username)`, insert-only.
- Tests:
  - `test_merged_visitor_keeps_visits` (Review Focus 2)
  - `test_visit_dates_repaired`
  - `test_seksi_name_matched_and_unmatched`
  - `test_old_rows_archived_with_reason`
  - `test_extra_open_attendance_archived`
  - `test_audit_inserted_once`

### Task 5: Documents, CLI, idempotency, atomicity

**Files:** Modify `importer.py` (documents), `app/core/config.py` (`media_dir: Path = REPO_ROOT / "media"`). Create
`app/legacy/cli.py` (`[project.scripts] vms-import`). Test `backend/tests/legacy/test_import_run.py`.
- Documents: for each legacy visitor row (merged ones included), `picture` → FACE_PHOTO and `identity_card` → ID_CARD,
  source LEGACY. Skip if the same (visitor, sha256) already exists. `storage_key =
  visitors/{visitor_id}/{face_photo|id_card}/{document_id}.png`. Width and height come from the PNG IHDR. Files are
  copied after the commit, and only if missing.
- CLI: `vms-import (--dump FILE | --mysql-url URL) [--media DIR] [--report-dir DIR] [--dry-run]`. Dry run rolls back
  and copies nothing. Exit 1 if `report.check()` fails.
- Tests:
  - `test_rerun_is_idempotent` (Review Focus 1): run twice; table counts equal; audit count equal; files equal.
  - `test_failure_rolls_back_everything` (Review Focus 3): monkeypatch the visits step to raise → target counts
    unchanged.
  - `test_documents_copied_and_named`
  - `test_dry_run_writes_nothing`
  - `test_reconciliation_holds`

### Task 6: Real dump run

- Recreate the dev DB `vms` (it is still on the pre-review int schema), `alembic upgrade head`, then run
  `vms-import --dump /home/p4i/Documents/vms-djp/backup_djp_2026_10_21.sql --media <legacy public/images>`.
- Expected: `check()` passes; summary counts recorded in the ledger (counts only, no PII); a rerun gives the same
  counts.
- Update the README (import section) and the CHANGELOG. Commit and push.
