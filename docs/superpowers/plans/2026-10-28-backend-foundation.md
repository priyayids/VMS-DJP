# Backend Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A tested FastAPI + PostgreSQL backend covering the schema, auth, permission matrix, audit, masters,
visitors, kiosk registration and the desk visit workflow. This is step 1 of the spec's delivery order.

**Architecture:** One FastAPI app with sync SQLAlchemy 2.0 sessions; the traffic is about 12 visits a day, so async
buys nothing. It is split into feature packages (`auth`, `rbac`, `audit`, `masters`, `users`, `visitors`, `visits`,
`kiosk`). The schema is owned by Alembic. The app connects as a restricted DB role (`vms_app`), and migrations run as
the owner role (`vms`). Every endpoint is guarded by a permission dependency.

**Tech Stack:** Python 3.12, uv, FastAPI, Pydantic v2 + pydantic-settings, SQLAlchemy 2.0, psycopg 3 (binary),
Alembic, argon2-cffi, PyJWT, tzdata, pytest + httpx (FastAPI TestClient), Ruff, Pyright, Postgres 16 in Docker.

**Spec:** `docs/superpowers/specs/2026-10-28-backend-scanner-design.md` (sections 2, 4, 5, 8, 9; delivery step 1)

## Global Constraints

- All routes live under `/api/v1`, except `GET /api/version`.
- Error responses: `{"detail": "<code>"}`. The code is a stable snake_case string that the frontend maps to i18n.
  Validation errors stay FastAPI's 422.
- `timestamptz` everywhere. "Today" and visit dates are computed in `Asia/Jakarta` (`settings.timezone`), never in
  the server's local time or UTC.
- `bigint` identity PKs. Tickets are stored canonical: uppercase A–Z/0–9, with no dashes or spaces.
- New tickets are 8 characters from `ABCDEFGHJKMNPQRSTUVWXYZ23456789` (the frontend shows them as `XXXX-XXXX`).
- The ID number is masked in every response except `GET /visitors/{id}/id-number`
  (`visitor.view_id`, audited). Mask format: first 4 + ` •••• ` + last 4 (the prototype's `maskId`).
- **Kiosk endpoints never return stored personal data for a typed ID number.** Returning-visitor prefill comes in
  step 3, tied to an OCR `document_token`.
- `audit_event`: the `vms_app` role has SELECT and INSERT only.
- Permission codes (exact): `visit.approve`, `visit.checkin`, `visit.checkout`, `visitor.edit`, `visitor.view_id`,
  `master.manage`, `user.manage`, `role.manage`, `report.export`, `audit.view`.
- Seeded roles:

  | Code | Name | Permissions |
  |---|---|---|
  | `SUPER_ADMIN` | Super Administrator | all (is_system) |
  | `SEKSI_PKL` | Seksi PKL | visit.approve, visit.checkin, visit.checkout, visitor.edit, report.export |
  | `SECURITY` | Security | visit.checkin, visit.checkout |

- Validation mirrors `frontend/src/validation.ts` exactly:
  - ID numbers: KTP = 16 digits, SIM = 14–16 digits, NIP = 18 digits, PASPOR = `^[A-Z0-9]{6,9}$`,
    LAINNYA = 3–30 alphanumerics.
  - name ≥ 3 chars after trimming.
  - phone `^08\d{7,12}$` after removing non-digits and turning a leading `62` into `0`.
  - email `^[^\s@]+@[^\s@]+\.[^\s@]{2,}$`.
  - company, details, purpose and floor are required. `end_date >= start_date`.
  - With devices: escort, Seksi PKL, and type/brand/purpose on each row are required.
- Version: the repo-root `VERSION` file contains `0.1.0`.
- Real ID data is never committed. Test data is synthetic.

## Review Focus

1. **Double check-in from two desk clicks or two PCs** → the second gets 409 `already_inside`, not 500 and not two
   open rows. Test in Task 8.
2. **Jakarta day boundary:** a visit dated 2026-10-29, checked in at 2026-10-28T23:30Z (06:30 WIB on the 29th), must be
   accepted, and on the 28th WIB it must be rejected. Test in Task 8.
3. **A ticket typed with a dash, spaces or lowercase** (`k7q2-9xma`) finds `K7Q29XMA`. Test in Task 8.
4. **The same person re-registering** with `3174 0123 4567 0001` vs `3174012345670001` updates one visitor instead of
   creating two. Test in Task 7.
5. **A deactivated user's still-valid JWT** → 401 `user_inactive` on the next request. Test in Task 3.

---

## File Structure

```
VERSION                              0.1.0
CHANGELOG.md
deploy/compose.dev.yml               postgres:16-alpine on 127.0.0.1:55432
deploy/db-init/01-app-role.sql       CREATE ROLE vms_app LOGIN PASSWORD 'vms_app'
backend/pyproject.toml               deps, [project.scripts] vms-admin, ruff/pyright/pytest config
backend/alembic.ini, backend/migrations/env.py, backend/migrations/versions/0001_initial.py
backend/app/main.py                  create_app(), routers, /api/version, startup schema guard
backend/app/core/config.py           Settings
backend/app/core/db.py               engine, SessionLocal, get_db, Base
backend/app/core/clock.py            now(), today()  (monkeypatched in tests)
backend/app/core/schema_guard.py     current_revision(), head_revision(), check_schema()
backend/app/core/normalize.py        normalize_ticket, normalize_id_number, normalize_company, normalize_phone, mask_id
backend/app/core/paging.py           Page[T]
backend/app/rbac/{permissions,models,deps,router}.py
backend/app/auth/{security,router,deps}.py
backend/app/audit/{models,service,router}.py
backend/app/masters/{models,router}.py
backend/app/users/{models,router}.py
backend/app/visitors/{models,router}.py   visitor, company, visitor_document (table only in step 1)
backend/app/visits/{models,service,router}.py   visit_request, visit_device, attendance
backend/app/kiosk/{models,router}.py      kiosk_device, kiosk options + registration
backend/app/cli.py                   vms-admin seed | create-user | create-kiosk
backend/tests/conftest.py            test DB lifecycle, rollback session, client, factories
backend/tests/test_*.py
```

---

### Task 1: Project scaffold, dev database, version endpoint

**Files:**
- Create: `VERSION`, `CHANGELOG.md`, `deploy/compose.dev.yml`, `deploy/db-init/01-app-role.sql`,
  `backend/pyproject.toml`, `backend/app/main.py`, `backend/app/core/config.py`, `backend/app/core/clock.py`
- Test: `backend/tests/test_version.py`

**Interfaces:**
- Produces:
  - `Settings` fields:
    - `database_url` (app role)
    - `migration_database_url` (owner)
    - `jwt_secret: str` (required, min 32 chars)
    - `jwt_ttl_minutes = 480`
    - `timezone = "Asia/Jakarta"`
    - `version_file: Path` (defaults to the repo-root `VERSION`)
  - `get_settings() -> Settings` (lru_cache).
  - `clock.now() -> datetime` (aware, UTC); `clock.today() -> date` (in `settings.timezone`).
  - `create_app() -> FastAPI`.
- Env vars: `VMS_DATABASE_URL`, `VMS_MIGRATION_DATABASE_URL`, `VMS_JWT_SECRET`.
- Dev defaults:
  - app: `postgresql+psycopg://vms_app:vms_app@127.0.0.1:55432/vms`
  - owner: `postgresql+psycopg://vms:vms@127.0.0.1:55432/vms`

- [ ] **Step 1:** Write `deploy/compose.dev.yml`:
  - service `db`, image `postgres:16-alpine`, `POSTGRES_USER=vms`, `POSTGRES_PASSWORD=vms`, `POSTGRES_DB=vms`
  - port `127.0.0.1:55432:5432`
  - mounts `db-init/` to `/docker-entrypoint-initdb.d`
  - named volume `vms-dev-db`

  Run `docker compose -f deploy/compose.dev.yml up -d`.
  Expected: `docker compose ... exec db psql -U vms -c '\du'` lists `vms_app`.
- [ ] **Step 2:** `uv init --package backend`, then add the dependencies from the Tech Stack line and dev deps
  `pytest httpx ruff pyright`. Configure in `pyproject.toml`:
  - ruff: line length 120
  - pytest: `testpaths=["tests"]`
- [ ] **Step 3: Write the failing test** `test_version.py::test_version_reports_file_version`: the client
  `GET /api/version` returns 200 and `json()["version"] == "0.1.0"`. It runs with
  `VMS_JWT_SECRET="x"*32` set in conftest.
- [ ] **Step 4:** Run `cd backend && uv run pytest tests/test_version.py -v`. Expected: FAIL (no app).
- [ ] **Step 5:** Implement the config, the clock, and `create_app()`, with `/api/version` returning
  `{"version": <VERSION stripped>, "schema_revision": None}` (Task 2 fills in the revision). Add a test
  `test_settings_rejects_short_jwt_secret` (a ValidationError for 10 chars).
- [ ] **Step 6:** Run the tests. Expected: 2 passed.
- [ ] **Step 7:** Write `CHANGELOG.md` with a `## 0.1.0 — unreleased` heading. Commit: `feat(backend): scaffold, dev db, version endpoint`.

### Task 2: Schema, Alembic, DB grants, startup schema guard

**Files:**
- Create: `backend/app/core/db.py`, `backend/app/core/schema_guard.py`, every `models.py` listed in File Structure,
  `backend/alembic.ini`, `backend/migrations/env.py`, `backend/migrations/versions/0001_initial.py`,
  `backend/tests/conftest.py`
- Modify: `backend/app/main.py` (startup guard, schema_revision in `/api/version`)
- Test: `backend/tests/test_schema.py`

**Interfaces:**
- Produces:
  - `Base` (DeclarativeBase), `get_db() -> Iterator[Session]`.
  - `check_schema(engine) -> None` raises `SchemaOutOfDate(current, head)`.
  - ORM classes `Role`, `RolePermission`, `AppUser`, `KioskDevice`, `Company`, `Visitor`, `VisitorDocument`, `Floor`,
    `VisitPurpose`, `EscortStaff`, `DeviceType`, `DeviceBrand`, `VisitRequest`, `VisitDevice`, `Attendance`,
    `AuditEvent`, with exactly the tables and columns of spec §5.
  - Every table except `role_permission` has `created_at`/`updated_at` (server default `now()`).
  - Every imported table has `legacy_id bigint` + a unique index.
  - Enums are Postgres `text` + CHECK constraints, not PG enum types, so values can be added in later migrations
    without enum-alter pain:
    - `id_type`
    - `status` (`PENDING|APPROVED|REJECTED|CANCELLED`)
    - `entry_mode` (`SCAN|CAMERA|MANUAL`)
    - document `kind` / `source`
- conftest fixtures:
  - `db` (Session bound to one `vms_app` connection, with an outer transaction rolled back after each test,
    `join_transaction_mode="create_savepoint"`)
  - `client` (TestClient with `get_db` overridden to yield `db`)
- conftest session setup: as the owner, drop/create the database `vms_test`, then run `alembic upgrade head` against it.

- [ ] **Step 1: Write failing tests** in `test_schema.py`:
  - `test_upgrade_downgrade_upgrade`: run Alembic `upgrade head` → `downgrade base` → `upgrade head` on a scratch
    DB `vms_test_mig`. None of them raises.
  - `test_one_open_attendance_per_visit`: insert two attendance rows with `checked_out_at=None` for the same visit →
    `IntegrityError`.
  - `test_ticket_code_unique`: two visits with the same ticket → `IntegrityError`.
  - `test_app_role_cannot_update_or_delete_audit`: as `vms_app`, INSERT an audit_event succeeds; UPDATE and DELETE
    raise `ProgrammingError` ("permission denied").
  - `test_visitor_id_unique_only_when_live`: two live visitors with the same (KTP, number) → IntegrityError; after
    the first gets `deleted_at` set, the second insert succeeds; two rows with `id_number=None` are allowed.
  - `test_visit_dates_check`: `end_date < start_date` → IntegrityError.
  - `test_check_schema_detects_stale_db`: stamp the scratch DB to base → `check_schema` raises `SchemaOutOfDate`.
  - `test_version_reports_schema_revision`: `/api/version` `schema_revision` == the Alembic head id.
- [ ] **Step 2:** Run `uv run pytest tests/test_schema.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement the models and `0001_initial.py`. Write the migration by hand from the models
  (autogenerate as a draft only), including:
  - `CREATE EXTENSION IF NOT EXISTS pg_trgm`
  - GIN trigram indexes on `visitor.name` and `company.name`
  - the partial unique indexes and CHECK constraints from spec §5
  - grants: `GRANT USAGE ON SCHEMA public TO vms_app`; SELECT/INSERT/UPDATE/DELETE on all tables; USAGE/SELECT on
    sequences; then `REVOKE UPDATE, DELETE, TRUNCATE ON audit_event FROM vms_app`
  - downgrade drops everything it created

  `env.py` reads `migration_database_url`, which a `-x url=...` argument can override (used by the tests).
- [ ] **Step 4:** Implement the schema guard and wire it into the app lifespan (skipped when
  `settings.skip_schema_guard`, which conftest sets only for `test_check_schema_*`).
- [ ] **Step 5:** Run the tests. Expected: all of `test_schema.py` and `test_version.py` pass.
- [ ] **Step 6:** Commit: `feat(backend): initial schema, alembic, db grants, schema guard`.

### Task 3: Auth, permission core, kiosk auth, admin CLI

**Files:**
- Create: `backend/app/rbac/permissions.py`, `backend/app/rbac/deps.py`, `backend/app/auth/security.py`,
  `backend/app/auth/deps.py`, `backend/app/auth/router.py`, `backend/app/cli.py`
- Test: `backend/tests/test_auth.py`, `backend/tests/test_cli.py`

**Interfaces:**
- Produces:
  - `PERMISSIONS: tuple[str, ...]` (the 10 codes); `DEFAULT_ROLES: dict[str, tuple[str, set[str]]]` (code → name,
    perms).
  - `hash_password(p) -> str`, `verify_password(hash, p) -> bool` (argon2).
  - `issue_token(user_id: int) -> str` (HS256, `sub`, `exp`).
  - `@dataclass(frozen=True) Staff(id, name, username, role_code, permissions: frozenset[str])`.
  - `current_staff` dependency: Bearer JWT → loads the user every request; 401 `invalid_token`, 401 `user_inactive`.
  - `require(*perms: str)`: a dependency factory returning `Staff`; 403 `forbidden` unless the user has all the
    permissions.
  - `@dataclass(frozen=True) Kiosk(id, name)`, `current_kiosk` dependency from header `X-Kiosk-Token` (sha256
    lookup, active only); 401 `invalid_kiosk`. It updates `last_seen_at`.
  - `seed_defaults(db) -> None`: idempotent; creates the missing default roles and grants, and never removes grants
    an admin added.
  - Routes:
    - `POST /api/v1/auth/login {username, password}` → `{access_token, user: {id, name, username, role_code,
      permissions: [..]}}`; 401 `bad_credentials` (same code for an unknown user and a wrong password); updates
      `last_login_at`.
    - `GET /api/v1/auth/me` → the same `user` object.
  - CLI `vms-admin`:
    - `seed`
    - `create-user --username --name --role CODE` (password via the `VMS_NEW_PASSWORD` env var or a prompt)
    - `create-kiosk --name` (prints the token once, as `kiosk_` + 32 url-safe bytes)
- conftest factory `make_user(db, role_code="SUPER_ADMIN", active=True, password="secret-pass") -> AppUser` and
  `auth_header(user) -> dict`.

- [ ] **Step 1: Write failing tests:**
  - `test_login_ok_returns_permissions`
  - `test_login_wrong_password_401_bad_credentials`
  - `test_login_unknown_user_same_error`
  - `test_login_inactive_user_401`
  - `test_deactivated_user_token_rejected`: log in, set `active=False`, `GET /auth/me` → 401 `user_inactive`.
  - `test_expired_token_401`: monkeypatch `clock.now`.
  - `test_require_forbidden_403`: a SECURITY user calling a test-only route guarded by `require("user.manage")`.
  - `test_kiosk_token_ok_and_bad`
  - `test_cli_seed_idempotent`: run twice → 3 roles; SEKSI_PKL grants equal the table above.
  - `test_cli_create_kiosk_stores_hash_only`: the printed token is not present in the DB.
- [ ] **Step 2:** Run `uv run pytest tests/test_auth.py tests/test_cli.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. Username lookup is `lower(username) == lower(:u)`. Use `argparse` for the CLI.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit: `feat(backend): auth, permission guard, kiosk token, admin cli`.

### Task 4: Audit log, roles matrix, user management

**Files:**
- Create: `backend/app/audit/service.py`, `backend/app/audit/router.py`, `backend/app/rbac/router.py`,
  `backend/app/users/router.py`, `backend/app/core/paging.py`
- Test: `backend/tests/test_audit.py`, `backend/tests/test_roles.py`, `backend/tests/test_users.py`

**Interfaces:**
- Consumes: `Staff`, `Kiosk`, `require`, `hash_password`.
- Produces:
  - `record(db, *, action: str, entity_type: str, entity_id: int | None, staff: Staff | None = None,
    kiosk: Kiosk | None = None, detail: dict | None = None, ip: str | None = None) -> None`. It copies
    `actor_name` from the staff or kiosk name. Action codes are uppercase (`LOGIN`, `CREATE`, `UPDATE`, `APPROVE`,
    `REJECT`, `CHECK-IN`, `CHECK-OUT`, `REGISTER`, `VIEW_ID`).
  - `Page[T] = {items: list[T], total: int}`; query params `limit` (1–200, default 50) and `offset`.
  - Routes:
    - `GET /audit?from=&to=&q=&action=` (`audit.view`), newest first.
    - `GET /permissions` (`role.manage`) → the code list.
    - `GET /roles`, `POST /roles {code, name, permissions}`, `PUT /roles/{id} {name, permissions}` (`role.manage`).
    - `GET /users`, `POST /users {username, name, role_id, password}`, `PUT /users/{id} {name, role_id, active}`,
      `POST /users/{id}/password {password}` (`user.manage`, password ≥ 10 chars).
    - Login also records `LOGIN`.

- [ ] **Step 1: Write failing tests:**
  - `test_audit_list_requires_permission`
  - `test_audit_filters_by_date_and_action`
  - `test_role_update_replaces_grants_and_audits`: an audit row with detail `{added, removed}`.
  - `test_unknown_permission_422`
  - `test_super_admin_role_cannot_lose_user_or_role_manage`: 409 `system_role_locked`.
  - `test_cannot_deactivate_last_active_super_admin`: 409 `last_admin`.
  - `test_username_unique_case_insensitive`: 409 `username_taken`.
  - `test_user_list_never_returns_password_hash`
  - `test_password_too_short_422`
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement. Every mutating route calls `record(...)` in the same transaction.
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5:** Commit: `feat(backend): audit log, role permission matrix, user management`.

### Task 5: Masters, kiosk options, company autocomplete

**Files:**
- Create: `backend/app/masters/router.py`, `backend/app/kiosk/router.py` (options part),
  `backend/app/core/normalize.py` (`normalize_company` only)
- Test: `backend/tests/test_masters.py`, `backend/tests/test_normalize.py`

**Interfaces:**
- Produces:
  - `MASTER_KINDS = {"floors": Floor, "purposes": VisitPurpose, "escort-staff": EscortStaff,
    "device-types": DeviceType, "device-brands": DeviceBrand}`.
  - Routes:
    - `GET /masters/{kind}?include_inactive=` (any staff).
    - `POST /masters/{kind} {name, description?, sort_order?}`, `PUT /masters/{kind}/{id} {name, description,
      active, sort_order}` (`master.manage`, audited). No DELETE route.
    - `GET /kiosk/options` (kiosk) → `{floors, purposes, escort_staff, device_types, device_brands, seksi_pkl}`.
      Active items only, ordered by `sort_order, name`. `seksi_pkl` = active users whose role has `visit.approve`,
      as `{id, name}`.
    - `GET /companies?q=` (kiosk **or** staff, min 2 chars, top 10 by trigram similarity) → `[{id, name}]`.
  - `normalize_company(name: str) -> str`: uppercase; punctuation → space; drop leading `PT`/`CV`/`UD`/`PD` tokens;
    collapse spaces.

- [ ] **Step 1: Write failing tests:**
  - `test_normalize_company`: parametrized: `"PT.PNI"`, `"PT PNI"`, `"PNI"`, `"pt. pni "` → `"PNI"`;
    `"PT. KOSTARINDO KARYA MANDIRI"` → `"KOSTARINDO KARYA MANDIRI"`; `"CV Mitra Data"` → `"MITRA DATA"`.
  - `test_master_crud_and_deactivate`
  - `test_master_write_requires_master_manage`
  - `test_unknown_kind_404`
  - `test_master_name_required_422`
  - `test_kiosk_options_only_active_and_seksi_from_permission`
  - `test_companies_autocomplete_matches_typo`: `"kostarindo"` finds `"PT. KOSTARINDO KARYA MANDIRI"`.
  - `test_companies_requires_auth`
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5:** Commit: `feat(backend): masters, kiosk options, company autocomplete`.

### Task 6: Visitors (search, detail, edit, audited ID reveal)

**Files:**
- Create: `backend/app/visitors/router.py`
- Modify: `backend/app/core/normalize.py` (add `normalize_id_number`, `normalize_phone`, `mask_id`)
- Test: `backend/tests/test_visitors.py`, `backend/tests/test_normalize.py`

**Interfaces:**
- Produces:
  - `normalize_id_number(id_type: str, raw: str) -> str`: digits only for KTP/SIM/NIP; uppercase with spaces removed
    for PASPOR/LAINNYA.
  - `normalize_phone(raw) -> str`: digits only, leading `62` → `0`.
  - `mask_id(s: str | None) -> str`: `"–"` for None.
  - `VisitorOut {id, id_type, id_number_masked, name, phone, email, company: {id,name} | None, needs_review,
    visit_count, last_visit_at}`.
  - Routes (any staff):
    - `GET /visitors?q=`: q matches name (trigram/ILIKE), exact normalized id number, or company.
    - `GET /visitors/{id}` → `VisitorOut` + `visits: [{id, ticket_code, start_date, end_date, status}]`.
    - `PUT /visitors/{id} {name, phone, email, company_name, id_type, id_number}` (`visitor.edit`; 409
      `visitor_exists` on a duplicate live id; audited with changed field names only, **never values**).
    - `GET /visitors/{id}/id-number` (`visitor.view_id`) → `{id_number}`, audited as `VIEW_ID`.
  - Company resolution, reused by Task 7: `resolve_company(db, name: str) -> Company`, a get-or-create on
    `normalize_company`. The display name is the first one seen.

- [ ] **Step 1: Write failing tests:**
  - `test_normalize_id_number`: `("KTP", "3174 0123.4567-0001")` → `"3174012345670001"`;
    `("PASPOR", "x 1234567")` → `"X1234567"`.
  - `test_mask_id`: `"3174012345670001"` → `"3174 •••• 0001"`.
  - `test_list_masks_id_numbers`: no response body contains the raw NIK.
  - `test_search_by_exact_nik_and_by_name`
  - `test_reveal_requires_view_id_and_is_audited`
  - `test_edit_audit_has_field_names_not_values`
  - `test_edit_duplicate_id_409`
  - `test_resolve_company_reuses_normalized`
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5:** Commit: `feat(backend): visitors search, edit, audited id reveal`.

### Task 7: Kiosk registration

**Files:**
- Modify: `backend/app/kiosk/router.py`
- Create: `backend/app/visits/service.py` (`new_ticket`, `register_visit`)
- Test: `backend/tests/test_kiosk_register.py`

**Interfaces:**
- Consumes: `resolve_company`, `normalize_id_number`, `normalize_phone`, `record`, `current_kiosk`, `clock.today`.
- Produces:
  - `RegisterIn {id_type, id_number, name, phone, email, company, purpose_id, floor_id, start_date, end_date,
    details, document_number?, devices: [{type, brand, purpose}] | None, escort_staff_id?, seksi_pkl_user_id?,
    entry_mode}`, with every rule from Global Constraints → 422. Dates must also satisfy
    `start_date >= clock.today()`.
  - `new_ticket(db) -> str`: 8 chars from the alphabet; retry up to 5 times on collision, then raise.
  - `POST /api/v1/kiosk/visits` (kiosk) → `201 {ticket_code}` and **nothing else**. It:
    - upserts the visitor by (id_type, normalized id), updating name, phone, email and company
    - creates the visit as PENDING with `kiosk_id`
    - creates the `visit_device` rows
    - audits `REGISTER` with `{ticket_code}` only
  - Inactive or unknown purpose/floor/escort → 422 `invalid_reference`. A Seksi PKL user without `visit.approve` →
    422 `invalid_reference`.
  - (`document_token` is optional and ignored in step 1. Step 3 makes it required.)

- [ ] **Step 1: Write failing tests:**
  - `test_register_creates_pending_visit_and_returns_only_ticket`: the response keys == `{"ticket_code"}`;
    the ticket matches `^[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{8}$`.
  - `test_returning_visitor_with_spaced_nik_updates_same_visitor` (Review Focus 4): visitor count stays 1 and the
    phone is updated.
  - `test_invalid_fields_422`: parametrized: a 15-digit KTP, a 17-digit NIP, phone `0712345`, a bad email, a 2-char
    name, end < start, a start date in the past.
  - `test_devices_require_escort_and_seksi`
  - `test_inactive_purpose_rejected`
  - `test_ticket_collision_retries`: monkeypatch the generator to return an existing code first.
  - `test_register_requires_kiosk_token`: a staff JWT is not accepted.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5:** Commit: `feat(backend): kiosk visit registration`.

### Task 8: Desk visit workflow (approve, reject, check-in/out)

**Files:**
- Modify: `backend/app/visits/service.py`
- Create: `backend/app/visits/router.py`
- Test: `backend/tests/test_visits.py`

**Interfaces:**
- Consumes: `require`, `record`, `clock`, `normalize_ticket` (add it to `normalize.py`: uppercase, keep only
  A–Z0–9).
- Produces:
  - Service functions, each taking `(db, staff, ...)` and raising `Conflict(code)` → 409:
    - `approve(visit_id)` / `reject(visit_id, reason)`: PENDING only, else `invalid_status`. The reason is required,
      ≥ 3 chars.
    - `check_in(visit_id, escort_staff_id)`: APPROVED, else `not_approved`; `start_date <= clock.today() <=
      end_date`, else `outside_dates`; no open attendance, else `already_inside`. Map an `IntegrityError` on the
      partial unique index to `already_inside` as well.
    - `approve_and_check_in(visit_id, escort_staff_id)`: one transaction, two audit rows.
    - `check_out(attendance_id)`: open only, else `already_checked_out`. An open attendance from a previous day is
      allowed (overnight work).
  - Routes:

    | Route | Permission |
    |---|---|
    | `GET /visits?status=&date=&q=` (`date` = valid on that Jakarta date) | any staff |
    | `GET /visits/by-ticket/{code}` (normalized; 404 `ticket_not_found`) | any staff |
    | `GET /visits/{id}` → visit + masked visitor + devices + attendance list + `open_attendance_id` | any staff |
    | `POST /visits/{id}/approve` | `visit.approve` |
    | `POST /visits/{id}/reject {reason}` | `visit.approve` |
    | `POST /visits/{id}/approve-checkin {escort_staff_id}` | `visit.approve` + `visit.checkin` |
    | `POST /visits/{id}/checkin {escort_staff_id}` | `visit.checkin` |
    | `POST /attendance/{id}/checkout` | `visit.checkout` |
    | `GET /attendance?state=inside\|left_today` | any staff |

- [ ] **Step 1: Write failing tests:**
  - `test_approve_then_checkin_then_checkout_audited`: 3 audit rows in order.
  - `test_reject_requires_reason_and_stores_it`
  - `test_approve_twice_409_invalid_status`
  - `test_checkin_pending_409_not_approved`
  - `test_double_checkin_409_already_inside` (Review Focus 1): the second POST → 409, and exactly one open row.
  - `test_checkin_respects_jakarta_day` (Review Focus 2):
    - `clock.now` = 2026-10-28T23:30Z, visit dated 2026-10-29 → 200
    - `clock.now` = 2026-10-28T16:00Z (23:00 WIB on the 28th) → 409 `outside_dates`
  - `test_reentry_after_checkout_same_day_allowed`
  - `test_checkout_overnight_allowed`
  - `test_checkout_twice_409`
  - `test_by_ticket_normalizes_input` (Review Focus 3): `"k7q2-9xma"` finds `K7Q29XMA`.
  - `test_approve_checkin_needs_both_permissions`: a SECURITY user → 403; a SEKSI_PKL user → 200.
  - `test_visit_detail_masks_id`
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement. Lock the visit row (`SELECT ... FOR UPDATE`) in every state-changing service function.
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5:** Commit: `feat(backend): desk visit workflow`.

### Task 9: Quality gate and docs

**Files:**
- Create: `backend/README.md` (setup, `vms-admin seed`, run, test, migrate commands)
- Modify: `CHANGELOG.md`

- [ ] **Step 1:** Run `cd backend && uv run ruff check . && uv run ruff format --check . && uv run pyright app`.
  Expected: no errors (fix any).
- [ ] **Step 2:** Run `uv run pytest -q`. Expected: all pass, 0 warnings about unclosed connections.
- [ ] **Step 3:** Smoke test against the dev DB:
  - `uv run alembic upgrade head && uv run vms-admin seed && uv run vms-admin create-user --username admin --name Administrator --role SUPER_ADMIN`
  - `uv run uvicorn app.main:create_app --factory`
  - `curl /api/version` → `{"version":"0.1.0","schema_revision":"0001_..."}`
- [ ] **Step 4:** Fill in the CHANGELOG 0.1.0 entries. Commit: `docs(backend): readme, changelog 0.1.0`. Push to `origin main`.

---

**Deferred to later plans (by spec delivery order):**
- Step 2: legacy import + bcrypt verification.
- Step 3: OCR, documents and `document_token` (required), returning-visitor prefill.
- Step 4: dashboard/report/export endpoints, device-form PDF, frontend wiring.
- Step 5: API Dockerfile, `migrate` service, Caddy.
